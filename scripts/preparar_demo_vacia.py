"""
Script de preparación para Demostración Obligatoria en Vivo (Evaluación 3).
Deja todas las vistas del BI vacías (0 filas en raw, staging, dw.fact y mart)
preservando los esquemas, dimensiones base y vistas SQL de DAR, para luego
ejecutar los DAGs de Airflow en vivo y refrescar Metabase ante la comisión.
"""

import argparse
import logging
import os
from pathlib import Path
import psycopg2

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aduanas.demo_prep")


def cargar_env_si_existe():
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


def conectar_postgres():
    cargar_env_si_existe()
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5433"))
    db = os.getenv("POSTGRES_DB", "aduanas_dw")
    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD")
    if not password:
        raise RuntimeError("POSTGRES_PASSWORD no definido en entorno o .env")
    return psycopg2.connect(host=host, port=port, dbname=db, user=user, password=password)


def vaciar_datos_para_demo(incluir_auditoria: bool = False):
    conn = conectar_postgres()
    cur = conn.cursor()
    tablas = [
        "raw.importaciones_raw",
        "raw.exportaciones_raw",
        "staging.stg_operaciones_aduanas",
        "dw.fact_comercio_exterior",
        "mart.kpi_01_balanza_comercial_aduana",
        "mart.kpi_02_incidencia_costo_logistico",
        "mart.kpi_03_concentracion_carga_aduanera",
        "mart.kpi_04_valor_agregado_tonelada",
        "mart.kpi_05_participacion_socios_comerciales",
    ]
    if incluir_auditoria:
        tablas.append("public.etl_audit")

    sql = f"TRUNCATE TABLE {', '.join(tablas)} RESTART IDENTITY CASCADE;"
    cur.execute(sql)
    conn.commit()

    # Verificar que todas las vistas DAR devuelven 0 filas limpiamente
    vistas = [
        "bi.v_dar_dashboard_ejecutivo",
        "bi.v_dar_kpis_fichas",
        "bi.v_dar_kpi01_aduana_resumen",
        "bi.v_dar_analysis_operaciones",
        "bi.v_dar_reporting_detalle",
    ]
    for v in vistas:
        cur.execute(f"SELECT COUNT(*) FROM {v};")
        cnt = cur.fetchone()[0]
        logger.info(f"Vista {v}: {cnt} filas (lista para demo en vivo).")

    cur.close()
    conn.close()
    logger.info("Base de datos vaciada limpiamente. Metabase mostrará todas las vistas vacías hasta ejecutar Airflow.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Vacía datos transaccionales/analíticos previo a la demo en vivo.")
    parser.add_argument(
        "--incluir-auditoria",
        action="store_true",
        help="También limpia la tabla public.etl_audit.",
    )
    args = parser.parse_args()
    vaciar_datos_para_demo(incluir_auditoria=args.incluir_auditoria)
