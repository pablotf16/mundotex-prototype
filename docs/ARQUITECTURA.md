# Arquitectura del Sistema — MundoTex

## 1. Resumen Ejecutivo

El prototipo **MundoTex** es una aplicación web local (offline) diseñada para la sucursal **Viña del Mar**, cuyo objetivo es reemplazar el registro manual de ventas en cuaderno y las planillas semanales en Excel. Permite:

* Registrar ventas diarias con descuento automático e instantáneo de stock.
* Detectar productos que alcanzan o bajan del **50% de su capacidad máxima** y emitir alertas inmediatas.
* Gestionar órdenes de reposición hacia la **Bodega Central en Santiago** (plazo referencial de 10 días).
* Controlar el acceso mediante 3 perfiles (**Vendedor Viña**, **Bodega Santiago**, **Administrador / Dueño**).
* Exportar inventarios, ventas, movimientos y respaldos íntegros `.db` sin depender de internet.

---

## 2. Stack Tecnológico y Dependencias

Todas las dependencias están fijadas en `requirements.txt` y aisladas en el entorno virtual local `.venv/`:

| Componente | Tecnología / Versión | Propósito |
| :--- | :--- | :--- |
| Lenguaje | Python `3.11+` (probado en `3.14.10`) | Backend, lógica de dominio, exportación CSV y backup SQLite. |
| Framework Web | `Flask==3.1.0` | Servidor HTTP local (`127.0.0.1`), rutas HTML (Jinja2), sesiones y API JSON. |
| Variables de entorno | `python-dotenv==1.1.0` | Carga configuración y credenciales demo desde `.env`. |
| Zona horaria | `tzdata==2025.2` | Soporte portable de `America/Santiago` en Windows, macOS y Linux. |
| Exportación Excel | `openpyxl==3.1.5` | Generación opcional de planillas `.xlsx`. |
| Pruebas | `pytest==8.3.5` | Batería de pruebas automatizadas sobre base de datos temporal aislada. |
| Base de datos | SQLite (`sqlite3` stdlib) | Persistencia local en `data/mundotex.db` con transacciones `BEGIN IMMEDIATE`. |
| Interfaz | HTML5 + CSS3 + JS vanilla + SVG | Diseño responsivo (desde `375 px`) sin CDNs ni frameworks externos. |

---

## 3. Estructura de Carpetas

```text
mundotex-prototype/
├── .env.example                 # Plantilla de configuración sin secretos
├── .gitignore                   # Excluye .venv/, .env, data/*.db, __pycache__/
├── README.md                    # Guía rápida e índice de documentación
├── app.py                       # Fábrica de aplicación Flask y escucha en 127.0.0.1
├── requirements.txt             # Dependencias directas fijadas
├── requirements.lock            # Versiones exactas congeladas
├── iniciar.sh / detener.sh      # Arranque y detención en 1 comando (Linux/macOS)
├── iniciar.bat / detener.bat    # Arranque y detención en 1 comando (Windows)
├── docs/                        # Documentación técnica y de usuario
├── data/                        # Base de datos local mundotex.db (en .gitignore)
├── src/
│   ├── auth.py                  # Autenticación, sesiones y decoradores RBAC
│   ├── config.py                # Lectura de .env (host, puerto, BD, TZ, claves)
│   ├── db.py                    # Esquema SQLite y transacciones atómicas
│   ├── domain.py                # Reglas puras, centésimas (*_x100) y formato chileno
│   ├── seed.py                  # Carga idempotente de productos, config y usuarios
│   ├── reset_db.py              # Reinicio total interactivo (requiere confirmar)
│   ├── routes/
│   │   ├── web.py               # Vistas HTML (/login, /inicio, /vender, /inventario, /reposicion, /respaldo)
│   │   └── api.py               # Endpoints JSON y descargas CSV/XLSX/.db
│   ├── services/
│   │   ├── dashboard.py         # KPIs, gráficos SVG y alertas para /inicio
│   │   ├── inventario.py        # Listado, semáforo, conteo físico, config y alta
│   │   ├── ventas.py            # Registro atómico, alerta 50%, anulación y meta diaria
│   │   ├── reposicion.py        # Sugeridos y ciclo Pendiente -> En tránsito -> Recibido
│   │   └── exportacion.py       # Exportación CSV (UTF-8 BOM), XLSX y backup .db
│   ├── templates/               # Plantillas Jinja2 (base, login, inicio, etc.)
│   └── static/                  # CSS y JS locales sin dependencias externas
└── tests/
    ├── conftest.py              # Fixtures con BD temporal aislada
    └── test_mvp.py              # 12 pruebas automatizadas de extremo a extremo
```

