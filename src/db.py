"""Conexión SQLite, esquema de tablas y transacciones atómicas."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from src.config import get_db_path

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS productos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre TEXT NOT NULL UNIQUE,
    categoria TEXT NOT NULL CHECK (categoria IN ('Telas', 'Cortinas y Visillos', 'Espumas')),
    unidad TEXT NOT NULL CHECK (unidad IN ('m', 'paq', 'pl')),
    stock_actual_x100 INTEGER NOT NULL CHECK (stock_actual_x100 >= 0),
    capacidad_max_x100 INTEGER NOT NULL CHECK (capacidad_max_x100 > 0),
    demanda_mensual_x100 INTEGER NOT NULL CHECK (demanda_mensual_x100 >= 0),
    umbral_reposicion_pct INTEGER NOT NULL DEFAULT 50 CHECK (umbral_reposicion_pct > 0 AND umbral_reposicion_pct <= 100),
    umbral_critico_pct INTEGER NOT NULL DEFAULT 20 CHECK (umbral_critico_pct >= 0 AND umbral_critico_pct < umbral_reposicion_pct),
    precio_referencial_clp INTEGER NULL CHECK (precio_referencial_clp IS NULL OR precio_referencial_clp >= 0),
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL,
    actualizado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ventas (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    cantidad_x100 INTEGER NOT NULL CHECK (cantidad_x100 > 0),
    monto_clp INTEGER NOT NULL CHECK (monto_clp > 0),
    estado TEXT NOT NULL DEFAULT 'activa' CHECK (estado IN ('activa', 'anulada')),
    fecha_local TEXT NOT NULL,
    creado_en TEXT NOT NULL,
    anulado_en TEXT NULL,
    motivo_anulacion TEXT NULL
);

CREATE TABLE IF NOT EXISTS movimientos_stock (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    tipo TEXT NOT NULL CHECK (tipo IN ('venta', 'anulacion', 'recepcion', 'ajuste')),
    cantidad_delta_x100 INTEGER NOT NULL,
    stock_antes_x100 INTEGER NOT NULL,
    stock_despues_x100 INTEGER NOT NULL CHECK (stock_despues_x100 >= 0),
    referencia_tipo TEXT NULL,
    referencia_id INTEGER NULL,
    nota TEXT NULL,
    creado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS ordenes_reposicion (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    estado TEXT NOT NULL DEFAULT 'Pendiente' CHECK (estado IN ('Pendiente', 'En tránsito', 'Recibido', 'Cancelada')),
    creado_en TEXT NOT NULL,
    despachado_en TEXT NULL,
    fecha_estimada_llegada TEXT NULL,
    recibido_en TEXT NULL,
    cancelado_en TEXT NULL,
    nota TEXT NULL
);

CREATE TABLE IF NOT EXISTS ordenes_reposicion_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id INTEGER NOT NULL REFERENCES ordenes_reposicion(id),
    producto_id INTEGER NOT NULL REFERENCES productos(id),
    cantidad_pedida_x100 INTEGER NOT NULL CHECK (cantidad_pedida_x100 > 0),
    cantidad_recibida_x100 INTEGER NULL CHECK (cantidad_recibida_x100 IS NULL OR cantidad_recibida_x100 >= 0),
    UNIQUE (orden_id, producto_id)
);

CREATE TABLE IF NOT EXISTS configuracion (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL,
    actualizado_en TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT NOT NULL UNIQUE,
    nombre TEXT NOT NULL,
    rol TEXT NOT NULL CHECK (rol IN ('vendedor', 'bodega', 'admin')),
    password_hash TEXT NOT NULL,
    activo INTEGER NOT NULL DEFAULT 1,
    creado_en TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ventas_fecha_local ON ventas(fecha_local);
CREATE INDEX IF NOT EXISTS idx_movimientos_producto ON movimientos_stock(producto_id);
CREATE INDEX IF NOT EXISTS idx_ordenes_estado ON ordenes_reposicion(estado);
"""


def get_connection(db_path: Optional[Path] = None) -> sqlite3.Connection:
    """Abre una conexión SQLite con claves foráneas habilitadas y Row factory."""
    target = db_path if db_path is not None else get_db_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(target), isolation_level=None, timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA busy_timeout = 5000;")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    """Crea las tablas e índices si no existen."""
    conn.executescript(SCHEMA_SQL)


@contextmanager
def atomic_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """Ejecuta un bloque dentro de una transacción SQLite BEGIN IMMEDIATE."""
    conn.execute("BEGIN IMMEDIATE;")
    try:
        yield conn
    except Exception:
        conn.execute("ROLLBACK;")
        raise
    else:
        conn.execute("COMMIT;")
