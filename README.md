# Prototipo de Gestión de Inventario — MundoTex

Aplicación web local (offline) para la sucursal **Viña del Mar** de MundoTex, con **Panel de Control (`/inicio`)**, registro de ventas diarias, descuento automático de stock, alertas al llegar al 50% de capacidad, gestión de pedidos a la **Bodega Central en Santiago** y respaldos en CSV, Excel y SQLite.

> **Nota:** Esta versión corre en **un solo equipo** (localhost `127.0.0.1`) e incluye autenticación por sesión con 3 perfiles diferenciados. Los stocks iniciales son valores de demostración y deben reemplazarse mediante **Conteo físico** antes de operar con inventario real.

---

## Documentación del Proyecto

* [Arquitectura y Modelo de Datos](docs/ARQUITECTURA.md) — Stack, estructura de carpetas, diagrama de arquitectura, esquema SQLite y seguridad local.
* [Manual de Usuario](docs/MANUAL_USUARIO.md) — Guía paso a paso para Vendedor Viña, Bodega Santiago y Administrador / Dueño.
* [Reglas de Negocio, Permisos y API](docs/API_Y_REGLAS.md) — Semáforo, cobertura, matriz RBAC, rutas HTML y endpoints JSON.
* [Pruebas y Operación](docs/PRUEBAS_Y_OPERACION.md) — Instalación, arranque/detención, respaldos, reinicio seguro y batería `pytest`.

---

## Perfiles de Usuario y Permisos

Al iniciar el sistema se crean 3 usuarios locales cuyas contraseñas se configuran en el archivo `.env` (`DEMO_PASS_VENDEDOR`, `DEMO_PASS_BODEGA`, `DEMO_PASS_ADMIN`):

| Usuario | Rol | Permisos principales |
| :--- | :--- | :--- |
| `vendedor` | **Vendedor Viña** | Ver inventario, registrar/anular ventas, realizar conteo físico, crear/cancelar/recibir órdenes de reposición. |
| `bodega` | **Bodega Santiago** | Ver inventario y sugeridos, ver órdenes y **despachar** órdenes pendientes hacia Viña del Mar. |
| `admin` | **Administrador / Dueño** | Acceso completo: configuración global y de productos, creación de productos, exportaciones CSV/Excel y descarga de respaldo `.db`. |

---

## Unidades de Medida

* **Telas:** metros (`m`), con hasta 2 decimales (ej. `3,5 m`).
* **Cortinas y Visillos:** paquetes (`paq`), solo números enteros.
* **Espumas:** planchas (`pl`), solo números enteros.

---

## Requisitos previos

* **Python 3.11 o superior** (con `venv` y `pip` incluidos).
* No requiere conexión a internet para operar ni servicios externos.

Si aún no se ha creado el entorno virtual local:

```bash
# Linux / macOS
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
```

```bat
:: Windows
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
```

---

## Cómo iniciar y detener la aplicación

La aplicación escucha **únicamente en `127.0.0.1`** (por defecto en el puerto `5000`, configurable en `.env`).

### Linux y macOS
* **Iniciar:**
  ```bash
  ./iniciar.sh
  ```
  Luego abre en tu navegador: `http://127.0.0.1:5000`
* **Detener:**
  ```bash
  ./detener.sh
  ```

### Windows
* **Iniciar:** Haz doble clic en `iniciar.bat` (o ejecútalo desde CMD) y abre `http://127.0.0.1:5000`.
* **Detener:** Ejecuta `detener.bat`.

---

## Ubicación de la base de datos y respaldos

* **Archivo de base de datos:** `data/mundotex.db` (SQLite local, ignorado por Git).
* **Respaldo directo desde la aplicación (Administrador/Dueño):** En la pestaña **Respaldo**, usa el botón **Descargar Respaldo SQLite (.db)** (`/api/respaldo/db`) para obtener una copia íntegra y consistente (`mundotex_backup_YYYY-MM-DD_HHMM.db`), o exporta inventarios, ventas, movimientos y órdenes en **CSV** (UTF-8 BOM, `;`) y **.xlsx**.
* **Respaldo manual en disco:** Detén la aplicación (`./detener.sh` o `detener.bat`) y copia `data/mundotex.db` a una carpeta segura.

---

## Cómo reiniciar los datos de demostración

> **ADVERTENCIA:** Este procedimiento **borra permanentemente** todas las ventas, movimientos de stock, órdenes de reposición, usuarios y ajustes realizados, dejando únicamente los 9 productos semilla y los 3 usuarios iniciales.

```bash
# Linux / macOS
.venv/bin/python -m src.reset_db
```

```bat
:: Windows
.venv\Scripts\python.exe -m src.reset_db
```

El script pedirá escribir exactamente `REINICIAR` para confirmar antes de borrar la base de datos.

---

## Solución de problemas comunes

* **El puerto 5000 ya está en uso:** Cambia `PORT=5000` por otro puerto libre (ej. `PORT=5050`) en el archivo `.env` y vuelve a iniciar.
* **Error de entorno virtual al ejecutar `iniciar.sh`:** Verifica que exista la carpeta `.venv/` en la raíz del proyecto.
* **Las pruebas automatizadas:** Se ejecutan sobre una base de datos temporal aislada sin modificar `data/mundotex.db`:
  ```bash
  .venv/bin/pytest -v
  ```
