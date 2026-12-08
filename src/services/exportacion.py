"""Servicio de exportación CSV (Excel Chile UTF-8 BOM, ';') y XLSX opcional."""

from __future__ import annotations

import csv
import io
import os
import sqlite3
import tempfile
from typing import Optional

from openpyxl import Workbook

from src.domain import (
    format_decimal_cl,
    format_dt_cl,
    now_santiago,
    today_santiago,
)
from src.services.inventario import list_products
from src.services.reposicion import list_orders


def _to_csv_bytes(headers: list[str], rows: list[list[object]]) -> bytes:
    """Genera CSV en UTF-8 con BOM y separador ';' para Excel en español (Chile)."""
    buf = io.StringIO()
    writer = csv.writer(buf, delimiter=";", lineterminator="\r\n")
    writer.writerow(headers)
    for row in rows:
        writer.writerow(row)
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def _to_xlsx_bytes(sheet_name: str, headers: list[str], rows: list[list[object]]) -> bytes:
    """Genera un archivo .xlsx en memoria."""
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name[:31]
    ws.append(headers)
    for row in rows:
        ws.append(list(row))
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def export_dataset(
    conn: sqlite3.Connection,
    dataset: str,
    formato: str = "csv",
    desde: Optional[str] = None,
    hasta: Optional[str] = None,
) -> tuple[bytes, str, str]:
    """Construye el archivo exportable y retorna (bytes, filename, mimetype)."""
    fecha_hoy = today_santiago()
    fmt = "xlsx" if formato == "xlsx" else "csv"

    if dataset == "inventario":
        data = list_products(conn)["productos"]
        headers = [
            "Producto",
            "Categoría",
            "Unidad",
            "Stock actual",
            "Capacidad máxima",
            "% Disponible",
            "Estado",
            "Días cobertura",
            "Reposición en curso",
        ]
        rows = [
            [
                p["nombre"],
                p["categoria"],
                p["unidad"],
                p["stock_num_fmt"],
                p["capacidad_num_fmt"],
                str(p["pct_disponible"]).replace(".", ","),
                p["etiqueta"],
                str(p["dias_cobertura"]).replace(".", ",") if p["dias_cobertura"] is not None else "",
                "Sí" if p["reposicion_en_curso"] else "No",
            ]
            for p in data
        ]
        sheet = "Inventario"
    elif dataset == "ventas":
        sql = """
            SELECT v.*, p.nombre AS producto_nombre, p.categoria AS producto_categoria, p.unidad AS producto_unidad
            FROM ventas v
            JOIN productos p ON p.id = v.producto_id
            WHERE 1=1
        """
        params: list[object] = []
        if desde and desde.strip():
            sql += " AND v.fecha_local >= ?"
            params.append(desde.strip()[:10])
        if hasta and hasta.strip():
            sql += " AND v.fecha_local <= ?"
            params.append(hasta.strip()[:10])
        sql += " ORDER BY v.id DESC"
        db_rows = conn.execute(sql, params).fetchall()
        headers = [
            "ID Venta",
            "Fecha y hora",
            "Producto",
            "Categoría",
            "Cantidad",
            "Unidad",
            "Monto CLP",
            "Estado",
            "Motivo anulación",
        ]
        rows = [
            [
                int(r["id"]),
                format_dt_cl(r["creado_en"]),
                r["producto_nombre"],
                r["producto_categoria"],
                format_decimal_cl(int(r["cantidad_x100"])),
                r["producto_unidad"],
                int(r["monto_clp"]),
                "Activa" if r["estado"] == "activa" else "Anulada",
                r["motivo_anulacion"] or "",
            ]
            for r in db_rows
        ]
        sheet = "Ventas"
    elif dataset == "movimientos":
        db_rows = conn.execute(
            """
            SELECT m.*, p.nombre AS producto_nombre, p.unidad AS producto_unidad
            FROM movimientos_stock m
            JOIN productos p ON p.id = m.producto_id
            ORDER BY m.id DESC
            """
        ).fetchall()
        headers = [
            "ID",
            "Fecha y hora",
            "Producto",
            "Tipo",
            "Variación",
            "Stock antes",
            "Stock después",
            "Unidad",
            "Nota",
        ]
        rows = [
            [
                int(r["id"]),
                format_dt_cl(r["creado_en"]),
                r["producto_nombre"],
                r["tipo"],
                format_decimal_cl(int(r["cantidad_delta_x100"])),
                format_decimal_cl(int(r["stock_antes_x100"])),
                format_decimal_cl(int(r["stock_despues_x100"])),
                r["producto_unidad"],
                r["nota"] or "",
            ]
            for r in db_rows
        ]
        sheet = "Movimientos"
    elif dataset == "ordenes":
        ordenes = list_orders(conn)
        headers = [
            "ID Orden",
            "Estado",
            "Fecha creación",
            "Fecha despacho",
            "Llegada estimada",
            "Fecha recepción",
            "Producto",
            "Unidad",
            "Cantidad pedida",
            "Cantidad recibida",
        ]
        rows = []
        for o in ordenes:
            for it in o["items"]:
                rows.append(
                    [
                        o["id"],
                        o["estado"],
                        o["creado_fmt"],
                        o["despachado_fmt"],
                        o["fecha_estimada_fmt"],
                        o["recibido_fmt"],
                        it["producto_nombre"],
                        it["unidad"],
                        it["cantidad_pedida_num"],
                        format_decimal_cl(it["cantidad_recibida_x100"])
                        if it["cantidad_recibida_x100"] is not None
                        else "",
                    ]
                )
        sheet = "Ordenes"
    else:
        raise ValueError("Conjunto de datos inválido para exportar.")

    filename = f"{dataset}_{fecha_hoy}.{fmt}"
    if fmt == "xlsx":
        content = _to_xlsx_bytes(sheet, headers, rows)
        mimetype = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    else:
        content = _to_csv_bytes(headers, rows)
        mimetype = "text/csv; charset=utf-8"

    return content, filename, mimetype


def export_db_backup(conn: sqlite3.Connection) -> tuple[bytes, str, str]:
    """Genera una copia íntegra en caliente de la base de datos SQLite (.db)."""
    fd, tmp_path = tempfile.mkstemp(suffix=".db")
    os.close(fd)
    try:
        dest_conn = sqlite3.connect(tmp_path)
        try:
            conn.backup(dest_conn)
        finally:
            dest_conn.close()
        with open(tmp_path, "rb") as fh:
            data = fh.read()
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

    stamp = now_santiago().strftime("%Y-%m-%d_%H%M")
    filename = f"mundotex_backup_{stamp}.db"
    return data, filename, "application/x-sqlite3"
