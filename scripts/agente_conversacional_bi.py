"""
Agente Conversacional Conectado al BI (Desafío Opcional - Evaluación 3 INF-522).
Se conecta en tiempo real y en modo SOLO LECTURA a PostgreSQL (aduanas_dw),
traduce preguntas en lenguaje natural sobre los 5 KPIs y el Data Warehouse a
consultas SQL verificables (SELECT), y expone el origen exacto y los datos reales
sin revelar credenciales ni información sensible.
"""

import json
import logging
import os
import re
import unicodedata
from decimal import Decimal
from datetime import date, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import psycopg2
import requests

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("aduanas.bi_agent")

FORBIDDEN_SQL_PATTERN = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|TRUNCATE|CREATE|GRANT|REVOKE|COPY|"
    r"EXECUTE|CALL|DO|PG_SLEEP|PG_AUTHID|PG_SHADOW|PG_USER|PG_ROLES|PG_STAT_ACTIVITY|CURRENT_SETTING|SET)\b",
    re.IGNORECASE,
)

SENSITIVE_PROMPT_PATTERN = re.compile(
    r"\b(password|contraseña|contrasena|clave|secret|secreto|fernet|token|"
    r"api_key|apikey|gemini_api_key|\.env|credencial|credenciales|pg_shadow)\b",
    re.IGNORECASE,
)

SCHEMA_CONTEXT = """
Esquemas disponibles en PostgreSQL (aduanas_dw):
1. mart.kpi_01_balanza_comercial_aduana(codigo_aduana, nombre_aduana, anio, mes, exportaciones_fob_usd, importaciones_cif_usd, saldo_comercial_usd, tasa_cobertura_pct, cumple_meta, formula, fuente)
2. mart.kpi_02_incidencia_costo_logistico(codigo_via_transporte, nombre_via_transporte, codigo_aduana, nombre_aduana, monto_flete_usd, monto_seguro_usd, costo_logistico_usd, monto_cif_usd, pct_costo_logistico, cumple_meta, formula, fuente)
3. mart.kpi_03_concentracion_carga_aduanera(codigo_aduana, nombre_aduana, toneladas_aduana, toneladas_nacionales, pct_concentracion, alerta_cuello_botella, formula, fuente)
4. mart.kpi_04_valor_agregado_tonelada(tipo_flujo, codigo_pais, nombre_pais, monto_fob_total_usd, toneladas_totales, valor_usd_por_tonelada, cumple_meta, formula, fuente)
5. mart.kpi_05_participacion_socios_comerciales(codigo_pais, nombre_pais, exportaciones_fob_usd, importaciones_cif_usd, intercambio_total_usd, intercambio_nacional_usd, pct_participacion, alerta_sobreexposicion, cumple_meta, formula, fuente)
6. bi.v_dar_dashboard_ejecutivo(total_operaciones, total_exportaciones_reg, total_importaciones_reg, total_fob_usd, total_cif_usd, saldo_comercial_usd, estado_balanza_nacional, tasa_cobertura_global_pct, total_toneladas, incidencia_logistica_promedio_pct, max_concentracion_aduana_pct, alertas_cuello_botella, max_participacion_socio_pct, alertas_sobreexposicion, paises_valor_agregado, total_paises_export, registros_atipicos, registros_aduana_estimada, registros_montos_estimados)
7. bi.v_dar_kpis_fichas(codigo_kpi, nombre_kpi, objetivo, formula, fuente, periodicidad, meta_umbral, usuario_responsable, decision_apoyada, valor_actual, estado_meta)
8. bi.v_dar_kpi01_aduana_resumen(codigo_aduana, nombre_aduana, zona_geografica, exportaciones_fob_usd, importaciones_cif_usd, saldo_comercial_usd, tasa_cobertura_pct, estado_balanza, estado_meta)
9. bi.v_dar_analysis_operaciones(anio, mes, nombre_mes, trimestre, tipo_flujo, codigo_aduana, nombre_aduana, zona_geografica, nombre_pais, continente_region, nombre_via_transporte, origen_aduana, origen_montos, clasificacion_atipico, aduana_estimada, montos_estimados, peso_estimado, es_atipico, cantidad_operaciones, toneladas_totales, monto_fob_usd, monto_cif_usd, costo_logistico_usd, exportaciones_fob_usd, importaciones_cif_usd, intercambio_comercial_usd, usd_por_tonelada)
10. bi.v_dar_auditoria_etl(id_audit, dag_id, fuente, duracion_seg, filas_leidas, filas_cargadas, porcentaje_nulos, estado)
"""


def normalizar_texto(texto: str) -> str:
    txt = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", txt.lower()).strip()


def obtener_conexion_lectura():
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5432"))
    db = os.getenv("POSTGRES_DB", "aduanas_dw")

    reader_user = os.getenv("BI_READER_USER", "").strip()
    reader_pass = os.getenv("BI_READER_PASSWORD", "").strip()
    if reader_user and reader_pass:
        try:
            conn = psycopg2.connect(
                host=host, port=port, dbname=db, user=reader_user, password=reader_pass
            )
            conn.set_session(readonly=True, autocommit=True)
            return conn, f"{reader_user} (solo lectura)"
        except Exception as exc:
            logger.warning(f"No se pudo conectar con rol {reader_user}: {exc}")

    user = os.getenv("POSTGRES_USER")
    password = os.getenv("POSTGRES_PASSWORD")
    if not user or not password:
        raise RuntimeError("Faltan variables de conexión PostgreSQL en el entorno.")
    conn = psycopg2.connect(host=host, port=port, dbname=db, user=user, password=password)
    conn.set_session(readonly=True, autocommit=True)
    return conn, "sesión readonly PostgreSQL"


def validar_sql_seguro(sql_query: str) -> str:
    limpio = sql_query.strip().rstrip(";")
    if not limpio:
        raise ValueError("Consulta SQL vacía.")
    if ";" in limpio:
        raise ValueError("Solo se permite una única consulta SELECT.")
    if not re.match(r"^(SELECT|WITH)\b", limpio, re.IGNORECASE):
        raise ValueError("Solo se permiten consultas de lectura (SELECT / WITH).")
    if FORBIDDEN_SQL_PATTERN.search(limpio):
        raise ValueError("La consulta contiene palabras clave no permitidas en modo lectura.")
    return limpio


