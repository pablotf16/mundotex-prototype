"""Batería de pruebas automatizadas del prototipo MundoTex (Auditoría + MVP)."""

from __future__ import annotations

import io
from openpyxl import load_workbook

from conftest import TEST_PASSWORDS
from src.seed import seed_db


def _login_as(app, username: str):
    c = app.test_client()
    resp = c.post(
        "/login",
        data={"username": username, "password": TEST_PASSWORDS[username]},
        follow_redirects=False,
    )
    assert resp.status_code == 302
    return c


def _get_product_by_name(client, nombre: str) -> dict:
    resp = client.get("/api/productos")
    assert resp.status_code == 200
    for p in resp.get_json()["productos"]:
        if p["nombre"] == nombre:
            return p
    raise AssertionError(f"Producto no encontrado: {nombre}")


def test_seed_idempotency_units_and_users(conn, db_path):
    seed_db(db_path=db_path, demo_passwords=TEST_PASSWORDS)
    seed_db(db_path=db_path, demo_passwords=TEST_PASSWORDS)
    prods = conn.execute("SELECT nombre, unidad, capacidad_max_x100 FROM productos").fetchall()
    assert len(prods) == 9
    by_name = {r["nombre"]: r for r in prods}
    assert by_name["Bi Stretch Liso"]["capacidad_max_x100"] == 10000
    assert by_name["Cortinas Blackout"]["unidad"] == "paq"
    assert by_name["Visillos"]["unidad"] == "paq"

    users = conn.execute("SELECT username, rol FROM usuarios").fetchall()
    assert {(u["username"], u["rol"]) for u in users} == {
        ("vendedor", "vendedor"),
        ("bodega", "bodega"),
        ("admin", "admin"),
    }


def test_auth_required_and_login_logout(anon_client):
    # Sin sesión: web redirige a /login y API devuelve 401
    assert anon_client.get("/inventario").status_code == 302
    assert anon_client.get("/vender").status_code == 302
    assert anon_client.get("/reposicion").status_code == 302
    assert anon_client.get("/respaldo").status_code == 302
    assert anon_client.get("/api/productos").status_code == 401
    assert anon_client.get("/api/respaldo/db").status_code == 401

    # Credenciales inválidas
    bad = anon_client.post("/login", data={"username": "admin", "password": "wrong"})
    assert bad.status_code == 200
    assert "incorrectos" in bad.data.decode("utf-8").lower()

    # Login válido + logout
    ok = anon_client.post("/login", data={"username": "vendedor", "password": TEST_PASSWORDS["vendedor"]})
    assert ok.status_code == 302
    assert anon_client.get("/vender").status_code == 200

    out = anon_client.post("/logout")
    assert out.status_code == 302
    assert anon_client.get("/vender").status_code == 302


def test_rbac_roles_matrix(app_instance):
    c_vendedor = _login_as(app_instance, "vendedor")
    c_bodega = _login_as(app_instance, "bodega")
    c_admin = _login_as(app_instance, "admin")

    # Vendedor: puede vender y crear orden, pero NO despachar, editar config ni respaldar
    assert c_vendedor.get("/vender").status_code == 200
    assert c_vendedor.get("/respaldo").status_code == 403
    assert c_vendedor.get("/api/exportar/inventario").status_code == 403
    assert c_vendedor.get("/api/respaldo/db").status_code == 403
    assert c_vendedor.put("/api/configuracion", json={"meta_diaria_clp": 100000, "plazo_reposicion_dias": 10}).status_code == 403

    lona = _get_product_by_name(c_vendedor, "Lona Brasilera")
    ord_resp = c_vendedor.post("/api/ordenes", json={"items": [{"producto_id": lona["id"], "cantidad": "42"}]})
    assert ord_resp.status_code == 201
    oid = ord_resp.get_json()["orden"]["id"]

    assert c_vendedor.post(f"/api/ordenes/{oid}/despachar", json={}).status_code == 403

    # Bodega Santiago: NO puede vender, recibir ni respaldar, pero SÍ despachar
    assert c_bodega.get("/inventario").status_code == 200
    assert c_bodega.get("/reposicion").status_code == 200
    assert c_bodega.get("/vender").status_code == 403
    assert c_bodega.get("/respaldo").status_code == 403
    assert c_bodega.post("/api/ventas", json={"producto_id": lona["id"], "cantidad": "1", "monto_clp": 1000}).status_code == 403
    assert c_bodega.get("/api/respaldo/db").status_code == 403
    assert c_bodega.post(f"/api/ordenes/{oid}/despachar", json={}).status_code == 200
    assert c_bodega.post(f"/api/ordenes/{oid}/recibir", json={}).status_code == 403

    # Vendedor recibe en Tienda Viña
    assert c_vendedor.post(f"/api/ordenes/{oid}/recibir", json={}).status_code == 200

    # Admin: acceso total incluido respaldo .db
    assert c_admin.get("/respaldo").status_code == 200
    db_resp = c_admin.get("/api/respaldo/db")
    assert db_resp.status_code == 200
    assert db_resp.data.startswith(b"SQLite format 3\x00")


