"""
Script idempotente de aprovisionamiento automático en Metabase (Evaluación 3 - DAR).
Configura vía API REST:
1. Inicialización / autenticación en Metabase (usando variables de .env, sin secretos en código).
2. Conexión directa en vivo a PostgreSQL (aduanas_dw) con rol de solo lectura `bi_reader`.
3. Colección dedicada "E3 - Aduanas Chile (DAR)".
4. Tarjetas SQL (Questions) para los 5 KPIs y los 3 niveles DAR.
5. Tres Dashboards navegables:
   - 01. Dashboard Ejecutivo (D)
   - 02. Analysis Exploratorio (A) con filtros interactivos
   - 03. Reporting y Exportación (R) con fichas KPI y respaldo descargable CSV/XLSX
"""

import logging
import os
import sys
import time
from pathlib import Path
import requests

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aduanas.metabase_setup")


def cargar_env():
    env_path = Path(__file__).resolve().parent.parent / ".env"
    if not env_path.exists():
        return
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            k, v = line.split("=", 1)
            os.environ.setdefault(k.strip(), v.strip())


class MetabaseClient:
    def __init__(self, base_url: str):
        self.base_url = base_url.rstrip("/")
        self.session = requests.Session()

    def esperar_salud(self, intentos: int = 24):
        for i in range(intentos):
            try:
                r = self.session.get(f"{self.base_url}/api/health", timeout=4)
                if r.status_code == 200 and r.json().get("status") == "ok":
                    logger.info("Metabase disponible y saludable.")
                    return
            except Exception:
                pass
            logger.info(f"Esperando inicio de Metabase ({i + 1}/{intentos})...")
            time.sleep(5)
        raise RuntimeError("Metabase no respondió en /api/health dentro del tiempo esperado.")

    def autenticar_o_inicializar(self, email: str, password: str, first: str, last: str):
        props = self.session.get(f"{self.base_url}/api/session/properties", timeout=10).json()
        setup_token = props.get("setup-token")

        if setup_token:
            logger.info("Instancia fresca de Metabase detectada. Ejecutando setup inicial...")
            payload = {
                "token": setup_token,
                "user": {
                    "first_name": first,
                    "last_name": last,
                    "email": email,
                    "password": password,
                    "site_name": "Aduanas Chile BI (DAR)",
                },
                "prefs": {
                    "site_name": "Aduanas Chile BI (DAR)",
                    "site_locale": "es",
                    "allow_tracking": False,
                },
            }
            r = self.session.post(f"{self.base_url}/api/setup", json=payload, timeout=20)
            if r.status_code not in (200, 201):
                raise RuntimeError(f"Error en /api/setup: {r.status_code} {r.text}")
            token_sesion = r.json().get("id")
        else:
            logger.info("Metabase ya inicializado. Iniciando sesión...")
            r = self.session.post(
                f"{self.base_url}/api/session",
                json={"username": email, "password": password},
                timeout=15,
            )
            if r.status_code != 200:
                raise RuntimeError(f"Error en login Metabase (/api/session): {r.status_code} {r.text}")
            token_sesion = r.json().get("id")

        self.session.headers.update({"X-Metabase-Session": token_sesion})
        logger.info("Sesión administrativa de Metabase autenticada.")

    def asegurar_bd_postgres(self, pg_host: str, pg_port: int, pg_db: str, pg_user: str, pg_pass: str) -> int:
        r = self.session.get(f"{self.base_url}/api/database", timeout=10)
        r.raise_for_status()
        dbs = r.json().get("data", r.json()) if isinstance(r.json(), dict) else r.json()

        nombre_bd = "Aduanas Chile DW (PostgreSQL)"
        for db in dbs:
            if db.get("name") == nombre_bd:
                db_id = db["id"]
                logger.info(f"Base de datos '{nombre_bd}' ya registrada (id={db_id}). Sincronizando esquema...")
                self.session.post(f"{self.base_url}/api/database/{db_id}/sync_schema", timeout=15)
                return db_id

        payload = {
            "engine": "postgres",
            "name": nombre_bd,
            "details": {
                "host": pg_host,
                "port": pg_port,
                "dbname": pg_db,
                "user": pg_user,
                "password": pg_pass,
                "ssl": False,
                "tunnel-enabled": False,
            },
            "is_full_sync": True,
            "auto_run_queries": True,
        }
        res = self.session.post(f"{self.base_url}/api/database", json=payload, timeout=20)
        if res.status_code not in (200, 201):
            raise RuntimeError(f"Error registrando PostgreSQL en Metabase: {res.status_code} {res.text}")
        db_id = res.json()["id"]
        logger.info(f"Base de datos PostgreSQL registrada en Metabase (id={db_id}).")
        time.sleep(3)
        self.session.post(f"{self.base_url}/api/database/{db_id}/sync_schema", timeout=15)
        return db_id

    def obtener_mapa_campos(self, db_id: int) -> dict:
        """Devuelve {(schema, table, column): field_id} para Field Filters."""
        for _ in range(6):
            r = self.session.get(f"{self.base_url}/api/database/{db_id}/metadata", timeout=15)
            r.raise_for_status()
            meta = r.json()
            mapa = {}
            for tbl in meta.get("tables", []):
                schema = tbl.get("schema")
                tname = tbl.get("name")
                for fld in tbl.get("fields", []):
                    mapa[(schema, tname, fld.get("name"))] = fld.get("id")
            if ("bi", "v_dar_analysis_operaciones", "nombre_aduana") in mapa:
                return mapa
            logger.info("Esperando sincronización de esquema `bi` en Metabase...")
            self.session.post(f"{self.base_url}/api/database/{db_id}/sync_schema", timeout=15)
            time.sleep(3)
        return mapa

    def asegurar_coleccion(self, nombre: str) -> tuple:
        r = self.session.get(f"{self.base_url}/api/collection", timeout=10)
        r.raise_for_status()
        for col in r.json():
            if col.get("name") == nombre and not col.get("archived"):
                col_id = col["id"]
                dash_map, old_cards = self.obtener_items_coleccion(col_id)
                return col_id, dash_map, old_cards

        res = self.session.post(
            f"{self.base_url}/api/collection",
            json={"name": nombre, "description": "Evaluación 3 INF-522: Solución BI DAR Aduanas de Chile"},
            timeout=10,
        )
        res.raise_for_status()
        return res.json()["id"], {}, []

    def obtener_items_coleccion(self, col_id: int) -> tuple:
        r = self.session.get(f"{self.base_url}/api/collection/{col_id}/items", timeout=10)
        if r.status_code != 200:
            return {}, []
        items = r.json().get("data", [])
        dashboards = {}
        old_cards = []
        for it in items:
            if it.get("model") == "dashboard":
                dashboards[it.get("name")] = it.get("id")
            elif it.get("model") == "card":
                old_cards.append(it.get("id"))
        return dashboards, old_cards

    def eliminar_cards(self, card_ids: list):
        for cid in card_ids:
            try:
                self.session.delete(f"{self.base_url}/api/card/{cid}", timeout=10)
            except Exception as exc:
                logger.warning(f"No se pudo eliminar card antigua {cid}: {exc}")
        if card_ids:
            logger.info(f"Eliminadas {len(card_ids)} tarjetas antiguas tras actualizar dashboards.")

    def crear_o_reutilizar_dashboard(self, nombre: str, descripcion: str, col_id: int, existing_dashboards: dict, parameters: list = None) -> int:
        if nombre in existing_dashboards:
            dash_id = existing_dashboards[nombre]
            logger.info(f"Reutilizando dashboard existente '{nombre}' (id={dash_id}).")
            return dash_id
        return self.crear_card_dashboard_nuevo(nombre, descripcion, col_id, parameters)

    def crear_card_dashboard_nuevo(self, nombre: str, descripcion: str, col_id: int, parameters: list = None) -> int:
        return self.crear_dashboard(nombre, descripcion, col_id, parameters)

    def crear_card_sql(
        self,
        nombre: str,
        descripcion: str,
        db_id: int,
        col_id: int,
        sql_query: str,
        display: str = "table",
        viz_settings: dict = None,
        template_tags: dict = None,
    ) -> int:
        payload = {
            "name": nombre,
            "description": descripcion,
            "collection_id": col_id,
            "display": display,
            "visualization_settings": viz_settings or {},
            "dataset_query": {
                "type": "native",
                "database": db_id,
                "native": {
                    "query": sql_query.strip(),
                    "template-tags": template_tags or {},
                },
            },
        }
        r = self.session.post(f"{self.base_url}/api/card", json=payload, timeout=15)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Error creando card '{nombre}': {r.status_code} {r.text}")
        return r.json()["id"]

    def crear_dashboard(self, nombre: str, descripcion: str, col_id: int, parameters: list = None) -> int:
        payload = {
            "name": nombre,
            "description": descripcion,
            "collection_id": col_id,
            "parameters": parameters or [],
        }
        r = self.session.post(f"{self.base_url}/api/dashboard", json=payload, timeout=15)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Error creando dashboard '{nombre}': {r.status_code} {r.text}")
        return r.json()["id"]

    def actualizar_dashboard_completo(self, dash_id: int, dashcards: list, parameters: list = None):
        dash = self.session.get(f"{self.base_url}/api/dashboard/{dash_id}", timeout=10).json()
        payload = {
            "name": dash["name"],
            "description": dash.get("description", ""),
            "parameters": parameters if parameters is not None else dash.get("parameters", []),
            "dashcards": dashcards,
        }
        r = self.session.put(f"{self.base_url}/api/dashboard/{dash_id}", json=payload, timeout=20)
        if r.status_code not in (200, 201):
            raise RuntimeError(f"Error actualizando dashboard {dash_id}: {r.status_code} {r.text}")