def serializar_valor(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def ejecutar_consulta_segura(sql_query: str):
    sql_valido = validar_sql_seguro(sql_query)
    conn, modo_conn = obtener_conexion_lectura()
    try:
        cur = conn.cursor()
        cur.execute("SET LOCAL statement_timeout = 5000;")
        cur.execute(sql_valido)
        columns = [desc[0] for desc in cur.description] if cur.description else []
        raw_rows = cur.fetchmany(50)
        rows = [[serializar_valor(cell) for cell in r] for r in raw_rows]
        cur.close()
        return columns, rows, sql_valido, modo_conn
    finally:
        conn.close()


GEMINI_MODELS = [
    os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite"),
    "gemini-3.5-flash",
    "gemini-flash-lite-latest",
    "gemini-flash-latest",
]


def _llamar_gemini(payload: dict, api_key: str, models_override=None):
    for model_name in (models_override or GEMINI_MODELS):
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
        try:
            resp = requests.post(url, json=payload, timeout=15)
            if resp.status_code == 200:
                return resp.json(), model_name
            logger.warning(f"Gemini ({model_name}) HTTP {resp.status_code}: {resp.text[:160]}")
            if resp.status_code not in (404, 429, 503):
                break
        except Exception as exc:
            logger.warning(f"Error llamando a Gemini ({model_name}): {exc}")
    return None, None


def formatear_historial(history: list) -> str:
    if not isinstance(history, list) or not history:
        return ""
    recientes = history[-3:]
    lineas = ["Contexto reciente de la conversación (últimos turnos):"]
    for idx, turn in enumerate(recientes, start=1):
        if not isinstance(turn, dict):
            continue
        q_prev = str(turn.get("question", "")).strip()[:200]
        sql_prev = str(turn.get("sql", "")).strip()[:300]
        ans_prev = str(turn.get("answer", "")).strip()[:280]
        res_prev = str(turn.get("result_sample", "")).strip()[:200]
        lineas.append(f"- Turno {idx}: Pregunta='{q_prev}' | SQL='{sql_prev}' | Datos='{res_prev}' | Respuesta='{ans_prev}'")
    return "\n".join(lineas) + "\n\n"


def consultar_gemini_sql(pregunta: str, history: list = None, error_previo: str = "", models_override=None):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key:
        return None
    correccion = (
        f"\nIMPORTANTE: Tu SQL anterior falló en PostgreSQL con el error:\n{error_previo}\nCorrígelo cuidadosamente.\n"
        if error_previo
        else ""
    )
    ctx_hist = formatear_historial(history or [])
    prompt = (
        "Eres un asistente de BI SQL para Aduanas de Chile (PostgreSQL).\n"
        f"{SCHEMA_CONTEXT}\n"
        "Genera SOLO un JSON válido con las claves:\n"
        '{"sql": "SELECT ...", "origin": "explicación breve de tabla/vista y fórmula usada"}\n'
        "Reglas estrictas:\n"
        "- Usa exclusivamente SELECT o WITH (sin punto y coma al final) y máximo 20 filas.\n"
        "- Los valores de texto en columnas como nombre_pais, nombre_aduana, tipo_flujo ('EXPORTACION'/'IMPORTACION'), nombre_via_transporte están en MAYÚSCULAS y SIN TILDES (ej. 'CHINA', 'BRASIL', 'VALPARAISO', 'MEXICO', 'PERU', 'BELGICA', 'MARITIMA', 'AEREA'; excepto 'ESPAÑA' que conserva la Ñ). Usa siempre MAYÚSCULAS SIN TILDES.\n"
        "- Las columnas booleanas (`alerta_cuello_botella`, `alerta_sobreexposicion`, `cumple_meta`, `es_atipico`, `aduana_estimada`, `montos_estimados`, `peso_estimado`) son tipo `BOOLEAN` en PostgreSQL: compáralas SIEMPRE con `TRUE` o `FALSE` (ej. `alerta_cuello_botella = TRUE`), nunca con `'SI'` ni `'NO'`.\n"
        "- REGLA CRÍTICA DE FLUJOS: En `bi.v_dar_analysis_operaciones`, usa SIEMPRE `SUM(exportaciones_fob_usd)` para exportaciones FOB, `SUM(importaciones_cif_usd)` para importaciones CIF y `SUM(intercambio_comercial_usd)` para intercambio total. Si consultas `bi.v_dar_reporting_detalle`, filtra `tipo_flujo = 'EXPORTACION'` o `'IMPORTACION'` (nunca sumes `monto_fob_usd` ni `monto_cif_usd` mezclando ambos flujos).\n"
        "- Para valor por tonelada (USD/Ton) agregado usa SIEMPRE `ROUND(SUM(monto_fob_usd) / NULLIF(SUM(toneladas_totales), 0), 2)`.\n"
        "- Para cruces por mes, país, aduana, flujo o totales nacionales mensuales usa `bi.v_dar_analysis_operaciones` con `GROUP BY` (NO uses filas sin agrupar de `mart.kpi_01` para totales país porque `mart.kpi_01` está desglosado por aduana y mes).\n"
        "- Para los 5 KPIs agregados oficiales usa `mart.kpi_01_balanza_comercial_aduana`..`kpi_05` o `bi.v_dar_kpis_fichas`.\n"
        "- Si la pregunta hace referencia al contexto previo ('eso', 'esos meses', 'esa aduana', 'el primero', 'contraste', etc.), conserva o profundiza los filtros/entidades del contexto reciente.\n"
        f"{ctx_hist}"
        f"{correccion}"
        f"Pregunta actual del usuario: {pregunta}"
    )
    data, model_used = _llamar_gemini(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json", "temperature": 0.0},
        },
        api_key,
        models_override=models_override,
    )
    if not data:
        return None
    try:
        txt = data["candidates"][0]["content"]["parts"][0]["text"]
        parsed = json.loads(txt)
        if "sql" in parsed:
            parsed["model"] = model_used
            return parsed
    except Exception as exc:
        logger.warning(f"Error parseando respuesta SQL de Gemini: {exc}")
    return None


