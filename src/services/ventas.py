"""Servicio de ventas rápidas, descuento atómico de stock, alertas y meta diaria."""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from src.db import atomic_transaction
from src.domain import (
    compute_pct,
    format_clp,
    format_dt_cl,
    format_qty,
    is_below_replenish_threshold,
    now_santiago_iso,
    parse_clp,
    parse_qty_x100,
    today_santiago,
)
from src.services.inventario import get_config, get_product


def register_sale(
    conn: sqlite3.Connection,
    producto_id: int,
    cantidad_raw: object,
    monto_clp_raw: object,
) -> dict[str, Any]:
    """Registra una venta de un producto de forma atómica y descuenta stock."""
    monto_clp = parse_clp(monto_clp_raw, allow_zero=False)
    now = now_santiago_iso()
    fecha_local = today_santiago()

    with atomic_transaction(conn):
        row = conn.execute(
            "SELECT * FROM productos WHERE id = ? AND activo = 1", (producto_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Producto no encontrado.")

        unidad = str(row["unidad"])
        cantidad_x100 = parse_qty_x100(cantidad_raw, unidad, allow_zero=False)
        antes_x100 = int(row["stock_actual_x100"])
        cap_x100 = int(row["capacidad_max_x100"])
        umbral_rep = int(row["umbral_reposicion_pct"])

        if cantidad_x100 > antes_x100:
            raise ValueError(f"Solo quedan {format_qty(antes_x100, unidad)} disponibles.")

        despues_x100 = antes_x100 - cantidad_x100

        conn.execute(
            "UPDATE productos SET stock_actual_x100 = ?, actualizado_en = ? WHERE id = ?",
            (despues_x100, now, producto_id),
        )
        cur = conn.execute(
            """
            INSERT INTO ventas (producto_id, cantidad_x100, monto_clp, estado, fecha_local, creado_en)
            VALUES (?, ?, ?, 'activa', ?, ?)
            """,
            (producto_id, cantidad_x100, monto_clp, fecha_local, now),
        )
        venta_id = int(cur.lastrowid)

        conn.execute(
            """
            INSERT INTO movimientos_stock (
                producto_id, tipo, cantidad_delta_x100,
                stock_antes_x100, stock_despues_x100,
                referencia_tipo, referencia_id, nota, creado_en
            ) VALUES (?, 'venta', ?, ?, ?, 'venta', ?, NULL, ?)
            """,
            (producto_id, -cantidad_x100, antes_x100, despues_x100, venta_id, now),
        )

    estaba_sobre_umbral = not is_below_replenish_threshold(antes_x100, cap_x100, umbral_rep)
    quedo_bajo_umbral = is_below_replenish_threshold(despues_x100, cap_x100, umbral_rep)
    alerta_reposicion = None
    if estaba_sobre_umbral and quedo_bajo_umbral:
        pct_nuevo = str(compute_pct(despues_x100, cap_x100)).replace(".", ",")
        alerta_reposicion = (
            f"{row['nombre']} bajó a {format_qty(despues_x100, unidad)} ({pct_nuevo}%). "
            "Conviene reponer."
        )

    return {
        "venta_id": venta_id,
        "producto": get_product(conn, producto_id),
        "cantidad_fmt": format_qty(cantidad_x100, unidad),
        "monto_clp": monto_clp,
        "monto_fmt": format_clp(monto_clp),
        "alerta_reposicion": alerta_reposicion,
    }


def cancel_sale(
    conn: sqlite3.Connection,
    venta_id: int,
    motivo: Optional[str] = None,
) -> dict[str, Any]:
    """Anula una venta activa, devuelve el stock y registra movimiento 'anulacion'."""
    now = now_santiago_iso()
    clean_motivo = (motivo or "").strip() or "Anulación manual"

    with atomic_transaction(conn):
        venta = conn.execute("SELECT * FROM ventas WHERE id = ?", (venta_id,)).fetchone()
        if venta is None:
            raise ValueError("Venta no encontrada.")
        if venta["estado"] != "activa":
            raise ValueError("Esta venta ya fue anulada.")

        prod = conn.execute(
            "SELECT * FROM productos WHERE id = ?", (venta["producto_id"],)
        ).fetchone()
        antes_x100 = int(prod["stock_actual_x100"])
        cantidad_x100 = int(venta["cantidad_x100"])
        despues_x100 = antes_x100 + cantidad_x100

        conn.execute(
            "UPDATE ventas SET estado = 'anulada', anulado_en = ?, motivo_anulacion = ? WHERE id = ?",
            (now, clean_motivo, venta_id),
        )
        conn.execute(
            "UPDATE productos SET stock_actual_x100 = ?, actualizado_en = ? WHERE id = ?",
            (despues_x100, now, venta["producto_id"]),
        )
        conn.execute(
            """
            INSERT INTO movimientos_stock (
                producto_id, tipo, cantidad_delta_x100,
                stock_antes_x100, stock_despues_x100,
                referencia_tipo, referencia_id, nota, creado_en
            ) VALUES (?, 'anulacion', ?, ?, ?, 'venta', ?, ?, ?)
            """,
            (venta["producto_id"], cantidad_x100, antes_x100, despues_x100, venta_id, clean_motivo, now),
        )

    return {
        "venta_id": venta_id,
        "producto": get_product(conn, int(venta["producto_id"])),
        "stock_devuelto_fmt": format_qty(cantidad_x100, str(prod["unidad"])),
    }


def get_daily_sales(
    conn: sqlite3.Connection,
    fecha_local: Optional[str] = None,
) -> dict[str, Any]:
    """Retorna las ventas del día local y el progreso hacia la meta diaria."""
    target_date = fecha_local or today_santiago()
    cfg = get_config(conn)
    meta = cfg["meta_diaria_clp"]

    rows = conn.execute(
        """
        SELECT v.*, p.nombre AS producto_nombre, p.unidad AS producto_unidad
        FROM ventas v
        JOIN productos p ON p.id = v.producto_id
        WHERE v.fecha_local = ?
        ORDER BY v.id DESC
        """,
        (target_date,),
    ).fetchall()

    ventas = []
    total_clp = 0
    activas_count = 0
    for r in rows:
        es_activa = r["estado"] == "activa"
        monto = int(r["monto_clp"])
        if es_activa:
            total_clp += monto
            activas_count += 1
        ventas.append(
            {
                "id": int(r["id"]),
                "producto_id": int(r["producto_id"]),
                "producto_nombre": r["producto_nombre"],
                "cantidad_x100": int(r["cantidad_x100"]),
                "cantidad_fmt": format_qty(int(r["cantidad_x100"]), str(r["producto_unidad"])),
                "monto_clp": monto,
                "monto_fmt": format_clp(monto),
                "estado": r["estado"],
                "estado_label": "Activa" if es_activa else "Anulada",
                "creado_en": r["creado_en"],
                "hora_fmt": format_dt_cl(r["creado_en"]).split(" ")[1],
                "fecha_hora_fmt": format_dt_cl(r["creado_en"]),
            }
        )

    pct_meta = round((total_clp / meta) * 100, 1) if meta > 0 else 0.0
    restante = max(meta - total_clp, 0)
    meta_superada = total_clp >= meta

    return {
        "fecha_local": target_date,
        "ventas": ventas,
        "activas_count": activas_count,
        "total_clp": total_clp,
        "total_fmt": format_clp(total_clp),
        "meta_diaria_clp": meta,
        "meta_fmt": format_clp(meta),
        "pct_meta": pct_meta,
        "pct_meta_barra": min(pct_meta, 100.0),
        "restante_clp": restante,
        "restante_fmt": format_clp(restante),
        "excedente_clp": max(total_clp - meta, 0),
        "excedente_fmt": format_clp(max(total_clp - meta, 0)),
        "meta_superada": meta_superada,
    }