def build_text_dashcard(temp_id: int, text: str, row: int, col: int, size_x: int, size_y: int) -> dict:
    return {
        "id": temp_id,
        "card_id": None,
        "row": row,
        "col": col,
        "size_x": size_x,
        "size_y": size_y,
        "visualization_settings": {
            "virtual_card": {
                "name": None,
                "display": "text",
                "visualization_settings": {},
                "dataset_query": {},
                "archived": False,
            },
            "text": text,
        },
        "parameter_mappings": [],
    }


def build_card_dashcard(
    temp_id: int,
    card_id: int,
    row: int,
    col: int,
    size_x: int,
    size_y: int,
    parameter_mappings: list = None,
    viz_override: dict = None,
) -> dict:
    return {
        "id": temp_id,
        "card_id": card_id,
        "row": row,
        "col": col,
        "size_x": size_x,
        "size_y": size_y,
        "visualization_settings": viz_override or {},
        "parameter_mappings": parameter_mappings or [],
    }


def main():
    cargar_env()
    en_docker = Path("/.dockerenv").exists()
    default_mb_url = "http://metabase:3000" if en_docker else f"http://localhost:{os.getenv('METABASE_PORT', '3000')}"
    mb_url = os.getenv("METABASE_URL", default_mb_url)
    mb_email = os.getenv("METABASE_ADMIN_EMAIL", "datacustoms@aduanas-bi.local")
    mb_pass = os.getenv("METABASE_ADMIN_PASSWORD")
    mb_first = os.getenv("METABASE_ADMIN_FIRST", "Equipo")
    mb_last = os.getenv("METABASE_ADMIN_LAST", "DataCustoms")

    # Metabase corre dentro de Docker, por lo que se conecta a PostgreSQL en la red interna (postgres:5432)
    pg_host = os.getenv("MB_PG_HOST", "postgres")
    pg_port = int(os.getenv("MB_PG_PORT", "5432"))
    pg_db = os.getenv("POSTGRES_DB", "aduanas_dw")
    pg_user = os.getenv("BI_READER_USER", "bi_reader")
    pg_pass = os.getenv("BI_READER_PASSWORD") or os.getenv("POSTGRES_PASSWORD")

    if not mb_pass or not pg_pass:
        raise RuntimeError("Faltan METABASE_ADMIN_PASSWORD o credenciales PostgreSQL en .env")

    client = MetabaseClient(mb_url)
    client.esperar_salud()
    client.autenticar_o_inicializar(mb_email, mb_pass, mb_first, mb_last)
    db_id = client.asegurar_bd_postgres(pg_host, pg_port, pg_db, pg_user, pg_pass)
    campos = client.obtener_mapa_campos(db_id)
    col_id, existing_dashboards, old_card_ids = client.asegurar_coleccion("E3 - Aduanas Chile (DAR)")

    # Reutilizar IDs existentes (ej. 5, 6, 7) o crear los 3 Dashboards DAR
    dash_d_id = client.crear_o_reutilizar_dashboard(
        "01. Dashboard Ejecutivo (D) - Aduanas Chile",
        "Nivel Dashboard (DAR): KPIs principales, metas, tendencia temporal y señales visuales de desviación.",
        col_id,
        existing_dashboards,
    )

    params_analysis = [
        {"id": "p_mes", "name": "Mes", "slug": "mes", "type": "number/="},
        {"id": "p_aduana", "name": "Aduana", "slug": "aduana", "type": "string/="},
        {"id": "p_pais", "name": "País Socio", "slug": "pais", "type": "string/="},
        {"id": "p_flujo", "name": "Tipo de Flujo", "slug": "tipo_flujo", "type": "string/="},
        {"id": "p_via", "name": "Vía Transporte", "slug": "via_transporte", "type": "string/="},
        {"id": "p_atipico", "name": "Clasificación Atípico", "slug": "atipico", "type": "string/="},
    ]
    dash_a_id = client.crear_o_reutilizar_dashboard(
        "02. Analysis Exploratorio (A) - Aduanas Chile",
        "Nivel Analysis (DAR): Filtros dinámicos, evolución temporal 2026 y exploración de desviaciones.",
        col_id,
        existing_dashboards,
        parameters=params_analysis,
    )

    params_reporting = [
        {"id": "r_flujo", "name": "Tipo de Flujo", "slug": "tipo_flujo", "type": "string/="},
        {"id": "r_aduana", "name": "Aduana", "slug": "aduana", "type": "string/="},
        {"id": "r_pais", "name": "País Socio", "slug": "pais", "type": "string/="},
    ]
    dash_r_id = client.crear_o_reutilizar_dashboard(
        "03. Reporting y Exportación (R) - Aduanas Chile",
        "Nivel Reporting (DAR): Fichas técnicas de KPIs, auditoría ETL y detalle granular descargable (CSV/XLSX).",
        col_id,
        existing_dashboards,
        parameters=params_reporting,
    )

    nav_banner = (
        f"### Estructura DAR — Aduanas de Chile (INF-522)  \n"
        f"**Navegación directa:** "
        f"[📊 D: Dashboard Ejecutivo](/dashboard/{dash_d_id}) &nbsp;|&nbsp; "
        f"[🔍 A: Analysis Exploratorio](/dashboard/{dash_a_id}) &nbsp;|&nbsp; "
        f"[📑 R: Reporting y Descarga](/dashboard/{dash_r_id}) &nbsp;|&nbsp; "
        f"[🤖 Agente Conversacional BI](http://localhost:8501)"
    )

    # ------------------------------------------------------------------
    # TARJETAS PARA NIVEL D (DASHBOARD EJECUTIVO)
    # ------------------------------------------------------------------
    c_fob = client.crear_card_sql(
        "Exportaciones FOB (M USD)",
        "Valor FOB acumulado exportado desde el Data Warehouse (en millones de USD).",
        db_id, col_id,
        "SELECT ROUND(total_fob_usd / 1000000.0, 2) AS \"FOB (M USD)\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
        viz_settings={"column_settings": {'["name","FOB (M USD)"]': {"prefix": "$", "suffix": " M", "decimals": 2}}},
    )
    c_cif = client.crear_card_sql(
        "Importaciones CIF (M USD)",
        "Valor CIF acumulado importado DIN (en millones de USD).",
        db_id, col_id,
        "SELECT ROUND(total_cif_usd / 1000000.0, 2) AS \"CIF (M USD)\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
        viz_settings={"column_settings": {'["name","CIF (M USD)"]': {"prefix": "$", "suffix": " M", "decimals": 2}}},
    )
    c_saldo = client.crear_card_sql(
        "Saldo Comercial Neto (M USD)",
        "Diferencia FOB - CIF nacional (en millones de USD).",
        db_id, col_id,
        "SELECT ROUND(saldo_comercial_usd / 1000000.0, 2) AS \"Saldo (M USD)\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
        viz_settings={"column_settings": {'["name","Saldo (M USD)"]': {"prefix": "$", "suffix": " M", "decimals": 2}}},
    )
    c_cob = client.crear_card_sql(
        "Tasa de Cobertura Global",
        "Meta >= 100%. Mide qué % de las importaciones se cubre con exportaciones.",
        db_id, col_id,
        "SELECT tasa_cobertura_global_pct AS \"Cobertura (%)\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
        viz_settings={"column_settings": {'["name","Cobertura (%)"]': {"suffix": "%", "decimals": 2}}},
    )
    c_ton = client.crear_card_sql(
        "Carga Física Movilizada (Ton)",
        "Toneladas métricas totales fiscalizadas en el período.",
        db_id, col_id,
        "SELECT ROUND(total_toneladas, 0) AS \"Toneladas\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
        viz_settings={"column_settings": {'["name","Toneladas"]': {"suffix": " t", "decimals": 0}}},
    )
    c_ops = client.crear_card_sql(
        "Declaraciones en DW",
        "Total de operaciones únicas cargadas en dw.fact_comercio_exterior.",
        db_id, col_id,
        "SELECT total_operaciones AS \"Operaciones DW\" FROM bi.v_dar_dashboard_ejecutivo;",
        display="scalar",
    )

    c_semaforo_kpis = client.crear_card_sql(
        "Semáforo Ejecutivo de los 5 KPIs y Metas",
        "Estado actual, señal visual de desviación y meta/umbral para los 5 KPIs del proyecto.",
        db_id, col_id,
        """
        SELECT
            codigo_kpi AS "KPI",
            nombre_kpi AS "Indicador",
            valor_actual AS "Valor Actual",
            CASE
                WHEN estado_meta LIKE 'CUMPLE%' THEN '🟢 ' || estado_meta
                WHEN estado_meta LIKE 'MIXTO%' THEN '🟡 ' || estado_meta
                ELSE '🔴 ' || estado_meta
            END AS "Señal / Estado",
            meta_umbral AS "Meta / Umbral"
        FROM bi.v_dar_kpis_fichas
        ORDER BY codigo_kpi;
        """,
        display="table",
    )

    c_d_kpi1 = client.crear_card_sql(
        "KPI 01 · Exportaciones FOB por Aduana (M USD)",
        "Puertos chilenos reales (FOB). Importaciones DIN centralizadas en Nodo 0.",
        db_id, col_id,
        """
        SELECT
            nombre_aduana AS "Aduana",
            ROUND(exportaciones_fob_usd / 1000000.0, 2) AS "Export FOB (M USD)"
        FROM bi.v_dar_kpi01_aduana_resumen
        WHERE codigo_aduana > 0
        ORDER BY exportaciones_fob_usd DESC;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["Aduana"],
            "graph.metrics": ["Export FOB (M USD)"],
            "graph.x_axis.title_text": "Aduana Física",
            "graph.y_axis.title_text": "Millones USD (FOB)",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": True,
        },
    )

    c_d_kpi2 = client.crear_card_sql(
        "KPI 02 · Costo Logístico sobre CIF (%)",
        "Meta: Marítima <= 10%, Otros <= 15%. Estándar CEPAL 8% flete + 1% seguro = 9,00%.",
        db_id, col_id,
        """
        SELECT
            nombre_via_transporte AS "Vía de Transporte",
            pct_costo_logistico AS "Incidencia (%)"
        FROM mart.kpi_02_incidencia_costo_logistico
        ORDER BY monto_cif_usd DESC;
        """,
        display="bar",
        viz_settings={
            "graph.dimensions": ["Vía de Transporte"],
            "graph.metrics": ["Incidencia (%)"],
            "graph.y_axis.title_text": "Incidencia (% sobre CIF)",
            "graph.x_axis.title_text": "Vía de Transporte",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.y_axis.max": 12,
            "graph.show_values": True,
            "graph.show_goal": True,
            "graph.goal_value": 10.0,
            "graph.goal_label": "Meta <= 10%",
        },
    )

    c_d_kpi3 = client.crear_card_sql(
        "KPI 03 · Concentración de Carga por Aduana (%)",
        "Alerta de cuello de botella si una aduana supera el 40% de carga nacional.",
        db_id, col_id,
        """
        SELECT
            nombre_aduana AS "Aduana",
            pct_concentracion AS "Concentración (%)"
        FROM mart.kpi_03_concentracion_carga_aduanera
        ORDER BY toneladas_aduana DESC
        LIMIT 8;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["Aduana"],
            "graph.metrics": ["Concentración (%)"],
            "graph.x_axis.title_text": "Aduana Física",
            "graph.y_axis.title_text": "% Carga Física Nacional",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": True,
            "graph.show_goal": True,
            "graph.goal_value": 40.0,
            "graph.goal_label": "Alerta: 40%",
        },
    )

    c_d_kpi4 = client.crear_card_sql(
        "KPI 04 · Densidad de Valor Exportado (USD/Ton)",
        "Top 10 socios exportadores ordenados por densidad económica. Meta >= 1.200 USD/Ton.",
        db_id, col_id,
        """
        SELECT pais AS "País Destino", usd_ton AS "USD por Tonelada"
        FROM (
            SELECT nombre_pais AS pais, valor_usd_por_tonelada AS usd_ton, monto_fob_total_usd
            FROM mart.kpi_04_valor_agregado_tonelada
            WHERE tipo_flujo = 'EXPORTACION'
            ORDER BY monto_fob_total_usd DESC
            LIMIT 10
        ) top10
        ORDER BY usd_ton DESC;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["País Destino"],
            "graph.metrics": ["USD por Tonelada"],
            "graph.x_axis.title_text": "País Destino",
            "graph.y_axis.title_text": "USD por Tonelada (Meta >= 1.200)",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": True,
            "graph.show_goal": True,
            "graph.goal_value": 1200.0,
            "graph.goal_label": "Meta: 1.200 USD/t",
        },
    )

    c_d_kpi5 = client.crear_card_sql(
        "KPI 05 · Participación de Socios Comerciales (%)",
        "Alerta de sobreexposición si un socio supera el 35% del intercambio nacional.",
        db_id, col_id,
        """
        SELECT
            nombre_pais AS "Socio Comercial",
            pct_participacion AS "Participación (%)"
        FROM mart.kpi_05_participacion_socios_comerciales
        ORDER BY intercambio_total_usd DESC
        LIMIT 10;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["Socio Comercial"],
            "graph.metrics": ["Participación (%)"],
            "graph.x_axis.title_text": "Socio Comercial",
            "graph.y_axis.title_text": "% Intercambio Nacional",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.y_axis.max": 40,
            "graph.show_values": True,
            "graph.show_goal": True,
            "graph.goal_value": 35.0,
            "graph.goal_label": "Alerta: 35%",
        },
    )

    c_d_tendencia = client.crear_card_sql(
        "Tendencia Mensual 2026: Exportaciones FOB vs Importaciones CIF (M USD)",
        "Evolución mensual comparada (FOB vs CIF) para detectar meses de superávit y déficit desde la vista ejecutiva.",
        db_id, col_id,
        """
        SELECT
            anio::TEXT || '-' || LPAD(mes::TEXT, 2, '0') AS "Periodo",
            ROUND(SUM(exportaciones_fob_usd) / 1000000.0, 2) AS "Export FOB (M USD)",
            ROUND(SUM(importaciones_cif_usd) / 1000000.0, 2) AS "Import CIF (M USD)"
        FROM bi.v_dar_analysis_operaciones
        GROUP BY anio, mes
        ORDER BY anio, mes;
        """,
        display="line",
        viz_settings={
            "graph.dimensions": ["Periodo"],
            "graph.metrics": ["Export FOB (M USD)", "Import CIF (M USD)"],
            "graph.x_axis.title_text": "Período Mensual (2026)",
            "graph.y_axis.title_text": "Millones USD",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": False,
        },
    )

    # Montar Dashboard Ejecutivo (D) con diseño espacioso (3 tarjetas por fila, máx 2 gráficos por fila)
    dashcards_d = [
        build_text_dashcard(-1, nav_banner, 0, 0, 24, 2),
        build_card_dashcard(-2, c_fob, 2, 0, 8, 3),
        build_card_dashcard(-3, c_cif, 2, 8, 8, 3),
        build_card_dashcard(-4, c_saldo, 2, 16, 8, 3),
        build_card_dashcard(-5, c_cob, 5, 0, 8, 3),
        build_card_dashcard(-6, c_ton, 5, 8, 8, 3),
        build_card_dashcard(-7, c_ops, 5, 16, 8, 3),
        build_card_dashcard(-8, c_semaforo_kpis, 8, 0, 24, 7),
        build_card_dashcard(-9, c_d_kpi1, 15, 0, 12, 8, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
        build_card_dashcard(-10, c_d_kpi3, 15, 12, 12, 8, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
        build_card_dashcard(-11, c_d_kpi4, 23, 0, 12, 8, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
        build_card_dashcard(-12, c_d_kpi5, 23, 12, 12, 8, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
        build_card_dashcard(-13, c_d_kpi2, 31, 0, 12, 7, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
        build_card_dashcard(-14, c_d_tendencia, 31, 12, 12, 7, viz_override={
            "click_behavior": {"type": "link", "linkType": "dashboard", "targetId": dash_a_id}
        }),
    ]
    client.actualizar_dashboard_completo(dash_d_id, dashcards_d)

    # ------------------------------------------------------------------
    # TARJETAS PARA NIVEL A (ANALYSIS EXPLORATORIO CON FILTROS)
    # ------------------------------------------------------------------
    def tags_analysis():
        def fld(col_name, default_type="text", display_name=None):
            fid = campos.get(("bi", "v_dar_analysis_operaciones", col_name))
            if fid:
                return {
                    "id": f"tag_{col_name}",
                    "name": col_name,
                    "display-name": display_name or col_name,
                    "type": "dimension",
                    "dimension": ["field", fid, None],
                    "widget-type": "string/=",
                }
            return {
                "id": f"tag_{col_name}",
                "name": col_name,
                "display-name": display_name or col_name,
                "type": default_type,
            }

        return {
            "mes": fld("mes", "number", "Mes"),
            "nombre_aduana": fld("nombre_aduana", "text", "Aduana"),
            "nombre_pais": fld("nombre_pais", "text", "País Socio"),
            "tipo_flujo": fld("tipo_flujo", "text", "Tipo de Flujo"),
            "nombre_via_transporte": fld("nombre_via_transporte", "text", "Vía Transporte"),
            "clasificacion_atipico": fld("clasificacion_atipico", "text", "Atípico"),
        }

    t_tags = tags_analysis()
    where_analysis = """
        WHERE 1=1
          [[AND {{mes}}]]
          [[AND {{nombre_aduana}}]]
          [[AND {{nombre_pais}}]]
          [[AND {{tipo_flujo}}]]
          [[AND {{nombre_via_transporte}}]]
          [[AND {{clasificacion_atipico}}]]
    """
    # Si algún tag no encontró field_id, ajustar sintaxis SQL según tipo de tag
    conds = []
    mapping_cols = [
        ("mes", "mes", "p_mes"),
        ("nombre_aduana", "nombre_aduana", "p_aduana"),
        ("nombre_pais", "nombre_pais", "p_pais"),
        ("tipo_flujo", "tipo_flujo", "p_flujo"),
        ("nombre_via_transporte", "nombre_via_transporte", "p_via"),
        ("clasificacion_atipico", "clasificacion_atipico", "p_atipico"),
    ]
    for tag_name, col_sql, _ in mapping_cols:
        if t_tags[tag_name]["type"] == "dimension":
            conds.append(f"[[AND {{{{{tag_name}}}}}]]")
        else:
            conds.append(f"[[AND {col_sql} = {{{{{tag_name}}}}}]]")
    where_analysis = "WHERE 1=1\n          " + "\n          ".join(conds)

    c_a_temporal = client.crear_card_sql(
        "A1 · Evolución Mensual 2026: Exportaciones FOB vs Importaciones CIF",
        "Análisis temporal cronológico (Enero–Octubre) para identificar estacionalidad y brechas mensuales.",
        db_id, col_id,
        f"""
        SELECT
            anio::TEXT || '-' || LPAD(mes::TEXT, 2, '0') AS "Periodo",
            ROUND(SUM(exportaciones_fob_usd) / 1000000.0, 2) AS "Export FOB (M USD)",
            ROUND(SUM(importaciones_cif_usd) / 1000000.0, 2) AS "Import CIF (M USD)"
        FROM bi.v_dar_analysis_operaciones
        {where_analysis}
        GROUP BY anio, mes
        ORDER BY anio, mes;
        """,
        display="line",
        viz_settings={
            "graph.dimensions": ["Periodo"],
            "graph.metrics": ["Export FOB (M USD)", "Import CIF (M USD)"],
            "graph.y_axis.title_text": "Millones USD",
            "graph.x_axis.title_text": "Período Mensual (2026)",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": False,
        },
        template_tags=t_tags,
    )

    c_a_zona = client.crear_card_sql(
        "A2 · Segmentación por Zona Geográfica y Origen de Aduana",
        "Permite investigar cuánta carga proviene de puertos chilenos directos vs importaciones centralizadas (código 0).",
        db_id, col_id,
        f"""
        SELECT
            zona_geografica AS "Zona Geográfica",
            origen_aduana AS "Origen Aduana",
            SUM(cantidad_operaciones) AS "Operaciones",
            ROUND(SUM(toneladas_totales), 2) AS "Toneladas",
            ROUND(SUM(exportaciones_fob_usd) / 1000000.0, 2) AS "Export FOB (M USD)",
            ROUND(SUM(importaciones_cif_usd) / 1000000.0, 2) AS "Import CIF (M USD)"
        FROM bi.v_dar_analysis_operaciones
        {where_analysis}
        GROUP BY zona_geografica, origen_aduana
        ORDER BY "Toneladas" DESC;
        """,
        display="table",
        template_tags=t_tags,
    )

    c_a_paises = client.crear_card_sql(
        "A3 · Comparativa de Socios: Densidad Exportadora (USD/Ton)",
        "Explora causas de desviación en KPI 04 ordenado de mayor a menor valor agregado por tonelada exportada.",
        db_id, col_id,
        f"""
        SELECT pais AS "País Socio", region AS "Región", fob_m AS "FOB (M USD)", ton AS "Toneladas", usd_ton AS "USD/Ton"
        FROM (
            SELECT
                nombre_pais AS pais,
                continente_region AS region,
                ROUND(SUM(exportaciones_fob_usd) / 1000000.0, 2) AS fob_m,
                ROUND(SUM(toneladas_totales), 2) AS ton,
                ROUND(SUM(exportaciones_fob_usd) / NULLIF(SUM(toneladas_totales), 0), 2) AS usd_ton,
                SUM(exportaciones_fob_usd) AS fob_raw
            FROM bi.v_dar_analysis_operaciones
            {where_analysis}
              AND tipo_flujo = 'EXPORTACION'
            GROUP BY nombre_pais, continente_region
            HAVING SUM(exportaciones_fob_usd) > 0
            ORDER BY fob_raw DESC
            LIMIT 12
        ) sub
        ORDER BY usd_ton DESC;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["País Socio"],
            "graph.metrics": ["USD/Ton"],
            "graph.x_axis.title_text": "País Socio",
            "graph.y_axis.title_text": "USD / Tonelada",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": True,
            "graph.show_goal": True,
            "graph.goal_value": 1200.0,
            "graph.goal_label": "Meta: 1.200 USD/t",
        },
        template_tags=t_tags,
    )

    c_a_banderas = client.crear_card_sql(
        "A4 · Auditoría de Gobernanza: Atípicos y Estimaciones Normativas",
        "Muestra el impacto de las 4 banderas booleanas de calidad en los datos filtrados sin doble conteo de flujos.",
        db_id, col_id,
        f"""
        SELECT
            tipo_flujo AS "Flujo",
            clasificacion_atipico AS "Atípicos",
            origen_montos AS "Origen Montos",
            SUM(cantidad_operaciones) AS "Operaciones",
            ROUND(SUM(toneladas_totales), 2) AS "Toneladas",
            ROUND(SUM(intercambio_comercial_usd) / 1000000.0, 2) AS "Intercambio (M USD)"
        FROM bi.v_dar_analysis_operaciones
        {where_analysis}
        GROUP BY tipo_flujo, clasificacion_atipico, origen_montos
        ORDER BY "Operaciones" DESC;
        """,
        display="table",
        template_tags=t_tags,
    )

    c_a_vias = client.crear_card_sql(
        "A5 · Carga Movilizada por Vía de Transporte (Ton)",
        "Comparativa en barras horizontales (mejor práctica de escala para comparar Marítima, Terrestre y Aérea).",
        db_id, col_id,
        f"""
        SELECT
            nombre_via_transporte AS "Vía de Transporte",
            ROUND(SUM(toneladas_totales), 1) AS "Toneladas"
        FROM bi.v_dar_analysis_operaciones
        {where_analysis}
        GROUP BY nombre_via_transporte
        ORDER BY "Toneladas" DESC;
        """,
        display="row",
        viz_settings={
            "graph.dimensions": ["Vía de Transporte"],
            "graph.metrics": ["Toneladas"],
            "graph.x_axis.title_text": "Vía de Transporte",
            "graph.y_axis.title_text": "Toneladas Físicas",
            "graph.y_axis.auto_range": False,
            "graph.y_axis.min": 0,
            "graph.show_values": True,
        },
        template_tags=t_tags,
    )

    def mappings_for(card_id):
        res = []
        for tag_name, _, param_id in mapping_cols:
            target = (
                ["dimension", ["template-tag", tag_name]]
                if t_tags[tag_name]["type"] == "dimension"
                else ["variable", ["template-tag", tag_name]]
            )
            res.append({"parameter_id": param_id, "card_id": card_id, "target": target})
        return res

    dashcards_a = [
        build_text_dashcard(-1, nav_banner + "\n\n**Vista Analysis (A):** Utiliza los filtros superiores para segmentar por Mes, Aduana, País, Flujo, Vía o Registros Atípicos.", 0, 0, 24, 3),
        build_card_dashcard(-2, c_a_temporal, 3, 0, 14, 7, parameter_mappings=mappings_for(c_a_temporal)),
        build_card_dashcard(-3, c_a_vias, 3, 14, 10, 7, parameter_mappings=mappings_for(c_a_vias)),
        build_card_dashcard(-4, c_a_paises, 10, 0, 14, 7, parameter_mappings=mappings_for(c_a_paises)),
        build_card_dashcard(-5, c_a_zona, 10, 14, 10, 7, parameter_mappings=mappings_for(c_a_zona)),
        build_card_dashcard(-6, c_a_banderas, 17, 0, 24, 6, parameter_mappings=mappings_for(c_a_banderas)),
    ]
    client.actualizar_dashboard_completo(dash_a_id, dashcards_a, parameters=params_analysis)

    # ------------------------------------------------------------------
    # TARJETAS PARA NIVEL R (REPORTING Y EXPORTACIÓN)
    # ------------------------------------------------------------------
    def tags_reporting():
        out = {}
        for col_name, dname in [
            ("tipo_flujo", "Tipo de Flujo"),
            ("nombre_aduana", "Aduana"),
            ("nombre_pais", "País Socio"),
        ]:
            fid = campos.get(("bi", "v_dar_reporting_detalle", col_name))
            if fid:
                out[col_name] = {
                    "id": f"rtag_{col_name}",
                    "name": col_name,
                    "display-name": dname,
                    "type": "dimension",
                    "dimension": ["field", fid, None],
                    "widget-type": "string/=",
                }
            else:
                out[col_name] = {"id": f"rtag_{col_name}", "name": col_name, "display-name": dname, "type": "text"}
        return out

    r_tags = tags_reporting()
    r_conds = []
    r_map_cols = [
        ("tipo_flujo", "tipo_flujo", "r_flujo"),
        ("nombre_aduana", "nombre_aduana", "r_aduana"),
        ("nombre_pais", "nombre_pais", "r_pais"),
    ]
    for tag_name, col_sql, _ in r_map_cols:
        if r_tags[tag_name]["type"] == "dimension":
            r_conds.append(f"[[AND {{{{{tag_name}}}}}]]")
        else:
            r_conds.append(f"[[AND {col_sql} = {{{{{tag_name}}}}}]]")
    where_rep = "WHERE 1=1\n          " + "\n          ".join(r_conds)

    c_r_fichas = client.crear_card_sql(
        "R1 · Fichas Oficiales de los 5 KPIs (Fórmula, Fuente, Usuario y Decisión)",
        "Documentación viva de pauta dentro del BI para responder al instante en la defensa.",
        db_id, col_id,
        """
        SELECT
            codigo_kpi AS "Código",
            nombre_kpi AS "Indicador",
            objetivo AS "Objetivo",
            formula AS "Fórmula SQL",
            fuente AS "Fuente",
            periodicidad AS "Periodicidad",
            meta_umbral AS "Meta / Umbral",
            usuario_responsable AS "Usuario Responsable",
            decision_apoyada AS "Decisión que Apoya",
            valor_actual AS "Valor Actual",
            estado_meta AS "Estado"
        FROM bi.v_dar_kpis_fichas
        ORDER BY codigo_kpi;
        """,
        display="table",
    )

    c_r_respaldo = client.crear_card_sql(
        "R2 · Detalle Granular de Operaciones Aduaneras (Descargable CSV / XLSX)",
        "Registros detallados desde dw.fact_comercio_exterior con dimensiones y banderas de auditoría.",
        db_id, col_id,
        f"""
        SELECT
            codigo_operacion AS "Código Operación",
            tipo_flujo AS "Flujo",
            anio AS "Año",
            mes AS "Mes",
            nombre_aduana AS "Aduana",
            nombre_pais AS "País",
            nombre_via_transporte AS "Vía",
            peso_toneladas AS "Toneladas",
            monto_fob_usd AS "FOB USD",
            monto_flete_usd AS "Flete USD",
            monto_seguro_usd AS "Seguro USD",
            monto_cif_usd AS "CIF USD",
            aduana_estimada AS "Aduana Est.",
            montos_estimados AS "Montos Est.",
            es_atipico AS "Atípico"
        FROM bi.v_dar_reporting_detalle
        {where_rep}
        ORDER BY fecha_operacion DESC, codigo_operacion
        LIMIT 1000;
        """,
        display="table",
        template_tags=r_tags,
    )

    c_r_audit = client.crear_card_sql(
        "R3 · Bitácora de Auditoría ETL en Vivo (public.etl_audit)",
        "Evidencia de trazabilidad y estabilidad tras ejecutar Airflow en vivo.",
        db_id, col_id,
        """
        SELECT
            id_audit AS "ID",
            dag_id AS "DAG",
            fuente AS "Fuente",
            duracion_seg AS "Duración (s)",
            filas_leidas AS "Leídas",
            filas_cargadas AS "Cargadas DW",
            porcentaje_nulos AS "% Nulos",
            estado AS "Estado",
            fecha_fin AS "Fecha Término"
        FROM bi.v_dar_auditoria_etl
        LIMIT 20;
        """,
        display="table",
    )

    def mappings_rep(card_id):
        res = []
        for tag_name, _, param_id in r_map_cols:
            target = (
                ["dimension", ["template-tag", tag_name]]
                if r_tags[tag_name]["type"] == "dimension"
                else ["variable", ["template-tag", tag_name]]
            )
            res.append({"parameter_id": param_id, "card_id": card_id, "target": target})
        return res

    dashcards_r = [
        build_text_dashcard(
            -1,
            nav_banner
            + "\n\n**Vista Reporting (R):** Para descargar cualquier tabla en **CSV, Excel (.xlsx) o JSON**, pasa el cursor sobre la esquina superior derecha de la tabla o usa el menú **⋯ -> Exportar como PDF**.",
            0, 0, 24, 3,
        ),
        build_card_dashcard(-2, c_r_fichas, 3, 0, 24, 6),
        build_card_dashcard(-3, c_r_respaldo, 9, 0, 24, 8, parameter_mappings=mappings_rep(c_r_respaldo)),
        build_card_dashcard(-4, c_r_audit, 17, 0, 24, 5),
    ]
    client.actualizar_dashboard_completo(dash_r_id, dashcards_r, parameters=params_reporting)
    client.eliminar_cards(old_card_ids)

    logger.info("=== APROVISIONAMIENTO METABASE DAR COMPLETADO CON ÉXITO ===")
    logger.info(f"01. Dashboard Ejecutivo (D): http://localhost:3000/dashboard/{dash_d_id}")
    logger.info(f"02. Analysis Exploratorio (A): http://localhost:3000/dashboard/{dash_a_id}")
    logger.info(f"03. Reporting y Exportación (R): http://localhost:3000/dashboard/{dash_r_id}")


if __name__ == "__main__":
    main()
