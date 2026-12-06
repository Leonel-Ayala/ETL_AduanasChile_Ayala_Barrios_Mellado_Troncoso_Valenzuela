# Evaluación 3 – INF-522: Solución de Business Intelligence (DAR) en Metabase

**Proyecto:** Plataforma Analítica y BI de Comercio Exterior — Servicio Nacional de Aduanas de Chile  
**Integrantes:** Leonel Ayala, Luis Barrios, Leonardo Mellado, Alan Troncoso, Héctor Valenzuela  
**Consultora:** DataCustoms Analytics SpA  
**Herramienta BI Seleccionada:** **Metabase (Open Source)** conectada en vivo a **PostgreSQL 15 (`aduanas_dw`)**  

---

## 1. Arquitectura de Integración E2 → E3

La solución da continuidad directa al pipeline ETL desarrollado en la Evaluación 2 (Apache Airflow 2.9 + PostgreSQL 15), exponiendo un esquema analítico dedicado (`bi`) sobre el Data Warehouse (`dw`) y el Data Mart (`mart`), consumido en tiempo real por **Metabase** bajo la estructura **DAR (Dashboard, Analysis, Reporting)** y complementado por un **Agente Conversacional BI** en modo solo lectura.

| Servicio | Contenedor | Puerto Host | Rol en la Solución |
| :--- | :--- | :---: | :--- |
| **PostgreSQL 15** | `aduanas-postgres-dw` | `5433` | Data Warehouse (`dw`), Data Mart (`mart`), Vistas DAR (`bi`) y Auditoría (`public.etl_audit`). |
| **Apache Airflow Webserver** | `aduanas-airflow-webserver` | `8080` | Orquestación e interfaz de ejecución de `dag_01`, `dag_02` y `dag_03`. |
| **Apache Airflow Scheduler** | `aduanas-airflow-scheduler` | — | Planificación y ejecución automática de tareas ETL. |
| **Metabase BI** | `aduanas-metabase-bi` | `3000` | Plataforma BI con los 3 niveles navegables **Dashboard, Analysis y Reporting**. |
| **Agente Conversacional BI** *(Opcional)* | `aduanas-bi-agent` | `8501` | Interfaz web de consultas en lenguaje natural sobre PostgreSQL (`bi_reader` solo lectura). |

---

## 2. Seguridad y Gestión sin Secretos

1. **Cero credenciales en el código fuente:** Todas las contraseñas, llaves Fernet y configuraciones residen únicamente en `.env` (ignorado por `.gitignore`). En el repositorio solo existe la plantilla `.env.example`.
2. **Principio de mínimo privilegio (`bi_reader`):** Tanto Metabase como el Agente Conversacional se conectan a PostgreSQL usando el rol dedicado `bi_reader`, restringido exclusivamente a permisos `SELECT` sobre los esquemas `dw`, `mart`, `bi` y la tabla `public.etl_audit`.

---

## 3. Estructura DAR Implementada en Metabase (`http://localhost:3000`)

Al iniciar sesión en Metabase y abrir la colección **`E3 - Aduanas Chile (DAR)`**, encontrarás los tres niveles funcionales conectados entre sí mediante enlaces superiores y *Click Behavior*:

1. **`01. Dashboard Ejecutivo (D) - Aduanas Chile` (`/dashboard/5`)**
   - 6 tarjetas ejecutivas compactas (`$ M`): Exportaciones FOB, Importaciones CIF, Saldo Neto, Tasa de Cobertura, Toneladas Movilizadas y Declaraciones en DW.
   - Semáforo ejecutivo de cumplimiento de los **5 KPIs** con señal visual (`🟢` / `🟡` / `🔴`) y meta/umbral.
   - **Tendencia Mensual 2026 (Exportaciones FOB vs. Importaciones CIF)** y gráficos de los 5 KPIs con inicio de escala en `0`, barras horizontales (`row`) para etiquetas largas y líneas de meta/alerta visibles.
2. **`02. Analysis Exploratorio (A) - Aduanas Chile` (`/dashboard/6`)**
   - **6 Filtros interactivos:** Mes, Aduana, País Socio, Tipo de Flujo, Vía de Transporte y Clasificación de Atípicos (`es_atipico`).
   - Evolución temporal mensual 2026 (Enero–Octubre), segmentación por zona geográfica y origen de aduana (flujos aislados sin doble conteo), densidad exportadora por socio (`943,47 USD/t` China vs `2.108,16 USD/t` EE.UU.), volumen por vía de transporte (`row` ordenado) y auditoría de banderas booleanas.
3. **`03. Reporting y Exportación (R) - Aduanas Chile` (`/dashboard/7`)**
   - **Fichas oficiales de los 5 KPIs** (`bi.v_dar_kpis_fichas`) con objetivo, fórmula SQL, fuente, periodicidad, meta, usuario responsable y decisión que apoya.
   - **Detalle granular de operaciones** (`bi.v_dar_reporting_detalle`) filtrable y descargable directamente en **CSV, Excel (`.xlsx`) y JSON** desde el botón de descarga de Metabase (además de exportación del dashboard a **PDF**).
   - **Bitácora de Auditoría ETL en vivo** (`bi.v_dar_auditoria_etl`) conectada a `public.etl_audit`.

---

## 4. Vistas SQL Creadas (`sql/03_vistas_bi_dar.sql`)

Todas las vistas del esquema `bi` están blindadas con `COALESCE`, `NULLIF` y verificaciones de existencia para devolver **0 filas limpias (sin errores SQL)** cuando el Data Warehouse está vacío antes de iniciar la demostración:

- `bi.v_dar_dashboard_ejecutivo` — Métricas consolidadas nacionales para el nivel Dashboard.
- `bi.v_dar_kpis_fichas` — Metadatos de pauta + valores actuales y estado de cumplimiento de los 5 KPIs.
- `bi.v_dar_kpi01_aduana_resumen` — Balanza comercial acumulada por aduana física y nodo centralizado.
- `bi.v_dar_analysis_operaciones` — Cubo dimensional cruzando Tiempo, Aduana, País, Vía, Flujo y Banderas.
- `bi.v_dar_reporting_detalle` — Respaldo granular auditable a nivel de declaración individual.
- `bi.v_dar_auditoria_etl` — Trazabilidad de corridas `SUCCESS` / `FAILED` desde `public.etl_audit`.

---

## 5. Instrucciones de Reproducción Paso a Paso

### 5.1. Configuración Inicial (Primera vez)
1. Copiar `.env.example` a `.env` y definir las contraseñas y `AIRFLOW_FERNET_KEY`.
2. Levantar toda la plataforma Docker:
   ```bash
   docker compose up -d
   ```
3. Inicializar recursos de Airflow, vistas SQL DAR en PostgreSQL y aprovisionar automáticamente Metabase (desde Python local o directamente dentro de Docker):
   ```bash
   docker exec aduanas-airflow-webserver python /opt/airflow/scripts/init_airflow_resources.py
   docker exec aduanas-airflow-webserver python /opt/airflow/scripts/configurar_pg_bi.py
   docker exec aduanas-airflow-webserver python /opt/airflow/scripts/provisionar_metabase_dar.py
   ```
   *(También puedes ejecutar `python scripts/configurar_pg_bi.py` y `python scripts/provisionar_metabase_dar.py` en tu host local si tienes `psycopg2` y `requests` instalados).*

### 5.2. Protocolo de Demostración Obligatoria en Vivo (Vistas Vacías → Refresco)
Para cumplir con la exigencia de partir con todas las vistas del BI vacías durante la presentación:

1. **Antes de entrar a presentar, vaciar los datos ejecutando:**
   ```bash
   python scripts/preparar_demo_vacia.py
   ```
   *(Esto limpia `raw`, `staging`, `dw.fact_comercio_exterior` y `mart.*` preservando los esquemas y vistas `bi.*`).*
2. **Al iniciar la demo:** Abrir `http://localhost:3000` y mostrar al docente que los 3 niveles DAR están vacíos (*"No results"* sin errores).
3. **Ejecutar el ETL en vivo:** Abrir `http://localhost:8080` y disparar `dag_01_etl_importaciones` y `dag_02_etl_exportaciones` (los cuales encadenan automáticamente a `dag_03_indicadores_mart`).
4. **Refrescar Metabase:** Presionar **Actualizar (↻)** en Metabase para evidenciar cómo los 5 KPIs, filtros y reportes se pueblan en vivo desde PostgreSQL.

---

## 6. Desafío Opcional: Agente Conversacional BI (`http://localhost:8501`)

Ejecutado por el contenedor `aduanas-bi-agent` (`scripts/agente_conversacional_bi.py`):
- **Motor Dual NL-to-SQL:** Utiliza **`gemini-3.5-flash-lite`** (con respaldo **`gemini-3.5-flash`**, reintento automático de autocorrección SQL y normalización de tildes manteniendo `Ñ`) cuando existe `GEMINI_API_KEY` en `.env`, y conmuta automáticamente a un **router local determinista** de 10 intenciones verificables si no hay API Key o conectividad.
- **Memoria Conversacional Acotada (3 turnos):** Recuerda hasta los últimos **3 turnos** de la sesión del usuario para responder preguntas de seguimiento (*"de esos meses, ¿cuál tuvo el mayor superávit?"* → *"en ese mes y en esa aduana, ¿cuáles fueron los 3 principales países?"*), con botón **`Nueva conversación`** e indicador **`Memoria: X/3 turnos`**.
- **Seguridad y Trazabilidad:** Solo permite consultas `SELECT` / `WITH` validadas contra `aduanas_dw` usando el rol de solo lectura `bi_reader` (`readonly=True`, `statement_timeout=5000`, bloqueando consultas sobre credenciales o comandos de escritura).
- **Evidencia Verificable + Exportación:** Muestra simultáneamente la **respuesta calculada sobre datos reales**, la **explicación del origen (vista/tabla y fórmula)**, la **consulta SQL ejecutada**, la **tabla verificable de PostgreSQL** y botón **`Descargar CSV`**.

---

## 7. Documentación de Estudio y Defensa para el Equipo

- **Guía de estudio tarjeta por tarjeta (todos los gráficos, tablas, KPIs y Top 10 preguntas trampa):** [`E3_GUIA_ESTUDIO_COMPLETA_EQUIPO.md`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/E3_GUIA_ESTUDIO_COMPLETA_EQUIPO.md)
- **Manual técnico maestro y del Agente BI:** [`E3_MANUAL_TECNICO_Y_AGENTE.md`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/E3_MANUAL_TECNICO_Y_AGENTE.md)
- **Guion cronológico de defensa (11 láminas · 8–10 min):** [`E3_GUION_DEFENSA_DAR.md`](file:///c:/Users/leone/Desktop/U%202026/Segundo%20Semestre/Gestion%20Informatica%20II/Proyecto_Api_Aduanas/E3_GUION_DEFENSA_DAR.md)
