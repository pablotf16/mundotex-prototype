"""Reglas de negocio puras, formateo chileno y aritmética exacta en centésimas."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from typing import Optional

from src.config import get_timezone

CATEGORIAS_VALIDAS = ("Telas", "Cortinas y Visillos", "Espumas")
UNIDADES_VALIDAS = ("m", "paq", "pl")


def now_santiago() -> datetime:
    """Retorna la fecha y hora actual en zona America/Santiago."""
    return datetime.now(get_timezone())


def now_santiago_iso() -> str:
    """Retorna timestamp ISO-8601 con offset en America/Santiago (precisión de segundos)."""
    return now_santiago().isoformat(timespec="seconds")


def today_santiago() -> str:
    """Retorna la fecha calendario local YYYY-MM-DD en America/Santiago."""
    return now_santiago().date().isoformat()


def parse_qty_x100(raw: object, unidad: str, allow_zero: bool = False) -> int:
    """Convierte una cantidad (ej. '3,5' o 3.5) a entero en centésimas sin errores de float.

    Para 'm' permite hasta 2 decimales. Para 'paq' y 'pl' exige enteros exactos.
    """
    if unidad not in UNIDADES_VALIDAS:
        raise ValueError(f"Unidad inválida: {unidad}")

    if raw is None:
        raise ValueError("Debes ingresar una cantidad.")

    text = str(raw).strip().replace(",", ".")
    if not text:
        raise ValueError("Debes ingresar una cantidad.")

    try:
        dec = Decimal(text)
    except InvalidOperation as exc:
        raise ValueError("Cantidad inválida. Usa números como 3,5 o 2.") from exc

    if not dec.is_finite():
        raise ValueError("Cantidad inválida.")

    if allow_zero:
        if dec < 0:
            raise ValueError("La cantidad no puede ser negativa.")
    else:
        if dec <= 0:
            raise ValueError("La cantidad debe ser mayor a 0.")

    scaled = dec * Decimal("100")
    if scaled != scaled.to_integral_value():
        raise ValueError("Solo se permiten hasta 2 decimales.")

    val_x100 = int(scaled)

    if unidad in ("paq", "pl") and val_x100 % 100 != 0:
        nombre_u = "paquetes" if unidad == "paq" else "planchas"
        raise ValueError(f"Para {nombre_u} ({unidad}) solo se permiten números enteros.")

    return val_x100


def parse_clp(raw: object, allow_zero: bool = False) -> int:
    """Convierte un monto en CLP a entero sin decimales."""
    if raw is None:
        raise ValueError("Debes ingresar un monto en CLP.")
    text = str(raw).strip().replace(".", "").replace("$", "").replace(" ", "")
    if not text:
        raise ValueError("Debes ingresar un monto en CLP.")
    if not text.lstrip("-").isdigit():
        raise ValueError("El monto en CLP debe ser un número entero.")
    amount = int(text)
    if allow_zero:
        if amount < 0:
            raise ValueError("El monto no puede ser negativo.")
    else:
        if amount <= 0:
            raise ValueError("El monto debe ser mayor a $0.")
    return amount


def format_decimal_cl(val_x100: int) -> str:
    """Formatea un entero en centésimas con coma decimal (sin ceros innecesarios)."""
    sign = "-" if val_x100 < 0 else ""
    abs_val = abs(val_x100)
    entero = abs_val // 100
    frac = abs_val % 100
    if frac == 0:
        return f"{sign}{entero}"
    frac_str = f"{frac:02d}".rstrip("0")
    return f"{sign}{entero},{frac_str}"


def format_qty(val_x100: int, unidad: str) -> str:
    """Formatea cantidad con su unidad en formato chileno (ej. '48,5 m')."""
    return f"{format_decimal_cl(val_x100)} {unidad}"


def format_clp(amount: int) -> str:
    """Formatea monto en pesos chilenos con separador de miles '.' (ej. '$200.000')."""
    sign = "-" if amount < 0 else ""
    formatted = f"{abs(int(amount)):,}".replace(",", ".")
    return f"{sign}${formatted}"


def format_dt_cl(iso_str: Optional[str]) -> str:
    """Convierte timestamp ISO-8601 a 'dd-mm-aaaa hh:mm' en hora de Santiago."""
    if not iso_str:
        return ""
    dt = datetime.fromisoformat(iso_str)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=get_timezone())
    else:
        dt = dt.astimezone(get_timezone())
    return dt.strftime("%d-%m-%Y %H:%M")


def format_date_cl(date_str: Optional[str]) -> str:
    """Convierte 'YYYY-MM-DD' a 'dd-mm-aaaa'."""
    if not date_str:
        return ""
    d = date.fromisoformat(date_str[:10])
    return d.strftime("%d-%m-%Y")


def compute_pct(stock_x100: int, cap_x100: int) -> float:
    """Calcula % disponible redondeado a 1 decimal para visualización."""
    if cap_x100 <= 0:
        return 0.0
    return round((stock_x100 / cap_x100) * 100, 1)


def compute_status(
    stock_x100: int,
    cap_x100: int,
    umbral_reposicion_pct: int,
    umbral_critico_pct: int,
) -> dict[str, str]:
    """Determina el estado del semáforo con aritmética entera exacta.

    - Verde ('OK'): % disponible > umbral_reposicion_pct
    - Amarillo ('Reponer'): umbral_critico_pct < % disponible <= umbral_reposicion_pct
    - Rojo ('Crítico'): % disponible <= umbral_critico_pct (incluye stock 0)
    """
    lhs = stock_x100 * 100
    if lhs > umbral_reposicion_pct * cap_x100:
        return {"estado": "verde", "etiqueta": "OK", "icono": "●"}
    if lhs > umbral_critico_pct * cap_x100:
        return {"estado": "amarillo", "etiqueta": "Reponer", "icono": "▲"}
    return {"estado": "rojo", "etiqueta": "Crítico", "icono": "■"}


def is_below_replenish_threshold(
    stock_x100: int,
    cap_x100: int,
    umbral_reposicion_pct: int,
) -> bool:
    """Retorna True si el % disponible es <= umbral_reposicion_pct."""
    return (stock_x100 * 100) <= (umbral_reposicion_pct * cap_x100)


def compute_coverage_days(stock_x100: int, demanda_mensual_x100: int) -> Optional[float]:
    """Calcula días de cobertura estimados: stock / (demanda_mensual / 30)."""
    if demanda_mensual_x100 <= 0:
        return None
    daily_demand = demanda_mensual_x100 / 30.0
    return round(stock_x100 / daily_demand, 1)