---

## 4. Flujo de Arquitectura

```mermaid
flowchart LR
    U["Navegador Local (127.0.0.1)"] --> W["Rutas Web (web.py) + API (api.py)"]
    W --> A["Auth & RBAC (auth.py)"]
    A --> S["Servicios (dashboard, inventario, ventas, reposicion, exportacion)"]
    S --> D["Dominio (domain.py): centésimas *_x100 y semáforo"]
    S --> DB["SQLite (db.py): BEGIN IMMEDIATE + PRAGMA foreign_keys"]
    DB --> F[("data/mundotex.db")]
```

---

## 5. Modelo de Datos SQLite

Para evitar errores de redondeo en punto flotante (por ejemplo al sumar o restar `0,1 m`), **todas las cantidades** se almacenan como enteros en centésimas (`*_x100`):
* `1 m` = `100`, `3,5 m` = `350`, `0,1 m` = `10`.
* Para paquetes (`paq`) y planchas (`pl`), se exige que `cantidad_x100 % 100 == 0` (solo enteros).
* Los montos en pesos chilenos (`monto_clp`, `meta_diaria_clp`) se almacenan como `INTEGER` (sin decimales).
* Las fechas y horas se registran en zona `America/Santiago` (ISO-8601) junto con `fecha_local` (`YYYY-MM-DD`) en ventas.

```mermaid
erDiagram
    productos ||--o{ ventas : "registra"
    productos ||--o{ movimientos_stock : "traza"
    productos ||--o{ ordenes_reposicion_items : "solicita"
    ordenes_reposicion ||--|{ ordenes_reposicion_items : "contiene"

    productos {
        int id PK
        text nombre UK
        text categoria
        text unidad
        int stock_actual_x100
        int capacidad_max_x100
        int demanda_mensual_x100
        int umbral_reposicion_pct
        int umbral_critico_pct
        int precio_referencial_clp
    }
    ventas {
        int id PK
        int producto_id FK
        int cantidad_x100
        int monto_clp
        text estado
        text fecha_local
        text creado_en
    }
    movimientos_stock {
        int id PK
        int producto_id FK
        text tipo
        int cantidad_delta_x100
        int stock_antes_x100
        int stock_despues_x100
        text referencia_tipo
        int referencia_id
    }
    ordenes_reposicion {
        int id PK
        text estado
        text creado_en
        text despachado_en
        text fecha_estimada_llegada
        text recibido_en
    }
    ordenes_reposicion_items {
        int id PK
        int orden_id FK
        int producto_id FK
        int cantidad_pedida_x100
        int cantidad_recibida_x100
    }
    usuarios {
        int id PK
        text username UK
        text nombre
        text rol
        text password_hash
        int activo
    }
    configuracion {
        text clave PK
        text valor
    }
```

---

## 6. Seguridad y Aislamiento Local

* **Escucha restringida:** El servidor Flask escucha exclusivamente en `127.0.0.1` (puerto `5000` por defecto).
* **Sin secretos en el código:** `SECRET_KEY` y las contraseñas iniciales se leen desde `.env` (ignorado por Git). Las contraseñas se almacenan como hash seguro mediante `werkzeug.security.generate_password_hash`.
* **Cookies de sesión:** Configuradas con `SESSION_COOKIE_HTTPONLY = True` y `SESSION_COOKIE_SAMESITE = "Lax"`.
* **Operación 100% offline:** Sin CDNs, fuentes remotas, analítica ni integraciones externas.