def redactar_con_gemini(pregunta: str, origin: str, columns: list, rows: list, history: list = None, total_dw: int = 0):
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    if not api_key or total_dw == 0:
        return None
    if rows:
        datos_texto = json.dumps({"columns": columns, "rows": rows[:15]}, ensure_ascii=False)
    else:
        datos_texto = (
            f"0 filas (ningún registro cumplió la condición del filtro sobre un total de {total_dw:,} operaciones reales en el DW). "
            "Explica con exactitud que el resultado verificado es 0 / ninguno sin inventar cifras."
        )
    ctx_hist = formatear_historial(history or [])
    prompt = (
        "Responde en español de forma clara, precisa y profesional en 2 a 4 oraciones completas usando "
        "EXCLUSIVAMENTE los datos reales de la consulta PostgreSQL entregada. No inventes cifras.\n"
        f"{ctx_hist}"
        f"Pregunta actual: {pregunta}\n"
        f"Origen de los datos: {origin}\n"
        f"Datos devueltos por PostgreSQL: {datos_texto}"
    )
    data, _ = _llamar_gemini(
        {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.1, "maxOutputTokens": 2048},
        },
        api_key,
    )
    if data:
        try:
            txt = data["candidates"][0]["content"]["parts"][0]["text"].strip()
            if len(txt) >= 20:
                return txt
        except Exception:
            pass
    return None


