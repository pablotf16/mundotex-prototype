"""Fixtures de pruebas con base de datos SQLite temporal aislada y helpers de sesión."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app import create_app
from src.db import get_connection
from src.seed import seed_db

TEST_PASSWORDS = {
    "admin": "test-admin-pw",
    "vendedor": "test-vendedor-pw",
    "bodega": "test-bodega-pw",
}


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    path = tmp_path / "test_mundotex.db"
    seed_db(db_path=path, demo_passwords=TEST_PASSWORDS)
    return path


@pytest.fixture()
def conn(db_path: Path):
    c = get_connection(db_path)
    yield c
    c.close()


@pytest.fixture()
def anon_client(db_path: Path):
    app = create_app(db_path=db_path)
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


@pytest.fixture()
def client(anon_client):
    """Cliente autenticado como Administrador/Dueño para pruebas funcionales generales."""
    resp = anon_client.post(
        "/login",
        data={"username": "admin", "password": TEST_PASSWORDS["admin"]},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return anon_client


@pytest.fixture()
def app_instance(db_path: Path):
    app = create_app(db_path=db_path)
    app.config["TESTING"] = True
    return app