def test_case_1_sale_crosses_threshold_and_appears_in_suggested(client):
    bi = _get_product_by_name(client, "Bi Stretch Liso")
    assert bi["stock_fmt"] == "52 m"
    assert bi["estado"] == "verde"

    resp = client.post(
        "/api/ventas",
        json={"producto_id": bi["id"], "cantidad": "3,5", "monto_clp": 17500},
    )
    assert resp.status_code == 201
    data = resp.get_json()
    assert data["producto"]["stock_fmt"] == "48,5 m"
    assert data["producto"]["pct_disponible"] == 48.5
    assert data["producto"]["estado"] == "amarillo"
    assert data["producto"]["etiqueta"] == "Reponer"
    assert data["alerta_reposicion"] is not None
    assert "48,5 m" in data["alerta_reposicion"]

    sug_resp = client.get("/api/reposicion/sugeridos")
    assert sug_resp.status_code == 200
    sug_names = [p["nombre"] for p in sug_resp.get_json()["sugeridos"]]
    assert "Bi Stretch Liso" in sug_names


def test_case_2_sale_exceeding_stock_is_rejected(client):
    lona = _get_product_by_name(client, "Lona Brasilera")
    assert lona["stock_fmt"] == "8 m"

    resp = client.post(
        "/api/ventas",
        json={"producto_id": lona["id"], "cantidad": "10", "monto_clp": 40000},
    )
    assert resp.status_code == 400
    assert "Solo quedan 8 m disponibles" in resp.get_json()["error"]

    lona_after = _get_product_by_name(client, "Lona Brasilera")
    assert lona_after["stock_fmt"] == "8 m"


def test_case_2b_zero_clp_and_decimal_paq_rejected(client):
    bi = _get_product_by_name(client, "Bi Stretch Liso")
    resp = client.post(
        "/api/ventas",
        json={"producto_id": bi["id"], "cantidad": "1", "monto_clp": 0},
    )
    assert resp.status_code == 400

    visillos = _get_product_by_name(client, "Visillos")
    assert visillos["unidad"] == "paq"
    resp_paq = client.post(
        "/api/ventas",
        json={"producto_id": visillos["id"], "cantidad": "1,5", "monto_clp": 10000},
    )
    assert resp_paq.status_code == 400
    assert "paquetes (paq)" in resp_paq.get_json()["error"]


def test_case_3_multiple_0_1m_sales_exact_decimal(client):
    razo = _get_product_by_name(client, "Razo Satín")
    assert razo["stock_actual_x100"] == 6400

    for _ in range(10):
        resp = client.post(
            "/api/ventas",
            json={"producto_id": razo["id"], "cantidad": "0,1", "monto_clp": 1000},
        )
        assert resp.status_code == 201

    razo_after = _get_product_by_name(client, "Razo Satín")
    assert razo_after["stock_actual_x100"] == 6300
    assert razo_after["stock_fmt"] == "63 m"


def test_case_4_multiple_sales_and_cancel_restores_stock_and_goal(client):
    polilona = _get_product_by_name(client, "Polilona")
    r1 = client.post(
        "/api/ventas",
        json={"producto_id": polilona["id"], "cantidad": "2", "monto_clp": 50000},
    )
    r2 = client.post(
        "/api/ventas",
        json={"producto_id": polilona["id"], "cantidad": "3", "monto_clp": 150000},
    )
    assert r1.status_code == 201
    assert r2.status_code == 201
    assert r2.get_json()["diario"]["total_clp"] == 200000
    assert r2.get_json()["diario"]["meta_superada"] is True

    venta_id_2 = r2.get_json()["venta_id"]
    anular = client.post(f"/api/ventas/{venta_id_2}/anular", json={"motivo": "Error de digitación"})
    assert anular.status_code == 200
    anular_data = anular.get_json()
    assert anular_data["diario"]["total_clp"] == 50000
    assert anular_data["diario"]["meta_superada"] is False
    assert anular_data["diario"]["restante_clp"] == 150000
    assert anular_data["producto"]["stock_fmt"] == "38 m"


