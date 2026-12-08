# Reglas de Negocio, Permisos y API — MundoTex

## 1. Reglas de Negocio (`src/domain.py`)

### 1.1 Semáforo de Stock (aritmética entera exacta)
Se evalúa sobre `stock_actual_x100` y `capacidad_max_x100`:

| Estado | Etiqueta | Condición exacta |
| :--- | :--- | :--- |
| **Verde** | `OK` | `stock_x100 * 100 > umbral_reposicion_pct * cap_x100` (por defecto `> 50%`) |
| **Amarillo** | `Reponer` | `umbral_critico_pct * cap_x100 < stock_x100 * 100 <= umbral_reposicion_pct * cap_x100` (por defecto `21% – 50%`) |
| **Rojo** | `Crítico` | `stock_x100 * 100 <= umbral_critico_pct * cap_x100` (por defecto `≤ 20%`, incluye `0`) |

### 1.2 Alerta de Reposición y Cobertura
* Al confirmar una venta que hace cruzar el umbral (de `> umbral_reposicion_pct` a `<= umbral_reposicion_pct`), se emite una alerta inmediata con el nuevo stock y porcentaje.
* `días de cobertura = stock_actual / (demanda_mensual / 30)`. Si es menor a `plazo_reposicion_dias` (por defecto `10`), se muestra una advertencia de riesgo de quiebre.

### 1.3 Unidades, Montos y Stock Nunca Negativo
* `m` (metros): hasta 2 decimales (coma o punto en entrada; coma en pantalla/CSV).
* `paq` (paquetes) y `pl` (planchas): solo números enteros (`val_x100 % 100 == 0`).
* Montos en CLP: enteros mayores a `$0` (`monto_clp > 0`).
* Ventas superiores al stock disponible se rechazan (`HTTP 400`); toda variación queda registrada en `movimientos_stock` (`venta`, `anulacion`, `recepcion`, `ajuste`).

---

## 2. Matriz de Control de Acceso (RBAC)

Las rutas sin sesión devuelven `302` hacia `/login` (vistas HTML) o `401` (endpoints `/api/*`). Si el usuario autenticado no tiene el rol requerido, devuelve `403`.

| Funcionalidad / Recurso | `vendedor` | `bodega` | `admin` |
| :--- | :---: | :---: | :---: |
| Panel de Control (`/inicio`) e Inventario (`/inventario`) | Sí | Sí | Sí |
| Registrar y anular ventas (`/vender`, `/api/ventas*`) | Sí | No | Sí |
| Conteo físico (`/api/productos/<id>/ajuste`) | Sí | No | Sí |
| Crear/editar productos y config global (`/api/productos`, `/api/configuracion`) | No | No | Sí |
| Crear, cancelar y recibir órdenes (`/api/ordenes`, `recibir`, `cancelar`) | Sí | No | Sí |
| Despachar órdenes (`/api/ordenes/<id>/despachar`) | No | Sí | Sí |
| Exportar CSV/XLSX y descargar respaldo `.db` (`/respaldo`, `/api/exportar/*`, `/api/respaldo/db`) | No | No | Sí |

---

## 3. Rutas Web (`src/routes/web.py`)

| Método | Ruta | Roles | Descripción |
| :--- | :--- | :--- | :--- |
| `GET` | `/` | Todos | Redirige a `/login` (sin sesión), `/reposicion` (`bodega`) o `/inicio` (`vendedor`/`admin`). |
| `GET/POST` | `/login` | Público | Formulario de inicio de sesión y creación de cookie de sesión. |
| `POST` | `/logout` | Autenticado | Cierra la sesión actual y redirige a `/login`. |
| `GET` | `/inicio` | `vendedor`, `bodega`, `admin` | Panel de Control con KPIs, gráficos SVG y alertas. |
| `GET` | `/inventario` | `vendedor`, `bodega`, `admin` | Listado de inventario; admite filtro inicial `?q=...`. |
| `GET` | `/vender` | `vendedor`, `admin` | Registro rápido de ventas, meta diaria e historial del día. |
| `GET` | `/reposicion` | `vendedor`, `bodega`, `admin` | Sugeridos de reposición y gestión de órdenes Viña–Santiago. |
| `GET` | `/respaldo` | `admin` | Descarga de CSV, `.xlsx` y copia `.db` de SQLite. |
| `GET` | `/salud` | Público | Healthcheck JSON (`{"ok": true, "servicio": "mundotex-prototype"}`). |

---

## 4. Endpoints API (`src/routes/api.py`)

| Método | Endpoint | Roles | Respuestas principales |
| :--- | :--- | :--- | :--- |
| `GET` | `/api/productos?q=&categoria=` | `vendedor`, `bodega`, `admin` | `200` listado enriquecido, resumen semáforo y config. |
| `POST` | `/api/productos` | `admin` | `201` producto creado; `400` validación/nombre duplicado. |
| `POST` | `/api/productos/<id>/ajuste` | `vendedor`, `admin` | `200` ajuste atómico con movimiento `ajuste`. |
| `PUT` | `/api/productos/<id>/config` | `admin` | `200` parámetros del producto actualizados. |
| `PUT` | `/api/configuracion` | `admin` | `200` meta diaria y plazo de reposición actualizados. |
| `GET` | `/api/ventas/hoy` | `vendedor`, `admin` | `200` ventas del día local y progreso de meta. |
| `POST` | `/api/ventas` | `vendedor`, `admin` | `201` venta registrada + posible `alerta_reposicion`; `400` stock insuficiente o monto `<= 0`. |
| `POST` | `/api/ventas/<id>/anular` | `vendedor`, `admin` | `200` venta anulada y stock restaurado. |
| `GET` | `/api/reposicion/sugeridos` | `vendedor`, `bodega`, `admin` | `200` productos bajo umbral sin orden activa + en curso. |
| `GET` | `/api/ordenes?estado=` | `vendedor`, `bodega`, `admin` | `200` listado de órdenes con ítems y días restantes. |
| `POST` | `/api/ordenes` | `vendedor`, `admin` | `201` orden `Pendiente` creada; `409` si algún producto ya tiene orden activa. |
| `POST` | `/api/ordenes/<id>/despachar` | `bodega`, `admin` | `200` pasa `Pendiente` → `En tránsito` (llegada estimada +10 días por defecto). |
| `POST` | `/api/ordenes/<id>/recibir` | `vendedor`, `admin` | `200` pasa `En tránsito` → `Recibido` y suma stock una vez; `409` si ya fue recibida. |
| `POST` | `/api/ordenes/<id>/cancelar` | `vendedor`, `admin` | `200` pasa `Pendiente` → `Cancelada`. |
| `GET` | `/api/exportar/<dataset>?formato=csv\|xlsx&desde=&hasta=` | `admin` | `200` archivo descargable (`inventario`, `ventas`, `movimientos`, `ordenes`). |
| `GET` | `/api/respaldo/db` | `admin` | `200` descarga binaria íntegra de SQLite (`application/x-sqlite3`). |
