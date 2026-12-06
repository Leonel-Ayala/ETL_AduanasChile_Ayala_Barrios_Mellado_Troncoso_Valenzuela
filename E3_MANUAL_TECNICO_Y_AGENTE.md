# MANUAL TÉCNICO MAESTRO – EVALUACIÓN 3 (BI DAR + AGENTE CONVERSACIONAL)
**Proyecto:** Inteligencia de Negocios sobre Comercio Exterior – Aduanas de Chile  
**Asignatura:** INF-522 Gestión Informática II | Universidad Católica del Maule  
**Herramienta BI:** Metabase Open Source `v0.65.8.2` + PostgreSQL `15` + Apache Airflow `2.9.1`

---

## 1. Buenas Prácticas de Visualización Aplicadas en Metabase

Para cumplir con las exigencias de visualización del docente (escalas honestas, tipos de gráfico adecuados, etiquetas y metas visibles), se auditaron y ajustaron las 21 tarjetas en [`scripts/provisionar_metabase_dar.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/provisionar_metabase_dar.py):

1. **Escalas con inicio estricto en cero (`0`) y ejes correctos en gráficos horizontales (`row`):**
   - En Metabase `v0.65`, en gráficos de barras verticales (`bar`) y horizontales (`row`), `graph.x_axis` controla las categorías y `graph.y_axis` controla la escala numérica, iniciando siempre en `0` con `auto_range = True` para adaptarse a filtros y montos altos (`$311M`, `3.071 USD/t`, `703k ton`) sin recortarse.
   - Cuando se fija un techo explícito (`auto_range = False`), se declara siempre tanto `min = 0` como `max` (**KPI 02**: `[0, 12]`, **KPI 05**: `[0, 40]`, **Tendencia Mensual 2026 Nivel D**: `[0, 160]`), evitando el recorte por defecto en `100` de Metabase.
   - En **Analysis (`A3`)**, se limitó el ranking a los **Top 10** socios exportadores por monto FOB (ordenados por `USD/Ton` de mayor a menor: **Japón `3.071 USD/t`** arriba hasta **China `943 USD/t`** abajo) para evitar que Metabase colapse los puestos 11–12 en un bloque `Other (2)`.
   - **Tendencia y señales en Nivel D:** Se incorporó el gráfico **`Tendencia Mensual 2026: Exportaciones FOB vs Importaciones CIF (M USD)`** y la columna **`Señal / Estado` (`🟢` / `🟡` / `🔴`)** en el Semáforo Ejecutivo, habilitando *Click Behavior* hacia Analysis en los 6 gráficos.
2. **Eliminación de gráficos circulares (`pie`) en magnitudes comparativas:**
   - En **Analysis (`A5`)**, la comparativa por Vía de Transporte (`MARITIMA` 703k ton, `TERRESTRE` 440k ton, `AEREA` 40k ton) se implementó como **gráfico de barras horizontales (`row`)** ordenado de mayor a menor con etiquetas de valor visibles (`show_values = True`), mucho más preciso que un gráfico de torta para comparar áreas pequeñas como la vía aérea (3,4%).
3. **Barras horizontales (`row`) para nombres largos de puertos y países:**
   - En **KPI 01**, **KPI 03** y **KPI 05**, usar barras horizontales evita que los nombres (`TALCAHUANO`, `ESTADOS UNIDOS`, `PUERTO MONTT`) queden inclinados o cortados.
4. **Ordenamiento lógico y lectura de metas:**
   - En **KPI 04**, los Top 10 socios exportadores se ordenan de mayor a menor densidad (`USD/Ton`), formando una escalera clara frente a la línea de meta (**1.200 USD/Ton**), donde **China (943,47)** y **Japón** destacan visualmente por debajo del umbral.
5. **Sin leyendas fantasmas en KPI 01:**
   - Como las importaciones DIN vienen sin puerto en la API pública (Nodo 0), el gráfico de **KPI 01** muestra únicamente `Exportaciones FOB por Aduana Física (M USD)` para las aduanas reales (`codigo_aduana > 0`), aclarando en el subtítulo que las importaciones ($752.28M CIF) están centralizadas en el Nodo 0 (visibles en las tarjetas D2 y en la tabla detallada).
6. **Formato compacto en tarjetas ejecutivas (`D1`–`D3`):**
   - Las tarjetas de FOB, CIF y Saldo usan formato abreviado (`$688.25M`, `$752.28M`, `-$64.03M`) para no truncarse en pantallas de laboratorio, mientras el detalle exacto con centavos vive en **Reporting (`R`)**.

---

## 2. Qué se hizo exactamente, Cómo se conectó y Dónde está cada archivo

```mermaid
flowchart TD
    ENV[".env (Solo local)<br/>.env.example (Plantilla sin secretos)"] --> DC["docker-compose.yml<br/>Levanta 5 contenedores en red interna"]
    DC --> PG["aduanas-postgres-dw<br/>PostgreSQL 15 (:5432 interno / :5433 host)"]
    DC --> AF["Airflow Webserver (:8080) & Scheduler<br/>dags/dag_01, dag_02, dag_03"]
    DC --> MB["aduanas-metabase-bi (:3000)<br/>Volumen metabase_data"]
    DC --> AG["aduanas-bi-agent (:8501)<br/>scripts/agente_conversacional_bi.py"]

    SQL3["sql/03_vistas_bi_dar.sql<br/>Esquema bi + 6 vistas DAR"] -->|"Aplicado por configurar_pg_bi.py"| PG
    PG -->|"Rol bi_reader (Solo SELECT)"| MB
    PG -->|"Rol bi_reader (readonly=True)"| AG
    PROV["scripts/provisionar_metabase_dar.py"] -->|"API REST /api/card, /api/dashboard"| MB
```

| Archivo | Qué hace y qué se construyó ahí | Cómo se conecta al resto del sistema |
| :--- | :--- | :--- |
| [`docker-compose.yml`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/docker-compose.yml) | Agrega los servicios `metabase` (`metabase/metabase:latest`, puerto `3000`, volumen `metabase_data`) y `bi-agent` (`custom-airflow-aduanas:2.9.1`, puerto `8501`), inyectando variables `BI_READER_*` y `METABASE_*` desde `.env` para reproducción portátil en Docker. | Ambos comparten la red Docker por defecto con `postgres` (`postgres:5432`) y esperan a `postgres: service_healthy`. |
| [`dags/dag_03_indicadores_mart.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/dags/dag_03_indicadores_mart.py) | Ejecuta `02_indicadores_mart.sql` con `max_active_runs=1` para serializar recalculos si `dag_01` y `dag_02` terminan simultáneamente. | Disparado vía `TriggerDagRunOperator` al completar importaciones o exportaciones. |
| [`.env.example`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/.env.example) | Documenta las nuevas variables (`METABASE_PORT`, `METABASE_ADMIN_*`, `BI_READER_USER`, `BI_READER_PASSWORD`, `BI_AGENT_PORT`, `GEMINI_API_KEY`) sin valores reales. | Los scripts y contenedores leen los valores reales desde `.env` (ignorado por Git). |
| [`sql/03_vistas_bi_dar.sql`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/sql/03_vistas_bi_dar.sql) | Crea el esquema `bi` y 6 vistas (`v_dar_dashboard_ejecutivo`, `v_dar_kpis_fichas`, `v_dar_kpi01_aduana_resumen`, `v_dar_analysis_operaciones` con flujos aislados `exportaciones_fob_usd`/`importaciones_cif_usd`/`intercambio_comercial_usd` sin doble conteo, `v_dar_reporting_detalle`, `v_dar_auditoria_etl`). Blindadas para devolver 0 filas sin errores cuando el DW está vacío. | Se alimentan dinámicamente de `dw.fact_comercio_exterior`, `dw.dim_*`, `mart.kpi_01..05` y `public.etl_audit`. |
| [`scripts/configurar_pg_bi.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/configurar_pg_bi.py) | Aplica `01_ddl_esquemas.sql` y `03_vistas_bi_dar.sql` en PostgreSQL y crea el rol **`bi_reader`** con permisos exclusivos de `SELECT` sobre `dw`, `mart`, `bi` y `public.etl_audit`. | Conecta a PostgreSQL (`localhost:5433` desde host o `postgres:5432` en Docker) usando credenciales de `.env`. |
| [`scripts/provisionar_metabase_dar.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/provisionar_metabase_dar.py) | Automatiza por API REST de Metabase: setup inicial, registro de `Aduanas Chile DW (PostgreSQL)` con `bi_reader`, creación de 21 tarjetas SQL reutilizando los dashboards DAR `/dashboard/5`, `/dashboard/6` y `/dashboard/7`, ejes `y_axis.min=0`, Tendencia 2026, `A3` solo exportación, 6 *Field Filters* en Analysis, 3 en Reporting y *Click Behavior* D → A. | Habla con Metabase en `http://localhost:3000/api/*` (o `http://metabase:3000`) apuntando a `postgres:5432`. |
| [`scripts/preparar_demo_vacia.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/preparar_demo_vacia.py) | Ejecuta `TRUNCATE ... RESTART IDENTITY CASCADE` en `raw.*`, `staging.*`, `dw.fact_comercio_exterior`, `mart.*` (y `public.etl_audit` con `--incluir-auditoria`) manteniendo intactas las vistas `bi.*`. | Prepara el estado "todas las vistas del BI vacías" antes de presentar. |
| [`scripts/verificar_sistema_e3.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/verificar_sistema_e3.py) | Audita coordenadas y escalas (`y_axis.auto_range=False` y `min=0`) de los 3 dashboards, ejecuta las 21 tarjetas en Metabase y prueba el Agente BI (salud, 3 KPIs, memoria multi-turno, consulta 0-alertas y bloqueo de credenciales). | Valida desde host o desde Docker (`localhost` / `metabase:3000` y `bi-agent:8501`). |
| [`scripts/agente_conversacional_bi.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/agente_conversacional_bi.py) | Servidor web Python (`ThreadingHTTPServer` en puerto `8501`) con interfaz conversacional, validador SQL, guardrail de seguridad y motor dual (Gemini opcional + router NL-to-SQL determinista local). | Consulta en vivo a `postgres:5432` usando `bi_reader` en sesión `readonly=True`. |
| [`scripts/generar_entregables_e3.py`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/scripts/generar_entregables_e3.py) | Consulta PostgreSQL en tiempo real y genera el informe [`E3_Informe_BI_DAR_AduanasChile.pdf`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/E3_Informe_BI_DAR_AduanasChile.pdf) y la presentación [`E3_Presentacion_Defensa_DAR.pptx`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/E3_Presentacion_Defensa_DAR.pptx). | Garantiza coherencia numérica exacta entre BD, Metabase y PDF/PPTX. |

---

## 3. Guía Detallada del Agente Conversacional BI (`scripts/agente_conversacional_bi.py`)

### 3.1. Cómo funciona internamente
El agente recibe una petición `POST /api/ask` con texto en lenguaje natural (y opcionalmente un `session_id`) y sigue una cadena estricta de 5 pasos:
1. **Guardrail Anti-Secretos (`SENSITIVE_PROMPT_PATTERN`):** Bloquea inmediatamente preguntas que mencionen `password`, `contraseña`, `clave`, `secret`, `fernet`, `token`, `api_key`, `.env`, `credenciales` o `pg_shadow`.
2. **Memoria Conversacional Acotada (`3` turnos):** Recupera en servidor (por `session_id`, máx. 3 turnos previos) la pregunta anterior, una vista compacta del SQL previo y el resumen de respuesta (`construir_contexto_memoria`), permitiendo resolver seguimientos (*"de esos..."*, *"¿por qué solo esos meses?"*) sin inflar el consumo de tokens. El botón **`Nueva conversación`** limpia la memoria y el badge **`Memoria: X/3 turnos`** muestra el estado actual.
3. **Selector de Motor (Modo Dual):**
   - **Modo Gemini Activo (`gemini-3.5-flash-lite` con respaldo `gemini-3.5-flash` usando `GEMINI_API_KEY` en `.env`):** Llama a `consultar_gemini_sql()` entregándole `SCHEMA_CONTEXT` (las 10 tablas/vistas de `mart` y `bi` + el contexto de memoria si existe) para traducir **cualquier pregunta ad-hoc** a un JSON `{"sql": "...", "origin": "..."}`. Incluye **autocorrección SQL automática** (si PostgreSQL retorna error de sintaxis/columna, reenvía el error a Gemini para corregirlo) y **normalización automática de tildes agudas en literales SQL** manteniendo `Ñ` (para coincidir con `VALPARAISO`, `MEXICO`, `PERU`, `ESPAÑA` en DW). Luego `redactar_con_gemini()` redacta la explicación exclusivamente con las filas reales devueltas por PostgreSQL.
   - **Respaldo Local Verificable (si no hay internet, sin API Key o si la cuota Gemini falla):** Cae automáticamente a `router_nl_to_sql_local()`, que normaliza tildes/mayúsculas (`normalizar_texto`) y clasifica la pregunta en **10 consultas SQL verificables** (KPI 1–5, Banderas, Auditoría, Mensual, Fichas y Resumen), formateando la respuesta con las cifras reales de PostgreSQL.
4. **Validación de Seguridad SQL (`validar_sql_seguro`):** Rechaza múltiples sentencias (`;`), exige que comience en `SELECT` o `WITH` y bloquea por expresión regular `INSERT`, `UPDATE`, `DELETE`, `DROP`, `ALTER`, `TRUNCATE`, `CREATE`, `GRANT`, `PG_SLEEP`, `PG_SHADOW`, `CURRENT_SETTING`, etc.
5. **Ejecución en PostgreSQL (`ejecutar_consulta_segura`):** Se conecta con `bi_reader`, fija `conn.set_session(readonly=True, autocommit=True)` y `SET LOCAL statement_timeout = 5000;` (máximo 5 segundos y máximo 50 filas con `fetchmany(50)`).

### 3.2. Cómo usarlo en la presentación
1. Abre **`http://localhost:8501`** en el navegador (también hay un enlace directo desde la barra superior de Metabase).
2. Verifica arriba a la derecha la insignia verde: **`PostgreSQL en vivo · 5000 hechos cargados`** (o `0 hechos cargados` si la BD está vacía) junto al indicador **`Memoria: X/3 turnos`**.
3. Haz clic en cualquiera de los 6 botones rápidos o escribe una pregunta libre (y hasta 2 preguntas de seguimiento aprovechando la memoria de 3 turnos) y presiona **Consultar DW**. Usa **Nueva conversación** para reiniciar el hilo cuando cambies de tema.
4. En pantalla aparecerán **4 paneles verificables** más exportación directa:
   - **Respuesta Verificable** (calculada sobre datos reales, formateada en `es-CL`).
   - **Origen y Trazabilidad de los Datos** (vista/tabla, fórmula KPI y tipo de conexión `bi_reader`).
   - **Consulta SQL Ejecutada** (código exacto `SELECT`).
   - **Evidencia Tabular Directa desde PostgreSQL** (tabla real resultante + botón **`Descargar CSV`**).

### 3.3. Capacidades
- **Memoria conversacional de 3 turnos** con contexto compacto (pregunta previa, resumen de SQL y respuesta) y reinicio con **`Nueva conversación`**.
- **Autocorrección SQL en vivo y normalización de literales sin tildes** (`VALPARAISO` aunque el usuario escriba `Valparaíso`, conservando `Ñ` en `ESPAÑA`).
- Funciona **100% operativo con o sin internet/API Key externa** (resiliencia garantizada en laboratorio universitario).
- Nunca alucina cifras: **si la BD está vacía (`0` hechos) responde deterministamente sin llamar a Gemini**; si la BD tiene datos pero un filtro arroja `0` coincidencias (ej. `0` alertas >40%), informa con precisión `0` registros verificados sin inventar datos. Permite exportar cualquier tabla resultante en **CSV**.
- Expone siempre el **origen técnico** (cumple requisito explícito de la pauta: *"explicar el origen de las respuestas"*).
- Aplica defensa en profundidad contra SQL Injection y exposición de credenciales (rol `bi_reader`, sesión `readonly=True`, regex de palabras prohibidas, guardrail de prompts).

### 3.4. Limitaciones Actuales
1. **Ventana de memoria acotada a 3 turnos en RAM del contenedor:** Se diseñó intencionalmente en 3 turnos (en memoria volátil de proceso) para controlar el consumo de tokens de la API gratuita de Gemini; si se supera el tercer turno se descarta el más antiguo, y al reiniciar el contenedor se limpia el historial.
2. **Sin `GEMINI_API_KEY` (modo solo offline), el router local usa 10 plantillas predefinidas:** Si se cae la API externa y alguien pide un cruce arbitrario no contemplado (por ejemplo, *"¿Cuánto exportó Punta Arenas solo a Perú en abril?"*), el respaldo local responderá con el resumen del KPI correspondiente (`kpi01` o `resumen`).
3. **Ventana acotada a 50 filas y 5 segundos:** Por seguridad y velocidad web, trunca salidas tabulares en pantalla a un máximo de 50 filas (para descargas masivas completas se utiliza el nivel Reporting de Metabase).
4. **Solo texto, SQL y tabla CSV:** No renderiza gráficos propios (para exploración visual remite al enlace de Metabase).

### 3.5. Puntos de Mejora (Para responder en defensa ante el docente)
1. **Extractor local de entidades (NLP offline con diccionarios):** Detectar automáticamente nombres de países (`CHINA`, `BRASIL`), aduanas (`TALCAHUANO`) y meses (`marzo` -> `mes = 3`) dentro de `router_nl_to_sql_local` para construir cláusulas `WHERE` dinámicas incluso si no existe conectividad hacia Gemini.
2. **LLM Local On-Premise (ej. Ollama con Llama/Qwen):** Sustituir la llamada externa opcional a Gemini por inferencia 100% local cuando el laboratorio institucional disponga de GPU dedicada, manteniendo privacidad total sin salir de la red de Aduanas.
3. **Bitácora persistente de auditoría conversacional (`bi.agent_query_log`):** Registrar en base de datos cada pregunta, SQL generado, latencia y usuario para trazabilidad histórica y análisis de preguntas frecuentes.

---

## 4. Los 3 Roles de Usuario, Qué Significan y Cómo Quiere el Profesor que Presenten

La pauta exige identificar **al menos 3 perfiles diferenciados** y demostrar la estructura **DAR (Dashboard, Analysis, Reporting)** conectada a ellos. No basta con nombrar cargos: debes explicar **cómo consume cada uno la plataforma y qué decisión concreta toma**.

### 4.1. Mapa de Roles vs. Niveles DAR

| Perfil (Categoría de Pauta) | Cargo Real en el Caso | Qué Nivel DAR usa y por qué | Frecuencia y Pregunta Típica | Decisión Concreta que Toma |
| :--- | :--- | :--- | :--- | :--- |
| **1. Ejecutivo** | **Director Nacional de Aduanas / Subsecretario de Hacienda** | **Nivel D (Dashboard Ejecutivo):** Necesita visión macro en 10 segundos con tarjetas y semáforos de meta, sin filtros técnicos complejos. | **Mensual** (tras cierre). *¿Hay superávit o déficit? ¿Qué aduanas cumplen la meta de cobertura (KPI 01)?* | Asignar presupuestos de inversión portuaria y proyectar recaudación tributaria/arancelaria. |
| **2. Power User** | **Analista Senior de Inteligencia Comercial (ProChile / SUBREI)** | **Nivel A (Analysis Exploratorio) + Agente BI:** Necesita cruzar filtros, series temporales y banderas booleanas (`es_atipico`, `montos_estimados`) para investigar *causas*. | **Semanal / Mensual.** *¿Por qué China rinde 943 USD/t vs EE.UU. 2.108 USD/t (KPI 04)? ¿Hay sobreexposición >35% (KPI 05)?* | Focalizar misiones comerciales, ferias internacionales y tratados hacia productos con valor agregado. |
| **3. Usuario Operativo / Visualizador** | **Jefe de Terminal Portuario / CAMPORT (Cámara Marítima)** | **Nivel R (Reporting y Descarga):** Necesita tablas detalladas respaldadas, bitácora ETL y descarga en **CSV/Excel** para auditar operaciones específicas. | **Semanal / Operativa.** *¿Qué puerto se acerca al 40% de congestión (KPI 03)? ¿Cuál es el costo logístico por vía (KPI 02)?* | Redistribuir fiscalizadores, turnos de grúas y negociar eficiencias logísticas en terminales. |

### 4.2. Cómo quiere el profesor que presenten (Evaluación en Vivo = 60% de la nota)

En los **8–10 minutos** de exposición (25% grupal) + **preguntas individuales** (35% individual), los docentes evalúan dos demostraciones obligatorias:

1. **Demostración 1 — Estabilidad desde Vistas Vacías hasta Datos Vivos:**
   - Al pararse a presentar, ejecuten antes `python scripts/preparar_demo_vacia.py --incluir-auditoria` y muestren **Metabase completamente vacío** (sin errores rojos).
   - Luego abran **Airflow (`localhost:8080`)**, ejecuten **`dag_01`** y **`dag_02`** (que gatillan **`dag_03`**), y al volver a **Metabase** presionen **Actualizar (↻)** para demostrar que los datos y los 5 KPIs cobran vida automáticamente desde PostgreSQL.
2. **Demostración 2 — Recorrido Completo de un KPI al Azar (`D → A → R`):**
   - El profesor elegirá un KPI cualquiera (por ejemplo, KPI 04) y les pedirá hacer este recorrido en vivo:
     1. **Mostrarlo en Dashboard (D):** Señalar el valor, la línea de meta y el estado de cumplimiento.
     2. **Navegar a Analysis (A):** Filtrar por país/mes/flujo/atípicos para explicar *por qué* se produce ese resultado (causa de desviación).
     3. **Navegar a Reporting (R):** Mostrar en **`R1 · Fichas Oficiales`** la **fórmula, fuente, usuario responsable y decisión**, y mostrar el botón de descarga **CSV/XLSX** en **`R2`**.
     4. **Concluir:** Interpretar el hallazgo real y proponer la acción concreta para ese usuario.
   - *(Extra +1 pt)*: Cerrar abriendo `http://localhost:8501` y demostrando **3 preguntas verificables** al Agente Conversacional mostrando su SQL y tabla real.