def test_case_5_and_6_order_lifecycle_idempotent_receive_and_duplicate_block(client):
    lona = _get_product_by_name(client, "Lona Brasilera")
    assert lona["stock_fmt"] == "8 m"
    assert lona["estado"] == "rojo"

    create_resp = client.post(
        "/api/ordenes",
        json={"items": [{"producto_id": lona["id"], "cantidad": "42"}]},
    )
    assert create_resp.status_code == 201
    orden_id = create_resp.get_json()["orden"]["id"]

    dup_resp = client.post(
        "/api/ordenes",
        json={"items": [{"producto_id": lona["id"], "cantidad": "10"}]},
    )
    assert dup_resp.status_code == 409
    assert "reposición en curso" in dup_resp.get_json()["error"].lower()

    lona_en_curso = _get_product_by_name(client, "Lona Brasilera")
    assert lona_en_curso["reposicion_en_curso"] is True

    disp = client.post(f"/api/ordenes/{orden_id}/despachar", json={})
    assert disp.status_code == 200
    assert disp.get_json()["orden"]["estado"] == "En tránsito"

    rec1 = client.post(f"/api/ordenes/{orden_id}/recibir", json={})
    assert rec1.status_code == 200
    assert rec1.get_json()["orden"]["estado"] == "Recibido"

    rec2 = client.post(f"/api/ordenes/{orden_id}/recibir", json={})
    assert rec2.status_code == 409

    lona_final = _get_product_by_name(client, "Lona Brasilera")
    assert lona_final["stock_fmt"] == "50 m"
    assert lona_final["estado"] == "verde"
    assert lona_final["reposicion_en_curso"] is False


def test_case_7_export_csv_and_xlsx_chile_format(client):
    bi = _get_product_by_name(client, "Bi Stretch Liso")
    r1 = client.post(
        "/api/ventas",
        json={"producto_id": bi["id"], "cantidad": "3,5", "monto_clp": 17500},
    )
    assert r1.status_code == 201
    r2 = client.post(
        "/api/ventas",
        json={"producto_id": bi["id"], "cantidad": "1", "monto_clp": 5000},
    )
    vid2 = r2.get_json()["venta_id"]
    client.post(f"/api/ventas/{vid2}/anular", json={"motivo": "Prueba CSV"})

    inv_csv = client.get("/api/exportar/inventario?formato=csv")
    assert inv_csv.status_code == 200
    raw_bytes = inv_csv.data
    assert raw_bytes.startswith(b"\xef\xbb\xbf")
    text = raw_bytes.decode("utf-8-sig")
    lines = text.splitlines()
    assert lines[0].startswith("Producto;Categoría;Unidad;Stock actual;")
    assert any("Bi Stretch Liso;Telas;m;48,5;" in ln for ln in lines)
    assert any("Cortinas Blackout;Cortinas y Visillos;paq;" in ln for ln in lines)

    ven_csv = client.get("/api/exportar/ventas?formato=csv")
    assert ven_csv.status_code == 200
    vtext = ven_csv.data.decode("utf-8-sig")
    assert ";3,5;m;17500;Activa;" in vtext
    assert ";1;m;5000;Anulada;" in vtext

    inv_xlsx = client.get("/api/exportar/inventario?formato=xlsx")
    assert inv_xlsx.status_code == 200
    wb = load_workbook(io.BytesIO(inv_xlsx.data))
    ws = wb.active
    assert ws.cell(1, 1).value == "Producto"
    assert ws.max_row == 10


def test_physical_count_adjustment_and_cancel_pending_order(client):
    visillos = _get_product_by_name(client, "Visillos")
    adj = client.post(
        f"/api/productos/{visillos['id']}/ajuste",
        json={"cantidad_contada": "20", "nota": "Conteo físico semanal"},
    )
    assert adj.status_code == 200
    assert adj.get_json()["producto"]["stock_fmt"] == "20 paq"

    lino = _get_product_by_name(client, "Lino Tapiz")
    ord_resp = client.post(
        "/api/ordenes",
        json={"items": [{"producto_id": lino["id"], "cantidad": "28"}]},
    )
    assert ord_resp.status_code == 201
    oid = ord_resp.get_json()["orden"]["id"]

    canc = client.post(f"/api/ordenes/{oid}/cancelar", json={})
    assert canc.status_code == 200
    assert canc.get_json()["orden"]["estado"] == "Cancelada"

    lino_after = _get_product_by_name(client, "Lino Tapiz")
    assert lino_after["reposicion_en_curso"] is False


def test_dashboard_inicio_and_search_query(client, app_instance):
    assert app_instance.test_client().get("/inicio").status_code == 302
    dash = client.get("/inicio")
    assert dash.status_code == 200
    html = dash.data.decode("utf-8")
    assert "Panel de Control" in html
    assert "Alertas de reposición" in html
    assert "Lona Brasilera" in html
    assert "Lino Tapiz" in html

    inv_q = client.get("/inventario?q=Bi")
    assert inv_q.status_code == 200
    assert 'value="Bi"' in inv_q.data.decode("utf-8")