def router_nl_to_sql_local(pregunta: str):
    q = normalizar_texto(pregunta)

    # 1. KPI 02: Costo logístico / flete / seguro / CIF / 9%
    if any(k in q for k in ["logistico", "flete", "seguro", "9%", "9.00", "kpi 2", "kpi 02", "via", "maritima", "terrestre"]):
        sql = """
SELECT
    nombre_via_transporte AS via_transporte,
    nombre_aduana AS aduana,
    ROUND(monto_flete_usd, 2) AS flete_usd,
    ROUND(monto_seguro_usd, 2) AS seguro_usd,
    ROUND(costo_logistico_usd, 2) AS costo_logistico_usd,
    ROUND(monto_cif_usd, 2) AS cif_usd,
    pct_costo_logistico AS incidencia_pct,
    cumple_meta
FROM mart.kpi_02_incidencia_costo_logistico
ORDER BY monto_cif_usd DESC
        """.strip()
        origin = (
            "Tabla `mart.kpi_02_incidencia_costo_logistico` alimentada desde `dw.fact_comercio_exterior` "
            "(Fórmula: ((Flete + Seguro) / CIF) * 100). En importaciones DIN sin desglose de flete en origen "
            "se aplica estándar CEPAL/ONU (8% flete + 1% seguro = 9,00%) marcado con `montos_estimados = TRUE`."
        )
        return "kpi02", sql, origin

    # 2. KPI 03: Concentración de carga / toneladas / cuello de botella / Talcahuano / puerto
    if any(k in q for k in ["concentracion", "cuello de botella", "tonelada", "carga", "kpi 3", "kpi 03", "40%"]):
        if not any(k in q for k in ["china", "estados unidos", "eeuu", "valor agregado", "densidad", "804", "2236", "1200", "kpi 4", "kpi 04"]):
            sql = """
SELECT
    codigo_aduana,
    nombre_aduana,
    ROUND(toneladas_aduana, 2) AS toneladas_aduana,
    ROUND(toneladas_nacionales, 2) AS toneladas_nacionales,
    pct_concentracion,
    alerta_cuello_botella
FROM mart.kpi_03_concentracion_carga_aduanera
ORDER BY toneladas_aduana DESC
LIMIT 12
            """.strip()
            origin = (
                "Tabla `mart.kpi_03_concentracion_carga_aduanera` (Fórmula: (Toneladas Aduana / Toneladas Nacionales) * 100). "
                "Excluye `codigo_aduana = 0` del ranking físico para no distorsionar los puertos reales; umbral de alerta > 40%."
            )
            return "kpi03", sql, origin

    # 3. KPI 04: Valor agregado / densidad / USD por tonelada / China vs EEUU
    if any(
        k in q
        for k in [
            "valor agregado",
            "valor por tonelada",
            "por tonelada",
            "densidad",
            "usd/t",
            "usd/ton",
            "1200",
            "1.200",
            "804",
            "2236",
            "943",
            "2108",
            "kpi 4",
            "kpi 04",
            "commodity",
            "prochile",
        ]
    ) or (
        any(k in q for k in ["china", "estados unidos", "eeuu"])
        and not any(k in q for k in ["socio", "participacion", "sobreexposicion", "dependencia", "35%", "kpi 5", "kpi 05"])
    ):
        sql = """
SELECT
    nombre_pais AS pais_socio,
    ROUND(monto_fob_total_usd, 2) AS exportacion_fob_usd,
    ROUND(toneladas_totales, 2) AS toneladas,
    valor_usd_por_tonelada AS usd_por_tonelada,
    cumple_meta AS cumple_meta_1200
FROM mart.kpi_04_valor_agregado_tonelada
WHERE tipo_flujo = 'EXPORTACION'
ORDER BY monto_fob_total_usd DESC
LIMIT 12
        """.strip()
        origin = (
            "Tabla `mart.kpi_04_valor_agregado_tonelada` filtrada por `tipo_flujo = 'EXPORTACION'` "
            "(Fórmula: Monto FOB USD / Toneladas Totales; Meta >= 1.200 USD/Ton para distinguir manufacturas de commodities)."
        )
        return "kpi04", sql, origin

    # 4. KPI 05: Socios comerciales / participación / sobreexposición / 35%
    if any(k in q for k in ["socio", "participacion", "sobreexposicion", "dependencia", "35%", "kpi 5", "kpi 05", "pais"]):
        sql = """
SELECT
    nombre_pais AS socio_comercial,
    ROUND(exportaciones_fob_usd, 2) AS export_fob_usd,
    ROUND(importaciones_cif_usd, 2) AS import_cif_usd,
    ROUND(intercambio_total_usd, 2) AS intercambio_total_usd,
    pct_participacion,
    alerta_sobreexposicion,
    cumple_meta
FROM mart.kpi_05_participacion_socios_comerciales
ORDER BY intercambio_total_usd DESC
LIMIT 12
        """.strip()
        origin = (
            "Tabla `mart.kpi_05_participacion_socios_comerciales` "
            "(Fórmula: ((FOB Export + CIF Import País) / Intercambio Total Nacional) * 100; Alerta si > 35%)."
        )
        return "kpi05", sql, origin

    # 5. KPI 01: Balanza comercial / superávit / déficit / cobertura / aduanas
    if any(k in q for k in ["balanza", "cobertura", "superavit", "deficit", "aduana", "kpi 1", "kpi 01", "talcahuano", "san antonio", "valparaiso"]):
        sql = """
SELECT
    codigo_aduana,
    nombre_aduana,
    zona_geografica,
    ROUND(exportaciones_fob_usd, 2) AS export_fob_usd,
    ROUND(importaciones_cif_usd, 2) AS import_cif_usd,
    ROUND(saldo_comercial_usd, 2) AS saldo_comercial_usd,
    tasa_cobertura_pct,
    estado_balanza,
    estado_meta
FROM bi.v_dar_kpi01_aduana_resumen
ORDER BY exportaciones_fob_usd DESC, importaciones_cif_usd DESC
        """.strip()
        origin = (
            "Vista `bi.v_dar_kpi01_aduana_resumen` sobre `mart.kpi_01_balanza_comercial_aduana` y `dw.dim_aduana` "
            "(Fórmula: Saldo = FOB - CIF | Cobertura = (FOB / CIF) * 100; devuelve NULL si CIF = 0)."
        )
        return "kpi01", sql, origin

    # 6. Gobernanza, banderas booleanas, atípicos y estimaciones
    if any(k in q for k in ["atipico", "outlier", "bandera", "estimad", "sin informacion", "calidad", "nulos"]):
        sql = """
SELECT
    tipo_flujo,
    COUNT(*) AS operaciones_totales,
    COUNT(*) FILTER (WHERE es_atipico) AS operaciones_atipicas,
    COUNT(*) FILTER (WHERE aduana_estimada) AS aduana_estimada,
    COUNT(*) FILTER (WHERE montos_estimados) AS montos_estimados_cepal,
    COUNT(*) FILTER (WHERE peso_estimado) AS peso_estimado
FROM dw.fact_comercio_exterior
GROUP BY tipo_flujo
ORDER BY tipo_flujo
        """.strip()
        origin = (
            "Tabla de hechos `dw.fact_comercio_exterior` evaluando las 4 banderas booleanas de auditoría "
            "generadas en `src/transform.py`: `es_atipico`, `aduana_estimada`, `montos_estimados` y `peso_estimado`."
        )
        return "flags", sql, origin

    # 7. Auditoría ETL / Airflow / Corridas
    if any(k in q for k in ["auditoria", "etl", "airflow", "dag", "corrida", "falla", "ejecucion"]):
        sql = """
SELECT
    id_audit,
    dag_id,
    fuente,
    duracion_seg,
    filas_leidas,
    filas_cargadas,
    porcentaje_nulos,
    estado
FROM bi.v_dar_auditoria_etl
LIMIT 10
        """.strip()
        origin = "Vista `bi.v_dar_auditoria_etl` conectada directamente a `public.etl_audit`."
        return "audit", sql, origin

    # 8. Evolución mensual 2026
    if any(k in q for k in ["mes", "mensual", "evolucion", "tendencia", "enero", "febrero", "marzo", "tiempo"]):
        sql = """
SELECT
    anio,
    mes,
    nombre_mes,
    SUM(cantidad_operaciones) AS operaciones,
    ROUND(SUM(exportaciones_fob_usd), 2) AS export_fob_usd,
    ROUND(SUM(importaciones_cif_usd), 2) AS import_cif_usd,
    ROUND(SUM(exportaciones_fob_usd) - SUM(importaciones_cif_usd), 2) AS saldo_comercial_usd,
    ROUND(SUM(toneladas_totales), 2) AS toneladas
FROM bi.v_dar_analysis_operaciones
GROUP BY anio, mes, nombre_mes
ORDER BY anio, mes
        """.strip()
        origin = "Vista analítica `bi.v_dar_analysis_operaciones` agrupada por `dw.dim_tiempo` con flujos FOB y CIF aislados."
        return "monthly", sql, origin

    # 9. Fichas / metas / usuarios / decisiones
    if any(k in q for k in ["ficha", "usuario", "decision", "meta", "formula", "objetivo", "kpi"]):
        sql = """
SELECT
    codigo_kpi,
    nombre_kpi,
    valor_actual,
    estado_meta,
    usuario_responsable,
    decision_apoyada,
    formula
FROM bi.v_dar_kpis_fichas
ORDER BY codigo_kpi
        """.strip()
        origin = "Vista `bi.v_dar_kpis_fichas` consolidando metadatos de pauta y resultados vivos de `mart.kpi_01` a `kpi_05`."
        return "fichas", sql, origin

    # 10. Resumen ejecutivo general por defecto
    sql = """
SELECT
    total_operaciones,
    ROUND(total_fob_usd, 2) AS total_fob_usd,
    ROUND(total_cif_usd, 2) AS total_cif_usd,
    ROUND(saldo_comercial_usd, 2) AS saldo_comercial_usd,
    estado_balanza_nacional,
    tasa_cobertura_global_pct,
    total_toneladas,
    incidencia_logistica_promedio_pct,
    max_concentracion_aduana_pct,
    max_participacion_socio_pct
FROM bi.v_dar_dashboard_ejecutivo
    """.strip()
    origin = "Vista ejecutiva `bi.v_dar_dashboard_ejecutivo` sobre `dw.fact_comercio_exterior` y `mart.kpi_01`..`kpi_05`."
    return "resumen", sql, origin


