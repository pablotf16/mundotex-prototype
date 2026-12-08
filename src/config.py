"""Configuración de la aplicación cargada desde .env."""

from __future__ import annotations

import os
import secrets
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / ".env")
_FALLBACK_SECRET = secrets.token_hex(32)


def get_secret_key() -> str:
    """Retorna la clave secreta de sesión desde .env o genera una efímera local."""
    val = os.getenv("SECRET_KEY", "").strip()
    return val if val else _FALLBACK_SECRET


def get_demo_passwords() -> dict[str, str]:
    """Obtiene las contraseñas iniciales de demostración desde .env."""
    return {
        "admin": os.getenv("DEMO_PASS_ADMIN", "").strip() or "admin123",
        "vendedor": os.getenv("DEMO_PASS_VENDEDOR", "").strip() or "vina123",
        "bodega": os.getenv("DEMO_PASS_BODEGA", "").strip() or "santiago123",
    }


def get_host() -> str:
    """Retorna el host local; por seguridad solo se permite 127.0.0.1 por defecto."""
    host = os.getenv("HOST", "127.0.0.1").strip() or "127.0.0.1"
    return host


def get_port() -> int:
    """Retorna el puerto HTTP local (no privilegiado)."""
    raw = os.getenv("PORT", "5000").strip()
    try:
        port = int(raw)
    except ValueError:
        return 5000
    return port if 1024 <= port <= 65535 else 5000


def get_db_path() -> Path:
    """Resuelve la ruta de la base de datos SQLite dentro del proyecto."""
    raw = os.getenv("DB_PATH", "data/mundotex.db").strip() or "data/mundotex.db"
    path = Path(raw)
    if not path.is_absolute():
        path = BASE_DIR / path
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def get_timezone() -> ZoneInfo:
    """Retorna la zona horaria configurada (por defecto America/Santiago)."""
    tz_name = os.getenv("TIMEZONE", "America/Santiago").strip() or "America/Santiago"
    return ZoneInfo(tz_name)


def is_debug() -> bool:
    """Indica si el modo debug de Flask está activo."""
    return os.getenv("FLASK_DEBUG", "0").strip() in {"1", "true", "True"}
