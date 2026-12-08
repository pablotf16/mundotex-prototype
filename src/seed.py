"""Carga idempotente de los 9 productos semilla, configuración inicial y usuarios."""

from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

from werkzeug.security import generate_password_hash

from src.config import get_demo_passwords
from src.db import atomic_transaction, get_connection, init_schema
from src.domain import now_santiago_iso

SEED_PRODUCTS = [
    # (nombre, categoria, unidad, demanda_mensual_x100, capacidad_max_x100, stock_inicial_x100)
    ("Bi Stretch Liso", "Telas", "m", 30000, 10000, 5200),
    ("Razo Satín", "Telas", "m", 15000, 8000, 6400),
    ("Chenille", "Telas", "m", 9000, 6000, 4500),
    ("Lino Tapiz", "Telas", "m", 8000, 5000, 2200),
    ("Polilona", "Telas", "m", 8000, 5000, 4000),
    ("Lona Brasilera", "Telas", "m", 8000, 5000, 800),
    ("Espumas (varias densidades)", "Espumas", "pl", 6000, 4000, 3000),
    ("Cortinas Blackout", "Cortinas y Visillos", "paq", 4000, 3000, 2000),
    ("Visillos", "Cortinas y Visillos", "paq", 3000, 2500, 2500),
]

SEED_CONFIG = {
    "meta_diaria_clp": "200000",
    "plazo_reposicion_dias": "10",
    "umbral_reposicion_default_pct": "50",
    "umbral_critico_default_pct": "20",
}

SEED_USERS = [
    ("vendedor", "Vendedor Viña", "vendedor"),
    ("bodega", "Bodega Santiago", "bodega"),
    ("admin", "Administrador / Dueño", "admin"),
]


def seed_db(
    conn: Optional[sqlite3.Connection] = None,
    db_path: Optional[Path] = None,
    demo_passwords: Optional[dict[str, str]] = None,
) -> None:
    """Inicializa el esquema e inserta datos semilla de forma idempotente."""
    own_conn = conn is None
    if own_conn:
        conn = get_connection(db_path)

    passwords = demo_passwords if demo_passwords is not None else get_demo_passwords()

    try:
        init_schema(conn)
        now = now_santiago_iso()
        with atomic_transaction(conn):
            for nombre, categoria, unidad, demanda, cap_max, stock_ini in SEED_PRODUCTS:
                conn.execute(
                    """
                    INSERT OR IGNORE INTO productos (
                        nombre, categoria, unidad, stock_actual_x100,
                        capacidad_max_x100, demanda_mensual_x100,
                        umbral_reposicion_pct, umbral_critico_pct,
                        precio_referencial_clp, activo, creado_en, actualizado_en
                    ) VALUES (?, ?, ?, ?, ?, ?, 50, 20, NULL, 1, ?, ?)
                    """,
                    (nombre, categoria, unidad, stock_ini, cap_max, demanda, now, now),
                )
            for clave, valor in SEED_CONFIG.items():
                conn.execute(
                    """
                    INSERT OR IGNORE INTO configuracion (clave, valor, actualizado_en)
                    VALUES (?, ?, ?)
                    """,
                    (clave, valor, now),
                )
            for username, nombre, rol in SEED_USERS:
                raw_pw = passwords.get(rol) or passwords.get(username)
                if not raw_pw:
                    raise ValueError(f"Falta contraseña inicial para el rol '{rol}'.")
                pw_hash = generate_password_hash(raw_pw)
                conn.execute(
                    """
                    INSERT OR IGNORE INTO usuarios (
                        username, nombre, rol, password_hash, activo, creado_en
                    ) VALUES (?, ?, ?, ?, 1, ?)
                    """,
                    (username, nombre, rol, pw_hash, now),
                )
    finally:
        if own_conn:
            conn.close()


if __name__ == "__main__":
    seed_db()
    print("Base de datos inicializada con datos semilla (idempotente).")