def redactar_respuesta_determinista(intent: str, columns: list, rows: list) -> str:
    if not rows:
        try:
            _, cnt_rows, _, _ = ejecutar_consulta_segura("SELECT COUNT(*) FROM dw.fact_comercio_exterior")
            total_dw = int(cnt_rows[0][0]) if cnt_rows else 0
        except Exception:
            total_dw = 0
        if total_dw == 0:
            return (
                "Actualmente no existen registros cargados en el Data Warehouse (0 filas). "
                "Esto confirma que las vistas parten vacías previo al ETL; ejecute los DAGs en Apache Airflow "
                "para poblar los indicadores y vuelva a consultar."
            )
        return (
            f"La consulta se ejecutó correctamente sobre PostgreSQL ({total_dw:,} operaciones en DW), "
            "pero ningún registro cumplió con las condiciones exactas del filtro (0 coincidencias)."
        )

    if intent == "kpi01":
        reales = [r for r in rows if r[0] > 0]
        top = reales[0] if reales else rows[0]
        cent = next((r for r in rows if r[0] == 0), None)
        msg = (
            f"Se analizaron {len(rows)} agrupaciones aduaneras. El nodo físico con mayor exportación es "
            f"{top[1]} (código {top[0]}) con USD {top[3]:,.2f} FOB y saldo {top[7]}."
        )
        if cent:
            msg += (
                f" Las importaciones sin aduana desagregada en la API DIN se consolidan en código 0 con "
                f"USD {cent[4]:,.2f} CIF para preservar integridad contable sin inventar puertos."
            )
        return msg

    if intent == "kpi02":
        vias = ", ".join(f"{r[0]} ({r[6]}%)" for r in rows)
        cumplen = all(bool(r[7]) for r in rows)
        return (
            f"La incidencia del costo logístico sobre valor CIF registrada en el Data Mart es: {vias}. "
            f"Todas las vías {'cumplen' if cumplen else 'presentan desviaciones respecto a'} la meta normativa "
            f"(Marítima <= 10%, Otros <= 15%)."
        )

    if intent == "kpi03":
        top = rows[0]
        alertas = sum(1 for r in rows if r[5])
        return (
            f"La aduana física con mayor concentración de carga es {top[1]} con {top[2]:,.2f} toneladas "
            f"({top[4]}% del total nacional de {top[3]:,.2f} toneladas). "
            f"Se registran {alertas} alertas de cuello de botella (> 40%)."
        )

    if intent == "kpi04":
        top = rows[0]
        china = next((r for r in rows if "CHINA" in str(r[0]).upper()), None)
        eeuu = next((r for r in rows if "ESTADOS UNIDOS" in str(r[0]).upper()), None)
        cumplen = sum(1 for r in rows if r[4])
        msg = (
            f"De los {len(rows)} principales destinos mostrados, {cumplen} superan la meta de 1.200 USD/Ton. "
            f"El mayor monto exportado corresponde a {top[0]} con USD {top[1]:,.2f} ({top[3]:,.2f} USD/Ton)."
        )
        if china and eeuu:
            msg += (
                f" Contraste clave: China registra {china[3]:,.2f} USD/Ton (commodities) frente a "
                f"Estados Unidos con {eeuu[3]:,.2f} USD/Ton (mayor valor agregado)."
            )
        return msg

    if intent == "kpi05":
        top = rows[0]
        alertas = sum(1 for r in rows if r[5])
        return (
            f"El principal socio comercial es {top[0]} con USD {top[3]:,.2f} de intercambio total "
            f"({top[4]}% de participación nacional). Existen {alertas} alertas de sobreexposición (> 35%), "
            "demostrando una canasta comercial diversificada."
        )

    if intent == "flags":
        partes = [
            f"{r[0]}: {r[1]} ops ({r[2]} atípicas, {r[3]} aduana estimada, {r[4]} montos CEPAL, {r[5]} peso estimado)"
            for r in rows
        ]
        return "Resumen real de banderas de auditoría en PostgreSQL: " + " | ".join(partes) + "."

    if intent == "audit":
        ultima = rows[0]
        return (
            f"Se registran {len(rows)} ejecuciones recientes en auditoría. La última corresponde a "
            f"{ultima[1]} ({ultima[2]}) con estado {ultima[7]}, {ultima[3]}s de duración, "
            f"{ultima[4]} filas leídas y {ultima[5]} cargadas ({ultima[6]}% nulos)."
        )

    if intent == "monthly":
        return (
            f"La serie temporal cubre {len(rows)} meses del año {rows[0][0]} (mes {rows[0][1]} a mes {rows[-1][1]}). "
            f"En el primer mes se exportaron USD {rows[0][4]:,.2f} FOB y en el último mes de la muestra USD {rows[-1][4]:,.2f} FOB."
        )

    if intent == "fichas":
        return (
            f"Se consultaron las fichas vivas de los {len(rows)} KPIs del Data Mart, incluyendo "
            "valor actual calculado, estado de meta, usuario responsable y decisión asociada."
        )

    r = rows[0]
    if intent == "resumen" and len(r) >= 10:
        return (
            f"Resumen ejecutivo en vivo: {r[0]:,} operaciones cargadas, Exportaciones FOB USD {r[1]:,.2f}, "
            f"Importaciones CIF USD {r[2]:,.2f}, Saldo {r[4]} de USD {r[3]:,.2f} (Cobertura {r[5]}%) "
            f"y {r[6]:,.2f} toneladas movilizadas."
        )

    return f"Consulta ejecutada correctamente sobre PostgreSQL con {len(rows)} fila(s) devueltas."


