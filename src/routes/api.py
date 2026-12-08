"""Endpoints JSON y descargas CSV/XLSX/SQLite protegidos por rol."""

from __future__ import annotations

from flask import Blueprint, Response, g, jsonify, request

from src.auth import roles_required
from src.services.exportacion import export_dataset, export_db_backup
from src.services.inventario import (
    adjust_stock,
    create_product,
    list_products,
    update_config,
    update_product_config,
)
from src.services.reposicion import (
    cancel_order,
    create_order,
    dispatch_order,
    get_suggested_products,
    list_orders,
    receive_order,
)
from src.services.ventas import cancel_sale, get_daily_sales, register_sale

api_bp = Blueprint("api", __name__, url_prefix="/api")


def _json_error(msg: str, status: int = 400):
    return jsonify({"ok": False, "error": msg}), status


@api_bp.get("/productos")
@roles_required("vendedor", "bodega", "admin")
def api_list_productos():
    q = request.args.get("q")
    categoria = request.args.get("categoria")
    return jsonify({"ok": True, **list_products(g.db, q=q, categoria=categoria)})


@api_bp.post("/productos")
@roles_required("admin")
def api_create_producto():
    payload = request.get_json(silent=True) or {}
    try:
        prod = create_product(
            g.db,
            nombre=payload.get("nombre", ""),
            categoria=payload.get("categoria", ""),
            unidad=payload.get("unidad", ""),
            stock_inicial_raw=payload.get("stock_inicial"),
            capacidad_max_raw=payload.get("capacidad_max"),
            demanda_mensual_raw=payload.get("demanda_mensual", 0),
            umbral_reposicion_raw=payload.get("umbral_reposicion_pct", 50),
            umbral_critico_raw=payload.get("umbral_critico_pct", 20),
            precio_referencial_raw=payload.get("precio_referencial_clp"),
        )
        return jsonify({"ok": True, "producto": prod}), 201
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.post("/productos/<int:producto_id>/ajuste")
@roles_required("vendedor", "admin")
def api_adjust_stock(producto_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        res = adjust_stock(
            g.db,
            producto_id=producto_id,
            counted_raw=payload.get("cantidad_contada"),
            nota=payload.get("nota"),
        )
        return jsonify({"ok": True, **res})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.put("/productos/<int:producto_id>/config")
@roles_required("admin")
def api_update_product_config(producto_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        prod = update_product_config(
            g.db,
            producto_id=producto_id,
            capacidad_max_raw=payload.get("capacidad_max"),
            umbral_reposicion_raw=payload.get("umbral_reposicion_pct"),
            umbral_critico_raw=payload.get("umbral_critico_pct"),
            demanda_mensual_raw=payload.get("demanda_mensual"),
            precio_referencial_raw=payload.get("precio_referencial_clp"),
        )
        return jsonify({"ok": True, "producto": prod})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.put("/configuracion")
@roles_required("admin")
def api_update_config():
    payload = request.get_json(silent=True) or {}
    try:
        cfg = update_config(
            g.db,
            meta_diaria_clp_raw=payload.get("meta_diaria_clp"),
            plazo_reposicion_dias_raw=payload.get("plazo_reposicion_dias"),
        )
        return jsonify({"ok": True, "config": cfg})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.get("/ventas/hoy")
@roles_required("vendedor", "admin")
def api_ventas_hoy():
    return jsonify({"ok": True, **get_daily_sales(g.db)})


@api_bp.post("/ventas")
@roles_required("vendedor", "admin")
def api_register_sale():
    payload = request.get_json(silent=True) or {}
    try:
        pid = int(payload.get("producto_id"))
    except (TypeError, ValueError):
        return _json_error("Debes seleccionar un producto válido.", 400)
    try:
        res = register_sale(
            g.db,
            producto_id=pid,
            cantidad_raw=payload.get("cantidad"),
            monto_clp_raw=payload.get("monto_clp"),
        )
        return jsonify({"ok": True, **res, "diario": get_daily_sales(g.db)}), 201
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.post("/ventas/<int:venta_id>/anular")
@roles_required("vendedor", "admin")
def api_cancel_sale(venta_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        res = cancel_sale(g.db, venta_id=venta_id, motivo=payload.get("motivo"))
        return jsonify({"ok": True, **res, "diario": get_daily_sales(g.db)})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.get("/reposicion/sugeridos")
@roles_required("vendedor", "bodega", "admin")
def api_sugeridos():
    return jsonify({"ok": True, **get_suggested_products(g.db)})


@api_bp.get("/ordenes")
@roles_required("vendedor", "bodega", "admin")
def api_list_ordenes():
    estado = request.args.get("estado")
    return jsonify({"ok": True, "ordenes": list_orders(g.db, estado=estado)})


@api_bp.post("/ordenes")
@roles_required("vendedor", "admin")
def api_create_orden():
    payload = request.get_json(silent=True) or {}
    items = payload.get("items") or []
    try:
        orden = create_order(g.db, items=items, nota=payload.get("nota"))
        return jsonify({"ok": True, "orden": orden}), 201
    except ValueError as exc:
        status = 409 if "en curso" in str(exc).lower() else 400
        return _json_error(str(exc), status)


@api_bp.post("/ordenes/<int:orden_id>/despachar")
@roles_required("bodega", "admin")
def api_dispatch_orden(orden_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        orden = dispatch_order(
            g.db,
            orden_id=orden_id,
            fecha_estimada_llegada=payload.get("fecha_estimada_llegada"),
        )
        return jsonify({"ok": True, "orden": orden})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.post("/ordenes/<int:orden_id>/recibir")
@roles_required("vendedor", "admin")
def api_receive_orden(orden_id: int):
    payload = request.get_json(silent=True) or {}
    try:
        orden = receive_order(
            g.db,
            orden_id=orden_id,
            received_quantities=payload.get("cantidades_recibidas"),
        )
        return jsonify({"ok": True, "orden": orden})
    except ValueError as exc:
        status = 409 if "ya fue recibida" in str(exc).lower() else 400
        return _json_error(str(exc), status)


@api_bp.post("/ordenes/<int:orden_id>/cancelar")
@roles_required("vendedor", "admin")
def api_cancel_orden(orden_id: int):
    try:
        orden = cancel_order(g.db, orden_id=orden_id)
        return jsonify({"ok": True, "orden": orden})
    except ValueError as exc:
        return _json_error(str(exc), 400)


@api_bp.get("/exportar/<dataset>")
@roles_required("admin")
def api_exportar(dataset: str):
    formato = request.args.get("formato", "csv")
    desde = request.args.get("desde")
    hasta = request.args.get("hasta")
    try:
        content, filename, mimetype = export_dataset(
            g.db,
            dataset=dataset,
            formato=formato,
            desde=desde,
            hasta=hasta,
        )
    except ValueError as exc:
        return _json_error(str(exc), 400)

    return Response(
        content,
        mimetype=mimetype,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )


@api_bp.get("/respaldo/db")
@roles_required("admin")
def api_backup_db():
    content, filename, mimetype = export_db_backup(g.db)
    return Response(
        content,
        mimetype=mimetype,
        headers={
            "Content-Disposition": f'attachment; filename="{filename}"',
            "Cache-Control": "no-store",
        },
    )
