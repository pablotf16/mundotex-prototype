"""Servicio de inventario: listado, resumen, conteo físico, configuración y alta."""

from __future__ import annotations

import sqlite3
from typing import Any, Optional

from src.db import atomic_transaction
from src.domain import (
    CATEGORIAS_VALIDAS,
    UNIDADES_VALIDAS,
    compute_coverage_days,
    compute_pct,
    compute_status,
    format_clp,
    format_decimal_cl,
    format_qty,
    is_below_replenish_threshold,
    now_santiago_iso,
    parse_clp,
    parse_qty_x100,
)


def get_config(conn: sqlite3.Connection) -> dict[str, int]:
    """Obtiene la configuración general del sistema."""
    rows = conn.execute("SELECT clave, valor FROM configuracion").fetchall()
    raw = {r["clave"]: r["valor"] for r in rows}
    return {
        "meta_diaria_clp": int(raw.get("meta_diaria_clp", 200000)),
        "plazo_reposicion_dias": int(raw.get("plazo_reposicion_dias", 10)),
        "umbral_reposicion_default_pct": int(raw.get("umbral_reposicion_default_pct", 50)),
        "umbral_critico_default_pct": int(raw.get("umbral_critico_default_pct", 20)),
    }


def update_config(
    conn: sqlite3.Connection,
    meta_diaria_clp_raw: object,
    plazo_reposicion_dias_raw: object,
) -> dict[str, int]:
    """Actualiza la meta diaria (CLP) y el plazo de reposición por defecto (días)."""
    meta = parse_clp(meta_diaria_clp_raw, allow_zero=False)
    try:
        plazo = int(str(plazo_reposicion_dias_raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("El plazo de reposición debe ser un número entero de días.") from exc
    if plazo < 1 or plazo > 120:
        raise ValueError("El plazo de reposición debe estar entre 1 y 120 días.")

    now = now_santiago_iso()
    with atomic_transaction(conn):
        for clave, valor in (
            ("meta_diaria_clp", str(meta)),
            ("plazo_reposicion_dias", str(plazo)),
        ):
            conn.execute(
                """
                INSERT INTO configuracion (clave, valor, actualizado_en)
                VALUES (?, ?, ?)
                ON CONFLICT(clave) DO UPDATE SET valor = excluded.valor, actualizado_en = excluded.actualizado_en
                """,
                (clave, valor, now),
            )
    return get_config(conn)


def get_active_replenishment_product_ids(conn: sqlite3.Connection) -> set[int]:
    """Retorna los IDs de productos que tienen una orden Pendiente o En tránsito."""
    rows = conn.execute(
        """
        SELECT DISTINCT i.producto_id
        FROM ordenes_reposicion_items i
        JOIN ordenes_reposicion o ON o.id = i.orden_id
        WHERE o.estado IN ('Pendiente', 'En tránsito')
        """
    ).fetchall()
    return {int(r["producto_id"]) for r in rows}


def _enrich_product(
    row: sqlite3.Row,
    active_rep_ids: set[int],
    plazo_reposicion_dias: int,
) -> dict[str, Any]:
    stock_x100 = int(row["stock_actual_x100"])
    cap_x100 = int(row["capacidad_max_x100"])
    demanda_x100 = int(row["demanda_mensual_x100"])
    umbral_rep = int(row["umbral_reposicion_pct"])
    umbral_crit = int(row["umbral_critico_pct"])
    unidad = str(row["unidad"])

    pct = compute_pct(stock_x100, cap_x100)
    status = compute_status(stock_x100, cap_x100, umbral_rep, umbral_crit)
    cobertura = compute_coverage_days(stock_x100, demanda_x100)
    alerta_cobertura = cobertura is not None and cobertura < plazo_reposicion_dias
    por_reponer = is_below_replenish_threshold(stock_x100, cap_x100, umbral_rep)
    en_curso = int(row["id"]) in active_rep_ids
    precio_ref = row["precio_referencial_clp"]

    return {
        "id": int(row["id"]),
        "nombre": row["nombre"],
        "categoria": row["categoria"],
        "unidad": unidad,
        "stock_actual_x100": stock_x100,
        "stock_fmt": format_qty(stock_x100, unidad),
        "stock_num_fmt": format_decimal_cl(stock_x100),
        "capacidad_max_x100": cap_x100,
        "capacidad_fmt": format_qty(cap_x100, unidad),
        "capacidad_num_fmt": format_decimal_cl(cap_x100),
        "demanda_mensual_x100": demanda_x100,
        "demanda_fmt": format_qty(demanda_x100, unidad),
        "demanda_num_fmt": format_decimal_cl(demanda_x100),
        "umbral_reposicion_pct": umbral_rep,
        "umbral_critico_pct": umbral_crit,
        "precio_referencial_clp": int(precio_ref) if precio_ref is not None else None,
        "precio_referencial_fmt": format_clp(int(precio_ref)) if precio_ref is not None else "",
        "pct_disponible": pct,
        "pct_fmt": f"{str(pct).replace('.', ',')}%",
        "estado": status["estado"],
        "etiqueta": status["etiqueta"],
        "icono": status["icono"],
        "dias_cobertura": cobertura,
        "dias_cobertura_fmt": f"{str(cobertura).replace('.', ',')} días" if cobertura is not None else "Sin demanda",
        "alerta_cobertura": alerta_cobertura,
        "por_reponer": por_reponer,
        "reposicion_en_curso": en_curso,
    }


def list_products(
    conn: sqlite3.Connection,
    q: Optional[str] = None,
    categoria: Optional[str] = None,
) -> dict[str, Any]:
    """Lista productos activos filtrados y devuelve el resumen del semáforo."""
    cfg = get_config(conn)
    active_rep_ids = get_active_replenishment_product_ids(conn)

    all_rows = conn.execute(
        "SELECT * FROM productos WHERE activo = 1 ORDER BY nombre ASC"
    ).fetchall()

    resumen = {"verde": 0, "amarillo": 0, "rojo": 0, "total": len(all_rows)}
    all_enriched = []
    for r in all_rows:
        item = _enrich_product(r, active_rep_ids, cfg["plazo_reposicion_dias"])
        resumen[item["estado"]] += 1
        all_enriched.append(item)

    filtered = all_enriched
    if categoria and categoria != "Todas":
        filtered = [p for p in filtered if p["categoria"] == categoria]
    if q and q.strip():
        needle = q.strip().lower()
        filtered = [p for p in filtered if needle in p["nombre"].lower()]

    return {
        "productos": filtered,
        "resumen": resumen,
        "config": cfg,
    }


def get_product(conn: sqlite3.Connection, producto_id: int) -> dict[str, Any]:
    """Obtiene un producto enriquecido por ID o lanza ValueError."""
    cfg = get_config(conn)
    active_rep_ids = get_active_replenishment_product_ids(conn)
    row = conn.execute("SELECT * FROM productos WHERE id = ? AND activo = 1", (producto_id,)).fetchone()
    if row is None:
        raise ValueError("Producto no encontrado.")
    return _enrich_product(row, active_rep_ids, cfg["plazo_reposicion_dias"])


def adjust_stock(
    conn: sqlite3.Connection,
    producto_id: int,
    counted_raw: object,
    nota: Optional[str] = None,
) -> dict[str, Any]:
    """Ajusta el stock según conteo físico y registra un movimiento 'ajuste' atómico."""
    now = now_santiago_iso()
    with atomic_transaction(conn):
        row = conn.execute(
            "SELECT * FROM productos WHERE id = ? AND activo = 1", (producto_id,)
        ).fetchone()
        if row is None:
            raise ValueError("Producto no encontrado.")

        unidad = str(row["unidad"])
        counted_x100 = parse_qty_x100(counted_raw, unidad, allow_zero=True)
        antes_x100 = int(row["stock_actual_x100"])
        delta_x100 = counted_x100 - antes_x100

        conn.execute(
            "UPDATE productos SET stock_actual_x100 = ?, actualizado_en = ? WHERE id = ?",
            (counted_x100, now, producto_id),
        )
        conn.execute(
            """
            INSERT INTO movimientos_stock (
                producto_id, tipo, cantidad_delta_x100,
                stock_antes_x100, stock_despues_x100,
                referencia_tipo, referencia_id, nota, creado_en
            ) VALUES (?, 'ajuste', ?, ?, ?, 'conteo_fisico', NULL, ?, ?)
            """,
            (producto_id, delta_x100, antes_x100, counted_x100, (nota or "").strip() or "Conteo físico", now),
        )

    return {
        "producto": get_product(conn, producto_id),
        "stock_antes_fmt": format_qty(antes_x100, unidad),
        "stock_despues_fmt": format_qty(counted_x100, unidad),
        "delta_x100": delta_x100,
    }


def update_product_config(
    conn: sqlite3.Connection,
    producto_id: int,
    capacidad_max_raw: object,
    umbral_reposicion_raw: object,
    umbral_critico_raw: object,
    demanda_mensual_raw: object,
    precio_referencial_raw: object = None,
) -> dict[str, Any]:
    """Actualiza parámetros configurables de un producto."""
    row = conn.execute("SELECT * FROM productos WHERE id = ? AND activo = 1", (producto_id,)).fetchone()
    if row is None:
        raise ValueError("Producto no encontrado.")
    unidad = str(row["unidad"])

    cap_x100 = parse_qty_x100(capacidad_max_raw, unidad, allow_zero=False)
    demanda_x100 = parse_qty_x100(demanda_mensual_raw, unidad, allow_zero=True)

    try:
        umbral_rep = int(str(umbral_reposicion_raw).strip())
        umbral_crit = int(str(umbral_critico_raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("Los umbrales deben ser números enteros en porcentaje.") from exc

    if not (0 < umbral_rep <= 100):
        raise ValueError("El umbral de reposición debe estar entre 1% y 100%.")
    if not (0 <= umbral_crit < umbral_rep):
        raise ValueError("El umbral crítico debe ser mayor o igual a 0% y menor al umbral de reposición.")

    precio_ref = None
    if precio_referencial_raw is not None and str(precio_referencial_raw).strip() != "":
        precio_ref = parse_clp(precio_referencial_raw, allow_zero=False)

    now = now_santiago_iso()
    with atomic_transaction(conn):
        conn.execute(
            """
            UPDATE productos
            SET capacidad_max_x100 = ?,
                demanda_mensual_x100 = ?,
                umbral_reposicion_pct = ?,
                umbral_critico_pct = ?,
                precio_referencial_clp = ?,
                actualizado_en = ?
            WHERE id = ?
            """,
            (cap_x100, demanda_x100, umbral_rep, umbral_crit, precio_ref, now, producto_id),
        )
    return get_product(conn, producto_id)


def create_product(
    conn: sqlite3.Connection,
    nombre: str,
    categoria: str,
    unidad: str,
    stock_inicial_raw: object,
    capacidad_max_raw: object,
    demanda_mensual_raw: object,
    umbral_reposicion_raw: object = 50,
    umbral_critico_raw: object = 20,
    precio_referencial_raw: object = None,
) -> dict[str, Any]:
    """Crea un producto nuevo validando nombre único, categoría y unidad."""
    clean_name = (nombre or "").strip()
    if not clean_name:
        raise ValueError("El nombre del producto es obligatorio.")
    if categoria not in CATEGORIAS_VALIDAS:
        raise ValueError("Categoría inválida.")
    if unidad not in UNIDADES_VALIDAS:
        raise ValueError("Unidad inválida.")

    stock_x100 = parse_qty_x100(stock_inicial_raw, unidad, allow_zero=True)
    cap_x100 = parse_qty_x100(capacidad_max_raw, unidad, allow_zero=False)
    demanda_x100 = parse_qty_x100(demanda_mensual_raw, unidad, allow_zero=True)

    try:
        umbral_rep = int(str(umbral_reposicion_raw).strip())
        umbral_crit = int(str(umbral_critico_raw).strip())
    except (TypeError, ValueError) as exc:
        raise ValueError("Los umbrales deben ser números enteros.") from exc
    if not (0 < umbral_rep <= 100) or not (0 <= umbral_crit < umbral_rep):
        raise ValueError("Umbrales inválidos: crítico debe ser menor a reposición (1-100%).")

    precio_ref = None
    if precio_referencial_raw is not None and str(precio_referencial_raw).strip() != "":
        precio_ref = parse_clp(precio_referencial_raw, allow_zero=False)

    now = now_santiago_iso()
    try:
        with atomic_transaction(conn):
            cur = conn.execute(
                """
                INSERT INTO productos (
                    nombre, categoria, unidad, stock_actual_x100,
                    capacidad_max_x100, demanda_mensual_x100,
                    umbral_reposicion_pct, umbral_critico_pct,
                    precio_referencial_clp, activo, creado_en, actualizado_en
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1, ?, ?)
                """,
                (
                    clean_name,
                    categoria,
                    unidad,
                    stock_x100,
                    cap_x100,
                    demanda_x100,
                    umbral_rep,
                    umbral_crit,
                    precio_ref,
                    now,
                    now,
                ),
            )
            new_id = int(cur.lastrowid)
            if stock_x100 > 0:
                conn.execute(
                    """
                    INSERT INTO movimientos_stock (
                        producto_id, tipo, cantidad_delta_x100,
                        stock_antes_x100, stock_despues_x100,
                        referencia_tipo, referencia_id, nota, creado_en
                    ) VALUES (?, 'ajuste', ?, 0, ?, 'alta_producto', NULL, 'Stock inicial', ?)
                    """,
                    (new_id, stock_x100, stock_x100, now),
                )
    except sqlite3.IntegrityError as exc:
        raise ValueError(f"Ya existe un producto llamado '{clean_name}'.") from exc

    return get_product(conn, new_id)