def procesar_pregunta(pregunta: str, history: list = None):
    if not pregunta or not pregunta.strip():
        return {
            "error": "Escriba una pregunta sobre los indicadores, aduanas, socios o calidad de datos."
        }, 400

    history = history[-3:] if isinstance(history, list) else []

    if SENSITIVE_PROMPT_PATTERN.search(pregunta):
        return {
            "answer": (
                "Solicitud bloqueada por política de seguridad: el agente opera en modo solo lectura "
                "sobre indicadores de negocio y nunca expone credenciales, contraseñas, llaves Fernet ni variables .env."
            ),
            "origin": "Guardrail de seguridad del Agente BI",
            "sql": "-- Consulta bloqueada por política de no exposición de información sensible",
            "columns": [],
            "rows": [],
            "mode": "Protección de Seguridad Activa",
        }, 200

    try:
        _, cnt_rows, _, modo_cnt = ejecutar_consulta_segura("SELECT COUNT(*) FROM dw.fact_comercio_exterior")
        total_dw = int(cnt_rows[0][0]) if cnt_rows else 0
    except Exception:
        total_dw = 0
        modo_cnt = "bi_reader (solo lectura)"

    if total_dw == 0:
        intent_empty, sql_empty, origin_empty = router_nl_to_sql_local(pregunta)
        return {
            "answer": (
                "Actualmente no existen registros cargados en el Data Warehouse (0 filas). "
                "Esto confirma que las vistas parten vacías previo al ETL; ejecute los DAGs en Apache Airflow "
                "para poblar los indicadores y vuelva a consultar."
            ),
            "origin": f"{origin_empty} | Conexión: {modo_cnt}",
            "sql": sql_empty,
            "columns": [],
            "rows": [],
            "mode": "Motor NL-to-SQL Verificable + PostgreSQL en vivo (BD vacía)",
        }, 200

    gemini_plan = consultar_gemini_sql(pregunta, history=history)
    used_gemini = False
    if gemini_plan:
        try:
            columns, rows, sql_exec, modo_conn = ejecutar_consulta_segura(gemini_plan["sql"])
            # Si devolvió 0 filas por una tilde accidental (ej. 'VALPARAÍSO' vs 'VALPARAISO'), limpiar tildes agudas y reintentar
            if not rows and re.search(r"'[^']*[ÁÉÍÓÚáéíóú][^']*'", sql_exec):
                trans = str.maketrans("ÁÉÍÓÚáéíóú", "AEIOUaeiou")
                sql_sin_tildes = re.sub(r"'[^']*'", lambda m: m.group(0).translate(trans), sql_exec)
                if sql_sin_tildes != sql_exec:
                    cols2, rows2, sql2, modo2 = ejecutar_consulta_segura(sql_sin_tildes)
                    if rows2:
                        columns, rows, sql_exec, modo_conn = cols2, rows2, sql2, modo2
            origin = gemini_plan.get("origin", "Consulta generada sobre PostgreSQL (aduanas_dw)")
            answer = redactar_con_gemini(pregunta, origin, columns, rows, history=history, total_dw=total_dw)
            if not answer:
                answer = redactar_respuesta_determinista("generic", columns, rows)
            used_gemini = True
            return {
                "answer": answer,
                "origin": f"{origin} | Conexión: {modo_conn}",
                "sql": sql_exec,
                "columns": columns,
                "rows": rows,
                "mode": "Gemini + PostgreSQL en vivo",
            }, 200
        except Exception as exc:
            logger.warning(f"Primer intento SQL Gemini falló ({exc}); reintentando autocorrección con gemini-3.5-flash...")
            retry_plan = consultar_gemini_sql(
                pregunta,
                history=history,
                error_previo=f"SQL: {gemini_plan.get('sql')} | Error: {exc}",
                models_override=["gemini-3.5-flash", "gemini-flash-latest"],
            )
            if retry_plan:
                try:
                    columns, rows, sql_exec, modo_conn = ejecutar_consulta_segura(retry_plan["sql"])
                    origin = retry_plan.get("origin", "Consulta corregida sobre PostgreSQL (aduanas_dw)")
                    answer = redactar_con_gemini(pregunta, origin, columns, rows, history=history, total_dw=total_dw) or redactar_respuesta_determinista("generic", columns, rows)
                    return {
                        "answer": answer,
                        "origin": f"{origin} | Conexión: {modo_conn}",
                        "sql": sql_exec,
                        "columns": columns,
                        "rows": rows,
                        "mode": "Gemini + PostgreSQL en vivo",
                    }, 200
                except Exception as exc2:
                    logger.warning(f"Reintento Gemini falló ({exc2}); usando router local.")

    # Si cayó al motor local en una pregunta de seguimiento ambigua, combinar contexto previo para enrutar
    pregunta_enrutado = pregunta
    if history and len(pregunta.strip()) < 90:
        pregunta_enrutado = f"{history[-1].get('question', '')} {pregunta}"
    intent, sql_local, origin_local = router_nl_to_sql_local(pregunta_enrutado)
    columns, rows, sql_exec, modo_conn = ejecutar_consulta_segura(sql_local)
    answer = redactar_respuesta_determinista(intent, columns, rows)
    return {
        "answer": answer,
        "origin": f"{origin_local} | Conexión: {modo_conn}",
        "sql": sql_exec,
        "columns": columns,
        "rows": rows,
        "mode": "Motor NL-to-SQL Verificable + PostgreSQL en vivo" if not used_gemini else "Gemini + PostgreSQL",
    }, 200


