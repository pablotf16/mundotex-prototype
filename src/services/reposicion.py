"""Servicio de reposición a Bodega Santiago (sugeridos y ciclo de órdenes)."""

from __future__ import annotations

import sqlite3
from datetime import date, timedelta
from typing import Any, Optional

from src.db import atomic_transaction
from src.domain import (
    format_date_cl,
    format_decimal_cl,
    format_dt_cl,
    format_qty,
    now_santiago,
    now_santiago_iso,
    parse_qty_x100,
)
from src.services.inventario import get_config, list_products

ESTADOS_ORDEN = ("Pendiente", "En tránsito", "Recibido", "Cancelada")


def get_suggested_products(conn: sqlite3.Connection) -> dict[str, Any]:
    """Retorna productos bajo umbral sin orden activa y productos con reposición en curso."""
    inv = list_products(conn)
    sugeridos = []
    en_curso = []

    for p in inv["productos"]:
        if p["reposicion_en_curso"]:
            en_curso.append(p)
            continue
        if p["por_reponer"]:
            faltante_x100 = max(p["capacidad_max_x100"] - p["stock_actual_x100"], 100)
            if p["unidad"] in ("paq", "pl") and faltante_x100 % 100 != 0:
                faltante_x100 = ((faltante_x100 + 99) // 100) * 100
            sugeridos.append(
                {
                    **p,
                    "cantidad_sugerida_x100": faltante_x100,
                    "cantidad_sugerida_num": format_decimal_cl(faltante_x100),
                    "cantidad_sugerida_fmt": format_qty(faltante_x100, p["unidad"]),
                }
            )

    return {"sugeridos": sugeridos, "en_curso": en_curso}


def create_order(
    conn: sqlite3.Connection,
    items: list[dict[str, Any]],
    nota: Optional[str] = None,
) -> dict[str, Any]:
    """Crea una orden de reposición Pendiente bloqueando productos con orden activa."""
    if not items:
        raise ValueError("Debes seleccionar al menos un producto para pedir reposición.")

    now = now_santiago_iso()
    clean_nota = (nota or "").strip() or None

    with atomic_transaction(conn):
        seen_ids: set[int] = set()
        parsed_items: list[tuple[int, int]] = []

        for item in items:
            pid = int(item["producto_id"])
            if pid in seen_ids:
                raise ValueError("No puedes repetir el mismo producto en la misma orden.")
            seen_ids.add(pid)

            prod = conn.execute(
                "SELECT id, nombre, unidad FROM productos WHERE id = ? AND activo = 1",
                (pid,),
            ).fetchone()
            if prod is None:
                raise ValueError("Uno de los productos seleccionados no existe.")

            active = conn.execute(
                """
                SELECT o.id FROM ordenes_reposicion o
                JOIN ordenes_reposicion_items i ON i.orden_id = o.id
                WHERE i.producto_id = ? AND o.estado IN ('Pendiente', 'En tránsito')
                LIMIT 1
                """,
                (pid,),
            ).fetchone()
            if active is not None:
                raise ValueError(
                    f"{prod['nombre']} ya tiene una reposición en curso (Orden #{active['id']})."
                )

            qty_x100 = parse_qty_x100(item["cantidad"], str(prod["unidad"]), allow_zero=False)
            parsed_items.append((pid, qty_x100))

        cur = conn.execute(
            "INSERT INTO ordenes_reposicion (estado, creado_en, nota) VALUES ('Pendiente', ?, ?)",
            (now, clean_nota),
        )
        orden_id = int(cur.lastrowid)

        for pid, qty_x100 in parsed_items:
            conn.execute(
                """
                INSERT INTO ordenes_reposicion_items (orden_id, producto_id, cantidad_pedida_x100)
                VALUES (?, ?, ?)
                """,
                (orden_id, pid, qty_x100),
            )

    return get_order(conn, orden_id)


def dispatch_order(
    conn: sqlite3.Connection,
    orden_id: int,
    fecha_estimada_llegada: Optional[str] = None,
) -> dict[str, Any]:
    """Pasa una orden de 'Pendiente' a 'En tránsito' registrando fecha estimada."""
    cfg = get_config(conn)
    today = now_santiago().date()
    if fecha_estimada_llegada and fecha_estimada_llegada.strip():
        try:
            est_date = date.fromisoformat(fecha_estimada_llegada.strip()[:10])
        except ValueError as exc:
            raise ValueError("Fecha estimada inválida (usa formato YYYY-MM-DD).") from exc
        if est_date < today:
            raise ValueError("La fecha estimada de llegada no puede ser anterior a hoy.")
    else:
        est_date = today + timedelta(days=cfg["plazo_reposicion_dias"])

    now = now_santiago_iso()
    with atomic_transaction(conn):
        cur = conn.execute(
            """
            UPDATE ordenes_reposicion
            SET estado = 'En tránsito',
                despachado_en = ?,
                fecha_estimada_llegada = ?
            WHERE id = ? AND estado = 'Pendiente'
            """,
            (now, est_date.isoformat(), orden_id),
        )
        if cur.rowcount != 1:
            row = conn.execute(
                "SELECT estado FROM ordenes_reposicion WHERE id = ?", (orden_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Orden de reposición no encontrada.")
            raise ValueError(
                f"Solo se pueden despachar órdenes Pendientes (estado actual: {row['estado']})."
            )

    return get_order(conn, orden_id)


def receive_order(
    conn: sqlite3.Connection,
    orden_id: int,
    received_quantities: Optional[dict[int, object]] = None,
) -> dict[str, Any]:
    """Marca una orden 'En tránsito' como 'Recibido' y suma stock exactamente una vez."""
    now = now_santiago_iso()
    qty_map = received_quantities or {}

    with atomic_transaction(conn):
        cur = conn.execute(
            """
            UPDATE ordenes_reposicion
            SET estado = 'Recibido', recibido_en = ?
            WHERE id = ? AND estado = 'En tránsito'
            """,
            (now, orden_id),
        )
        if cur.rowcount != 1:
            row = conn.execute(
                "SELECT estado FROM ordenes_reposicion WHERE id = ?", (orden_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Orden de reposición no encontrada.")
            if row["estado"] == "Recibido":
                raise ValueError("Esta orden ya fue recibida anteriormente. No se sumó stock nuevamente.")
            raise ValueError(
                f"Solo se pueden recibir órdenes En tránsito (estado actual: {row['estado']})."
            )

        items = conn.execute(
            """
            SELECT i.*, p.unidad, p.stock_actual_x100
            FROM ordenes_reposicion_items i
            JOIN productos p ON p.id = i.producto_id
            WHERE i.orden_id = ?
            """,
            (orden_id,),
        ).fetchall()

        for item in items:
            pid = int(item["producto_id"])
            unidad = str(item["unidad"])
            if pid in qty_map:
                rec_x100 = parse_qty_x100(qty_map[pid], unidad, allow_zero=True)
            elif str(pid) in qty_map:
                rec_x100 = parse_qty_x100(qty_map[str(pid)], unidad, allow_zero=True)
            else:
                rec_x100 = int(item["cantidad_pedida_x100"])

            conn.execute(
                "UPDATE ordenes_reposicion_items SET cantidad_recibida_x100 = ? WHERE id = ?",
                (rec_x100, int(item["id"])),
            )

            antes_x100 = int(item["stock_actual_x100"])
            despues_x100 = antes_x100 + rec_x100
            if rec_x100 > 0:
                conn.execute(
                    "UPDATE productos SET stock_actual_x100 = ?, actualizado_en = ? WHERE id = ?",
                    (despues_x100, now, pid),
                )
                conn.execute(
                    """
                    INSERT INTO movimientos_stock (
                        producto_id, tipo, cantidad_delta_x100,
                        stock_antes_x100, stock_despues_x100,
                        referencia_tipo, referencia_id, nota, creado_en
                    ) VALUES (?, 'recepcion', ?, ?, ?, 'orden_reposicion', ?, ?, ?)
                    """,
                    (
                        pid,
                        rec_x100,
                        antes_x100,
                        despues_x100,
                        orden_id,
                        f"Recepción Orden #{orden_id}",
                        now,
                    ),
                )

    return get_order(conn, orden_id)


def cancel_order(conn: sqlite3.Connection, orden_id: int) -> dict[str, Any]:
    """Cancela una orden en estado 'Pendiente' conservando su registro."""
    now = now_santiago_iso()
    with atomic_transaction(conn):
        cur = conn.execute(
            """
            UPDATE ordenes_reposicion
            SET estado = 'Cancelada', cancelado_en = ?
            WHERE id = ? AND estado = 'Pendiente'
            """,
            (now, orden_id),
        )
        if cur.rowcount != 1:
            row = conn.execute(
                "SELECT estado FROM ordenes_reposicion WHERE id = ?", (orden_id,)
            ).fetchone()
            if row is None:
                raise ValueError("Orden de reposición no encontrada.")
            raise ValueError(
                f"Solo se pueden cancelar órdenes Pendientes (estado actual: {row['estado']})."
            )
    return get_order(conn, orden_id)


def _format_order(conn: sqlite3.Connection, row: sqlite3.Row) -> dict[str, Any]:
    items_rows = conn.execute(
        """
        SELECT i.*, p.nombre AS producto_nombre, p.unidad AS producto_unidad
        FROM ordenes_reposicion_items i
        JOIN productos p ON p.id = i.producto_id
        WHERE i.orden_id = ?
        ORDER BY p.nombre ASC
        """,
        (int(row["id"]),),
    ).fetchall()

    items = []
    for ir in items_rows:
        u = str(ir["producto_unidad"])
        pedida = int(ir["cantidad_pedida_x100"])
        recibida = int(ir["cantidad_recibida_x100"]) if ir["cantidad_recibida_x100"] is not None else None
        items.append(
            {
                "id": int(ir["id"]),
                "producto_id": int(ir["producto_id"]),
                "producto_nombre": ir["producto_nombre"],
                "unidad": u,
                "cantidad_pedida_x100": pedida,
                "cantidad_pedida_num": format_decimal_cl(pedida),
                "cantidad_pedida_fmt": format_qty(pedida, u),
                "cantidad_recibida_x100": recibida,
                "cantidad_recibida_fmt": format_qty(recibida, u) if recibida is not None else "",
            }
        )

    llega_texto = ""
    if row["estado"] == "En tránsito" and row["fecha_estimada_llegada"]:
        est = date.fromisoformat(row["fecha_estimada_llegada"])
        dias = (est - now_santiago().date()).days
        if dias > 1:
            llega_texto = f"Llega en {dias} días"
        elif dias == 1:
            llega_texto = "Llega en 1 día"
        elif dias == 0:
            llega_texto = "Llega hoy"
        else:
            llega_texto = f"Atrasada {abs(dias)} días"

    return {
        "id": int(row["id"]),
        "estado": row["estado"],
        "creado_en": row["creado_en"],
        "creado_fmt": format_dt_cl(row["creado_en"]),
        "despachado_en": row["despachado_en"],
        "despachado_fmt": format_dt_cl(row["despachado_en"]),
        "fecha_estimada_llegada": row["fecha_estimada_llegada"] or "",
        "fecha_estimada_fmt": format_date_cl(row["fecha_estimada_llegada"]),
        "llega_texto": llega_texto,
        "recibido_en": row["recibido_en"],
        "recibido_fmt": format_dt_cl(row["recibido_en"]),
        "cancelado_en": row["cancelado_en"],
        "cancelado_fmt": format_dt_cl(row["cancelado_en"]),
        "nota": row["nota"] or "",
        "items": items,
    }


def get_order(conn: sqlite3.Connection, orden_id: int) -> dict[str, Any]:
    """Obtiene el detalle de una orden por ID."""
    row = conn.execute("SELECT * FROM ordenes_reposicion WHERE id = ?", (orden_id,)).fetchone()
    if row is None:
        raise ValueError("Orden de reposición no encontrada.")
    return _format_order(conn, row)


def list_orders(conn: sqlite3.Connection, estado: Optional[str] = None) -> list[dict[str, Any]]:
    """Lista órdenes de reposición opcionalmente filtradas por estado."""
    if estado and estado != "Todas" and estado in ESTADOS_ORDEN:
        rows = conn.execute(
            "SELECT * FROM ordenes_reposicion WHERE estado = ? ORDER BY id DESC",
            (estado,),
        ).fetchall()
    else:
        rows = conn.execute("SELECT * FROM ordenes_reposicion ORDER BY id DESC").fetchall()
    return [_format_order(conn, r) for r in rows]
