# Pruebas y Operación — MundoTex

## 1. Instalación Inicial

Requiere **Python 3.11 o superior** con `venv` y `pip`. No utiliza servicios externos ni instalaciones globales.

```bash
# Linux / macOS
cd /home/master/.gemini/antigravity/scratch/mundotex-prototype
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
cp .env.example .env   # Ajustar SECRET_KEY y contraseñas DEMO_PASS_*
```

```bat
:: Windows
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
copy .env.example .env
```

---

## 2. Arranque y Detención

La aplicación escucha exclusivamente en **`127.0.0.1`** (puerto `5000` por defecto, configurable en `.env`).

* **Linux / macOS:**
  * Iniciar: `./iniciar.sh` (guarda PID en `data/mundotex.pid` y log en `data/mundotex.log`).
  * Detener: `./detener.sh`
* **Windows:**
  * Iniciar: `iniciar.bat`
  * Detener: `detener.bat`

---

## 3. Respaldo y Reinicio de Datos

* **Respaldo en caliente desde la web (`admin`):** Ingresar a **Respaldos** (`/respaldo`) y presionar **Descargar Respaldo SQLite (.db)**. Utiliza `sqlite3.Connection.backup()` para obtener una copia consistente sin detener el servidor.
* **Respaldo manual en disco:** Detener el servidor y copiar `data/mundotex.db`.
* **Reinicio completo de demostración:**
  > **ADVERTENCIA:** Elimina permanentemente todas las ventas, movimientos, órdenes, usuarios y cambios en productos, restaurando los 9 productos semilla y los 3 usuarios iniciales.

  ```bash
  .venv/bin/python -m src.reset_db
  ```
  El script solicita escribir exactamente `REINICIAR` para confirmar.

---

## 4. Batería de Pruebas Automatizadas (`pytest`)

Las pruebas viven en [tests/test_mvp.py](file:///home/master/.gemini/antigravity/scratch/mundotex-prototype/tests/test_mvp.py) y corren sobre una base SQLite temporal aislada ([tests/conftest.py](file:///home/master/.gemini/antigravity/scratch/mundotex-prototype/tests/conftest.py)), sin alterar `data/mundotex.db`.

Ejecución:

```bash
cd /home/master/.gemini/antigravity/scratch/mundotex-prototype
.venv/bin/pytest -v
```

### Casos cubiertos (12/12)
1. `test_seed_idempotency_units_and_users`: Verifica idempotencia del seed, `100 m` en *Bi Stretch Liso*, unidad `paq` en cortinas/visillos y los 3 usuarios.
2. `test_auth_required_and_login_logout`: Verifica redirección `302` a `/login`, `401` en API sin sesión, rechazo de clave incorrecta y cierre de sesión.
3. `test_rbac_roles_matrix`: Verifica permisos cruzados de `vendedor`, `bodega` y `admin` (incluyendo descarga `.db` válida con cabecera `SQLite format 3\x00`).
4. `test_case_1_sale_crosses_threshold_and_appears_in_suggested`: Venta de `3,5 m` de *Bi Stretch Liso* (`52 m → 48,5 m`), estado `amarillo` y sugerido en reposición.
5. `test_case_2_sale_exceeding_stock_is_rejected`: Rechazo de venta superior al stock disponible sin modificar inventario.
6. `test_case_2b_zero_clp_and_decimal_paq_rejected`: Rechazo de venta `$0` y rechazo de decimales en unidad `paq`.
7. `test_case_3_multiple_0_1m_sales_exact_decimal`: 10 ventas de `0,1 m` sobre `64 m` dan exactamente `63 m` (`6300` centésimas).
8. `test_case_4_multiple_sales_and_cancel_restores_stock_and_goal`: Cálculo de meta diaria y devolución de stock al anular.
9. `test_case_5_and_6_order_lifecycle_idempotent_receive_and_duplicate_block`: Flujo `Pendiente → En tránsito → Recibido`, bloqueo de doble recepción (`409`) y bloqueo de orden duplicada (`409`).
10. `test_case_7_export_csv_and_xlsx_chile_format`: Validación de BOM UTF-8, `;`, comas decimales, tildes, estado `Anulada` y `.xlsx`.
11. `test_physical_count_adjustment_and_cancel_pending_order`: Ajuste por conteo físico y cancelación de orden pendiente.
12. `test_dashboard_inicio_and_search_query`: Renderizado del Panel de Control (`/inicio`) y filtro inicial `/inventario?q=Bi`.

---

## 5. Solución de Problemas Comunes

* **Puerto ocupado:** Modificar `PORT` en `.env` (ej. `PORT=5050`) y reiniciar.
* **Error de entorno virtual:** Recrear `.venv` e instalar `requirements.txt` localmente.
* **No puedo iniciar sesión tras cambiar `.env`:** Las contraseñas de `.env` se siembran al crear los usuarios por primera vez (`INSERT OR IGNORE`). Si deseas aplicar nuevas contraseñas semilla en una BD existente, ejecuta `src/reset_db.py` (previo respaldo).