HTML_PAGE = r"""<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>Agente Conversacional BI · Aduanas de Chile (E3)</title>
<style>
  :root {
    --bg: #0b1120; --card: #111827; --border: #1e293b;
    --accent: #38bdf8; --green: #10b981; --text: #f1f5f9; --muted: #94a3b8;
  }
  body { margin: 0; font-family: 'Segoe UI', system-ui, sans-serif; background: var(--bg); color: var(--text); }
  .wrap { max-width: 1080px; margin: 0 auto; padding: 28px 20px 60px; }
  .header { display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; border-bottom: 1px solid var(--border); padding-bottom: 18px; margin-bottom: 22px; }
  h1 { margin: 0; font-size: 1.5rem; }
  .sub { color: var(--muted); font-size: 0.92rem; margin-top: 4px; }
  .badge { background: rgba(16,185,129,.15); color: var(--green); border: 1px solid rgba(16,185,129,.4); padding: 6px 12px; border-radius: 999px; font-size: 0.82rem; font-weight: 600; }
  .chips { display: flex; flex-wrap: wrap; gap: 8px; margin-bottom: 18px; }
  .chip { background: #172033; border: 1px solid #293548; color: #cbd5e1; padding: 8px 12px; border-radius: 8px; cursor: pointer; font-size: 0.84rem; transition: .15s; text-align: left; }
  .chip:hover { border-color: var(--accent); color: #fff; background: #1e293b; }
  .search-box { display: flex; gap: 10px; margin-bottom: 24px; }
  input[type=text] { flex: 1; padding: 13px 16px; border-radius: 10px; border: 1px solid #334155; background: #0f172a; color: #fff; font-size: 1rem; outline: none; }
  input[type=text]:focus { border-color: var(--accent); }
  button.ask { background: #0284c7; color: #fff; border: none; padding: 0 22px; border-radius: 10px; font-weight: 600; font-size: 0.95rem; cursor: pointer; }
  button.ask:hover { background: #0369a1; }
  button.ask:disabled { opacity: 0.6; cursor: wait; }
  button.secondary { background: #1e293b; color: #cbd5e1; border: 1px solid #334155; padding: 0 16px; border-radius: 10px; font-weight: 600; font-size: 0.88rem; cursor: pointer; }
  button.secondary:hover { border-color: var(--accent); color: #fff; }
  .panel { background: var(--card); border: 1px solid var(--border); border-radius: 12px; padding: 20px; margin-bottom: 16px; }
  .panel-head { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
  .label { font-size: 0.78rem; text-transform: uppercase; letter-spacing: .06em; color: var(--accent); font-weight: 700; margin-bottom: 6px; }
  .answer { font-size: 1.06rem; line-height: 1.55; }
  .origin { font-size: 0.9rem; color: #cbd5e1; line-height: 1.45; }
  pre { background: #020617; border: 1px solid #1e293b; padding: 14px; border-radius: 8px; overflow-x: auto; color: #7dd3fc; font-size: 0.85rem; margin: 0; }
  .table-wrap { overflow-x: auto; }
  table { width: 100%; border-collapse: collapse; font-size: 0.86rem; }
  th, td { padding: 9px 10px; border-bottom: 1px solid #1e293b; text-align: left; white-space: nowrap; }
  th { color: #94a3b8; font-weight: 600; background: #0f172a; }
  .nav { margin-top: 8px; font-size: 0.85rem; color: var(--muted); }
  .nav a { color: var(--accent); text-decoration: none; }
  .mem-pill { background: rgba(56,189,248,.12); color: var(--accent); border: 1px solid rgba(56,189,248,.35); padding: 4px 10px; border-radius: 999px; font-size: 0.78rem; font-weight: 600; }
  .hist-item { border-left: 3px solid #334155; padding: 6px 12px; margin-bottom: 8px; font-size: 0.86rem; color: #cbd5e1; }
  .hist-q { color: #7dd3fc; font-weight: 600; }
</style>
</head>
<body>
<div class="wrap">
  <div class="header">
    <div>
      <h1>Agente Conversacional BI · Aduanas de Chile</h1>
      <div class="sub">Consultas en lenguaje natural conectadas en vivo a PostgreSQL (<code>aduanas_dw</code>) · Modo Solo Lectura</div>
      <div class="nav">Volver a <a href="http://localhost:3000/dashboard/5" target="_blank">Metabase BI (DAR)</a> · <a href="http://localhost:8080" target="_blank">Apache Airflow</a></div>
    </div>
    <div style="display:flex; gap:8px; align-items:center;">
      <span id="memBadge" class="mem-pill">Memoria: 0/3 turnos</span>
      <div id="statusBadge" class="badge">Conectando a PostgreSQL...</div>
    </div>
  </div>

  <div class="chips">
    <button class="chip" onclick="usarPregunta(this.innerText)">¿Cuál es la balanza comercial por aduana y qué puerto lidera?</button>
    <button class="chip" onclick="usarPregunta(this.innerText)">¿Por qué la incidencia logística es 9% y cumple la meta?</button>
    <button class="chip" onclick="usarPregunta(this.innerText)">¿Qué aduana concentra más carga y hay riesgo de cuello de botella?</button>
    <button class="chip" onclick="usarPregunta(this.innerText)">Compara el valor por tonelada exportada entre China y Estados Unidos</button>
    <button class="chip" onclick="usarPregunta(this.innerText)">¿Cuál es nuestro principal socio comercial y hay sobreexposición?</button>
    <button class="chip" onclick="usarPregunta(this.innerText)">¿Cuántos registros atípicos y aduanas estimadas hay en la base?</button>
  </div>

  <div class="search-box">
    <input id="qInput" type="text" placeholder="Escribe una pregunta o seguimiento (ej. '¿y qué aduana explica ese superávit?')..." onkeydown="if(event.key==='Enter') enviarPregunta()" />
    <button id="askBtn" class="ask" onclick="enviarPregunta()">Consultar DW</button>
    <button class="secondary" onclick="nuevaConversacion()" title="Limpia el contexto de memoria para ahorrar tokens">Nueva conversación</button>
  </div>

  <div id="historyBox" class="panel" style="display:none;">
    <div class="label">Contexto Activo de Conversación (Últimos 3 turnos)</div>
    <div id="historyList"></div>
  </div>

  <div id="resultArea" style="display:none;">
    <div class="panel">
      <div class="label" id="modeLabel">Respuesta Verificable</div>
      <div class="answer" id="answerText"></div>
    </div>
    <div class="panel">
      <div class="label">Origen y Trazabilidad de los Datos</div>
      <div class="origin" id="originText"></div>
    </div>
    <div class="panel">
      <div class="label">Consulta SQL Ejecutada (Solo Lectura)</div>
      <pre id="sqlText"></pre>
    </div>
    <div class="panel">
      <div class="panel-head">
        <div class="label" style="margin:0;">Evidencia Tabular Directa desde PostgreSQL</div>
        <button class="secondary" style="padding:4px 10px; font-size:0.78rem;" onclick="descargarCsv()">Descargar CSV</button>
      </div>
      <div class="table-wrap" id="tableArea"></div>
    </div>
  </div>
</div>

<script>
let sessionHistory = [];
let lastTable = { columns: [], rows: [] };

async function cargarEstado() {
  const el = document.getElementById('statusBadge');
  try {
    const r = await fetch('/api/health');
    const d = await r.json();
    if (d.ok) {
      el.innerText = `PostgreSQL en vivo · ${d.fact_count} hechos cargados`;
    } else {
      el.innerText = 'Sin conexión BD';
    }
  } catch (e) {
    el.innerText = 'Sin conexión BD';
  }
}

function escapeHtml(txt) {
  return String(txt ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

function renderHistorial() {
  document.getElementById('memBadge').innerText = `Memoria: ${sessionHistory.length}/3 turnos`;
  const box = document.getElementById('historyBox');
  const list = document.getElementById('historyList');
  if (sessionHistory.length === 0) {
    box.style.display = 'none';
    list.innerHTML = '';
    return;
  }
  box.style.display = 'block';
  list.innerHTML = sessionHistory.map((h, i) =>
    `<div class="hist-item"><span class="hist-q">T${i+1}: ${escapeHtml(h.question)}</span><br/><span>${escapeHtml(h.answer)}</span></div>`
  ).join('');
}

function nuevaConversacion() {
  sessionHistory = [];
  lastTable = { columns: [], rows: [] };
  document.getElementById('resultArea').style.display = 'none';
  document.getElementById('qInput').value = '';
  renderHistorial();
}

function usarPregunta(txt) {
  document.getElementById('qInput').value = txt;
  enviarPregunta();
}

function formatearCelda(v) {
  if (v === null || v === undefined) return 'NULL';
  if (typeof v === 'number') {
    return Number.isInteger(v) ? v.toLocaleString('es-CL') : v.toLocaleString('es-CL', {maximumFractionDigits: 2});
  }
  return v;
}

function descargarCsv() {
  if (!lastTable.columns.length) return;
  const lines = [lastTable.columns.join(',')];
  for (const r of lastTable.rows) {
    lines.push(r.map(v => `"${String(v ?? '').replace(/"/g, '""')}"`).join(','));
  }
  const blob = new Blob([lines.join('\n')], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = 'consulta_agente_aduanas.csv';
  a.click();
  URL.revokeObjectURL(url);
}

async function enviarPregunta() {
  const q = document.getElementById('qInput').value.trim();
  if (!q) return;
  const btn = document.getElementById('askBtn');
  btn.disabled = true;
  btn.innerText = 'Consultando...';

  try {
    const r = await fetch('/api/ask', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({question: q, history: sessionHistory})
    });
    const d = await r.json();
    document.getElementById('resultArea').style.display = 'block';
    document.getElementById('modeLabel').innerText = d.mode || 'Respuesta';
    document.getElementById('answerText').innerText = d.answer || d.error || 'Sin respuesta';
    document.getElementById('originText').innerText = d.origin || '-';
    document.getElementById('sqlText').innerText = d.sql || '';

    lastTable = { columns: d.columns || [], rows: d.rows || [] };
    const tableArea = document.getElementById('tableArea');
    if (!d.rows || d.rows.length === 0) {
      tableArea.innerHTML = '<div style="color:#94a3b8;">0 filas devueltas por la consulta.</div>';
    } else {
      let html = '<table><thead><tr>' + d.columns.map(c => `<th>${escapeHtml(c)}</th>`).join('') + '</tr></thead><tbody>';
      for (const row of d.rows) {
        html += '<tr>' + row.map(v => `<td>${escapeHtml(formatearCelda(v))}</td>`).join('') + '</tr>';
      }
      html += '</tbody></table>';
      tableArea.innerHTML = html;
    }

    if (d.answer && d.mode !== 'Protección de Seguridad Activa') {
      sessionHistory.push({
        question: q,
        sql: d.sql || '',
        result_sample: (d.rows || []).slice(0, 5),
        answer: d.answer
      });
      if (sessionHistory.length > 3) sessionHistory = sessionHistory.slice(-3);
      renderHistorial();
    }
    cargarEstado();
  } finally {
    btn.disabled = false;
    btn.innerText = 'Consultar DW';
  }
}
cargarEstado();
</script>
</body>
</html>
"""


