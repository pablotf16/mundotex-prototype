"""Servicio de datos agregados para el Panel de Control (Inicio)."""

from __future__ import annotations

import sqlite3
from datetime import timedelta
from typing import Any

from src.domain import (
    format_clp,
    format_qty,
    now_santiago,
)
from src.services.inventario import list_products
from src.services.ventas import get_daily_sales


def _svg_donut_segments(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Calcula dasharray y dashoffset sobre una circunferencia de radio 54 (C=339.29)."""
    circumference = 339.292
    total = sum(it["valor"] for it in items)
    if total <= 0:
        return []
    offset = 0.0
    segments = []
    for it in items:
        frac = it["valor"] / total
        length = round(frac * circumference, 2)
        pct = round(frac * 100)
        segments.append(
            {
                **it,
                "pct": pct,
                "dash": f"{length} {circumference}",
                "offset": round(-offset, 2),
            }
        )
        offset += length
    return segments


def _svg_area_chart(points: list[dict[str, Any]]) -> dict[str, Any]:
    """Genera coordenadas SVG (360x140) para la evolución de ventas de los últimos 7 días."""
    w, h = 360.0, 140.0
    pad_l, pad_r, pad_t, pad_b = 44.0, 14.0, 14.0, 26.0
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    max_val = max((p["valor"] for p in points), default=0)
    scale_max = max(max_val, 200000)

    coords = []
    n = len(points)
    for idx, pt in enumerate(points):
        x = pad_l + (plot_w * idx / max(n - 1, 1))
        y = pad_t + plot_h - (pt["valor"] / scale_max) * plot_h
        coords.append({"x": round(x, 1), "y": round(y, 1), **pt})

    polyline = " ".join(f"{c['x']},{c['y']}" for c in coords)
    base_y = pad_t + plot_h
    area = f"{coords[0]['x']},{base_y} {polyline} {coords[-1]['x']},{base_y}" if coords else ""

    y_ticks = [
        {"y": round(pad_t + plot_h, 1), "label": "$0"},
        {"y": round(pad_t + plot_h / 2, 1), "label": format_clp(scale_max // 2)},
        {"y": round(pad_t, 1), "label": format_clp(scale_max)},
    ]
    return {
        "coords": coords,
        "polyline": polyline,
        "area": area,
        "y_ticks": y_ticks,
        "base_y": round(base_y, 1),
    }


def get_dashboard_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    """Construye métricas en tiempo real desde SQLite para el Panel de Control."""
    inv = list_products(conn)
    productos = inv["productos"]
    resumen = inv["resumen"]
    diario = get_daily_sales(conn)

    hoy = now_santiago().date()
    inicio_mes = hoy.replace(day=1).isoformat()
    hace_30_dias = (hoy - timedelta(days=29)).isoformat()

    row_mes = conn.execute(
        "SELECT COALESCE(SUM(monto_clp), 0) AS total FROM ventas WHERE estado = 'activa' AND fecha_local >= ?",
        (inicio_mes,),
    ).fetchone()
    ventas_mes_clp = int(row_mes["total"]) if row_mes else 0

    ordenes_activas_row = conn.execute(
        "SELECT COUNT(*) AS cnt FROM ordenes_reposicion WHERE estado IN ('Pendiente', 'En tránsito')"
    ).fetchone()
    ordenes_activas_count = int(ordenes_activas_row["cnt"]) if ordenes_activas_row else 0

    # Alertas de reposición (productos <= umbral), ordenados por % disponible ascendente
    alertas_productos = sorted(
        [p for p in productos if p["por_reponer"]],
        key=lambda p: p["pct_disponible"],
    )
    for p in alertas_productos:
        umbral_x100 = (p["capacidad_max_x100"] * p["umbral_reposicion_pct"]) // 100
        p["umbral_qty_fmt"] = format_qty(umbral_x100, p["unidad"])

    # Gráfico Donut: Ventas últimos 30 días por categoría o Distribución de stock
    sales_cat_rows = conn.execute(
        """
        SELECT p.categoria, COALESCE(SUM(v.monto_clp), 0) AS total
        FROM ventas v
        JOIN productos p ON p.id = v.producto_id
        WHERE v.estado = 'activa' AND v.fecha_local >= ?
        GROUP BY p.categoria
        """,
        (hace_30_dias,),
    ).fetchall()
    sales_by_cat = {r["categoria"]: int(r["total"]) for r in sales_cat_rows}
    total_30d = sum(sales_by_cat.values())

    cat_colors = {
        "Telas": "#2563eb",
        "Cortinas y Visillos": "#8b5cf6",
        "Espumas": "#14b8a6",
    }

    if total_30d > 0:
        donut_title = "Ventas por categoría (30 días)"
        donut_center = format_clp(total_30d)
        raw_items = [
            {
                "label": cat,
                "valor": sales_by_cat.get(cat, 0),
                "color": col,
                "valor_fmt": format_clp(sales_by_cat.get(cat, 0)),
            }
            for cat, col in cat_colors.items()
            if sales_by_cat.get(cat, 0) > 0
        ]
    else:
        donut_title = "Productos por categoría"
        donut_center = f"{resumen['total']} SKU"
        counts_by_cat: dict[str, int] = {}
        for p in productos:
            counts_by_cat[p["categoria"]] = counts_by_cat.get(p["categoria"], 0) + 1
        raw_items = [
            {
                "label": cat,
                "valor": counts_by_cat.get(cat, 0),
                "color": col,
                "valor_fmt": f"{counts_by_cat.get(cat, 0)} prod.",
            }
            for cat, col in cat_colors.items()
            if counts_by_cat.get(cat, 0) > 0
        ]

    donut_segments = _svg_donut_segments(raw_items)

    # Gráfico Evolución: últimos 7 días calendario en Santiago
    start_7d = (hoy - timedelta(days=6)).isoformat()
    daily_rows = conn.execute(
        """
        SELECT fecha_local, COALESCE(SUM(monto_clp), 0) AS total
        FROM ventas
        WHERE estado = 'activa' AND fecha_local >= ?
        GROUP BY fecha_local
        """,
        (start_7d,),
    ).fetchall()
    daily_map = {r["fecha_local"]: int(r["total"]) for r in daily_rows}
    points_7d = []
    for offset in range(6, -1, -1):
        d = hoy - timedelta(days=offset)
        iso_d = d.isoformat()
        val = daily_map.get(iso_d, 0)
        points_7d.append(
            {
                "fecha": iso_d,
                "label": d.strftime("%d/%m"),
                "valor": val,
                "valor_fmt": format_clp(val),
            }
        )

    return {
        "diario": diario,
        "ventas_mes_clp": ventas_mes_clp,
        "ventas_mes_fmt": format_clp(ventas_mes_clp),
        "total_productos": resumen["total"],
        "resumen": resumen,
        "alertas_count": len(alertas_productos),
        "alertas_productos": alertas_productos,
        "ordenes_activas_count": ordenes_activas_count,
        "donut_title": donut_title,
        "donut_center": donut_center,
        "donut_segments": donut_segments,
        "evolucion": _svg_area_chart(points_7d),
    }
