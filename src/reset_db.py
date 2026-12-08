"""Script independiente para reiniciar la base de datos desde cero (borra todo)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.config import get_db_path
from src.db import get_connection
from src.seed import seed_db

DROP_SQL = """
DROP TABLE IF EXISTS ordenes_reposicion_items;
DROP TABLE IF EXISTS ordenes_reposicion;
DROP TABLE IF EXISTS movimientos_stock;
DROP TABLE IF EXISTS ventas;
DROP TABLE IF EXISTS productos;
DROP TABLE IF EXISTS configuracion;
DROP TABLE IF EXISTS usuarios;
"""


def main() -> None:
    db_path = get_db_path()
    print(f"ATENCIÓN: Esta acción borrará TODOS los datos en: {db_path}")
    print("Se perderán ventas, movimientos, órdenes y ajustes, dejando solo los 9 productos demo.")
    confirm = input("Escribe exactamente REINICIAR para continuar: ").strip()
    if confirm != "REINICIAR":
        print("Operación cancelada. No se modificó la base de datos.")
        return

    conn = get_connection(db_path)
    try:
        conn.executescript(DROP_SQL)
        seed_db(conn=conn)
    finally:
        conn.close()

    print("Base de datos reiniciada con los datos semilla originales.")


if __name__ == "__main__":
    main()