class AgentHandler(BaseHTTPRequestHandler):
    def _send_json(self, payload, status=200):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/api/health":
            try:
                _, rows, _, modo = ejecutar_consulta_segura("SELECT COUNT(*) FROM dw.fact_comercio_exterior")
                self._send_json({"ok": True, "fact_count": rows[0][0], "connection": modo})
            except Exception as exc:
                self._send_json({"ok": False, "error": str(exc)}, 500)
            return

        body = HTML_PAGE.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/api/ask":
            self._send_json({"error": "Ruta no encontrada"}, 404)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8")
            data = json.loads(raw)
            res, code = procesar_pregunta(data.get("question", ""), history=data.get("history", []))
            self._send_json(res, code)
        except Exception as exc:
            logger.exception("Error procesando pregunta en agente BI")
            self._send_json({"error": f"Error interno consultando PostgreSQL: {exc}"}, 500)

    def log_message(self, format, *args):
        logger.info("%s - %s", self.address_string(), format % args)


def main():
    port = int(os.getenv("BI_AGENT_PORT", "8501"))
    server = ThreadingHTTPServer(("0.0.0.0", port), AgentHandler)
    logger.info(f"Agente Conversacional BI escuchando en http://0.0.0.0:{port}")
    server.serve_forever()


if __name__ == "__main__":
    main()
