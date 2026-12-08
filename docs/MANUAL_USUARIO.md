# Manual de Usuario — MundoTex

Guía práctica para operar el sistema de inventario y ventas de la sucursal **Viña del Mar** y los despachos de **Bodega Santiago**.

---

## 1. Perfiles e Inicio de Sesión

Al abrir `http://127.0.0.1:5000` aparecerá la pantalla de inicio de sesión. Existen 3 perfiles (sus contraseñas locales se definen en `.env`):

| Usuario | Perfil | Qué puede hacer |
| :--- | :--- | :--- |
| `vendedor` | **Vendedor Viña** | Ver Inicio e Inventario, registrar y anular ventas, hacer conteo físico, crear/cancelar/recibir órdenes de reposición. |
| `bodega` | **Bodega Santiago** | Ver Inicio e Inventario, revisar productos por reponer y **despachar** órdenes pendientes hacia Viña del Mar. |
| `admin` | **Administrador / Dueño** | Todas las funciones anteriores más creación/edición de productos, configuración de meta diaria y descargas de respaldos (CSV, Excel y `.db`). |

Para cambiar de perfil, haz clic en **Cerrar sesión** en la parte inferior de la barra lateral izquierda.

---

## 2. Inicio (Panel de Control)

Pantalla resumen con métricas en tiempo real:
* **Tarjetas superiores:** Ventas de hoy (con avance respecto a la meta diaria), total de productos en inventario, alertas de reposición activas (≤ 50%) y ventas del mes.
* **Gráficos:** Distribución por categoría (gráfico circular) y evolución de ventas de los últimos 7 días.
* **Accesos rápidos:** Atajos directos según tu perfil.
* **Alertas de reposición:** Tabla con los productos bajo el umbral y botón directo **Reponer**.

---

## 3. Ventas (Módulo de Caja)

Disponible para **Vendedor Viña** y **Administrador / Dueño**:
1. En el menú lateral haz clic en **Ventas**.
2. Busca y selecciona el producto (verás su stock disponible y unidad: `m`, `paq` o `pl`).
3. Ingresa la **cantidad** (para telas en metros permite decimales como `3,5`; para paquetes y planchas solo enteros).
4. Ingresa el **monto total en CLP** (mayor a `$0`) y presiona **Confirmar venta**.

* **Descuento inmediato:** El stock se descuenta al instante. Si el producto cruza el umbral de reposición (50%), aparecerá una **alerta amarilla** visible en la parte superior.
* **Meta diaria:** La barra superior muestra el avance hacia la meta diaria (`$200.000` por defecto).
* **Anular venta:** En el historial del día puedes presionar **Anular** sobre una venta activa; tras confirmar, el stock se devuelve automáticamente al inventario y el total del día se recalcula.

---

## 4. Inventario

Disponible para todos los perfiles (con acciones según rol):
* **Semáforo de estado:**
  * **● OK (Verde):** más del 50% de la capacidad máxima.
  * **▲ Reponer (Amarillo):** entre 21% y 50%.
  * **■ Crítico (Rojo):** 20% o menos (incluye stock 0).
* **Buscador y filtros:** Puedes buscar por nombre (también desde la barra superior) o filtrar por categoría (*Telas*, *Cortinas y Visillos*, *Espumas*).
* **Cobertura estimada:** Muestra cuántos días duraría el stock actual según la demanda mensual de referencia y advierte si es menor al plazo de reposición (10 días).
* **Conteo físico** *(Vendedor y Admin)*: Permite ingresar la cantidad real contada en tienda, muestra la diferencia respecto al sistema y registra un ajuste trazable.
* **Editar / + Nuevo producto / Configuración** *(solo Admin)*: Permite ajustar capacidades máximas, umbrales por producto, demanda referencial, meta diaria y plazo de reposición.

---

## 5. Reposición (Viña del Mar – Bodega Santiago)

1. **Crear solicitud** *(Vendedor o Admin)*: En la sección *Productos por reponer*, selecciona los productos sugeridos, ajusta la cantidad a pedir si es necesario y presiona **Generar Orden de Reposición**. La orden queda en estado **Pendiente** y los productos quedan marcados como *"Reposición en curso"* para evitar pedidos duplicados.
2. **Despachar desde Santiago** *(Bodega Santiago o Admin)*: En la orden `Pendiente`, presiona **Despachar desde Santiago**, confirma o ajusta la fecha estimada de llegada (por defecto `+10 días`) y la orden pasa a **En tránsito**.
3. **Recibir en Viña del Mar** *(Vendedor o Admin)*: Cuando llega el pedido en estado `En tránsito`, revisa o ajusta las cantidades recibidas y presiona **Confirmar recepción y sumar stock**. El sistema suma el stock una sola vez de forma segura.
4. **Cancelar orden** *(Vendedor o Admin)*: Una orden `Pendiente` puede cancelarse con confirmación, liberando los productos de inmediato.

---

## 6. Respaldos y Exportación

Disponible exclusivamente para **Administrador / Dueño**:
* **CSV para Excel en español (Chile):** Descarga de inventario, historial de ventas (con filtro de fechas e incluyendo anuladas), movimientos de stock y órdenes de reposición. Usan codificación UTF-8 con BOM, separador `;` y decimales con coma.
* **Excel (`.xlsx`):** Versión nativa de planilla Excel para los mismos 4 conjuntos de datos.
* **Respaldo SQLite (`.db`):** El botón **Descargar Respaldo SQLite (.db)** genera una copia íntegra en caliente de `data/mundotex.db` con fecha y hora (`mundotex_backup_YYYY-MM-DD_HHMM.db`).
