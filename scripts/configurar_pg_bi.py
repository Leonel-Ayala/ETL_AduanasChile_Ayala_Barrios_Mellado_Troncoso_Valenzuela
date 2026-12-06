"""
Configura la capa BI en PostgreSQL:
1. Ejecuta sql/03_vistas_bi_dar.sql para crear el esquema `bi` y las vistas DAR.
2. Crea o actualiza el rol de solo lectura `bi_reader` (sin credenciales hardcodeadas).
"""

import logging
import os
from pathlib import Path
import psycopg2
from psycopg2 import sql

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("aduanas.pg_bi_setup")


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


def aplicar_configuracion_bi():
    cargar_env()
    host = os.getenv("POSTGRES_HOST", "localhost")
    port = int(os.getenv("POSTGRES_PORT", "5433"))
    db = os.getenv("POSTGRES_DB", "aduanas_dw")
    user = os.getenv("POSTGRES_USER", "postgres")
    password = os.getenv("POSTGRES_PASSWORD")
    reader_user = os.getenv("BI_READER_USER", "bi_reader")
    reader_pass = os.getenv("BI_READER_PASSWORD")

    if not password:
        raise RuntimeError("POSTGRES_PASSWORD no está definido en .env")

    sql_path = Path(__file__).resolve().parent.parent / "sql" / "03_vistas_bi_dar.sql"
    sql_vistas = sql_path.read_text(encoding="utf-8")

    conn = psycopg2.connect(host=host, port=port, dbname=db, user=user, password=password)
    conn.autocommit = True
    cur = conn.cursor()

    # Asegurar que existan los esquemas y tablas base antes de crear las vistas BI
    ddl_path = Path(__file__).resolve().parent.parent / "sql" / "01_ddl_esquemas.sql"
    cur.execute(ddl_path.read_text(encoding="utf-8"))
    logger.info("Esquemas base verificados (01_ddl_esquemas.sql).")

    cur.execute(sql_vistas)
    logger.info("Vistas analíticas DAR aplicadas exitosamente (03_vistas_bi_dar.sql).")

    if reader_pass:
        cur.execute("SELECT 1 FROM pg_roles WHERE rolname = %s;", (reader_user,))
        existe = cur.fetchone() is not None
        if not existe:
            cur.execute(
                sql.SQL("CREATE ROLE {} WITH LOGIN PASSWORD %s NOSUPERUSER NOCREATEDB NOCREATEROLE;").format(
                    sql.Identifier(reader_user)
                ),
                (reader_pass,),
            )
            logger.info(f"Rol de solo lectura '{reader_user}' creado.")
        else:
            cur.execute(
                sql.SQL("ALTER ROLE {} WITH PASSWORD %s;").format(sql.Identifier(reader_user)),
                (reader_pass,),
            )
            logger.info(f"Rol de solo lectura '{reader_user}' actualizado.")

        for schema_name in ["dw", "mart", "bi"]:
            cur.execute(
                sql.SQL("GRANT USAGE ON SCHEMA {} TO {};").format(
                    sql.Identifier(schema_name), sql.Identifier(reader_user)
                )
            )
            cur.execute(
                sql.SQL("GRANT SELECT ON ALL TABLES IN SCHEMA {} TO {};").format(
                    sql.Identifier(schema_name), sql.Identifier(reader_user)
                )
            )
            cur.execute(
                sql.SQL("ALTER DEFAULT PRIVILEGES IN SCHEMA {} GRANT SELECT ON TABLES TO {};").format(
                    sql.Identifier(schema_name), sql.Identifier(reader_user)
                )
            )

        cur.execute(
            sql.SQL("GRANT SELECT ON TABLE public.etl_audit TO {};").format(sql.Identifier(reader_user))
        )
        logger.info(f"Permisos de SOLO LECTURA otorgados a '{reader_user}' en dw, mart, bi y public.etl_audit.")

    cur.close()
    conn.close()


if __name__ == "__main__":
    aplicar_configuracion_bi()
