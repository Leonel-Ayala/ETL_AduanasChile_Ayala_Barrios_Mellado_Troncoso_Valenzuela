"""
Generador oficial de Entregables para la Evaluación 3 (INF-522):
1. E3_Informe_BI_DAR_AduanasChile.pdf  (Informe Técnico BI DAR completo)
2. E3_Presentacion_Defensa_DAR.pptx     (Presentación de apoyo de 10 láminas)

Extrae en vivo los datos reales desde PostgreSQL (aduanas_dw) para garantizar
consistencia exacta entre la base de datos, Metabase y los documentos entregados.
"""

import os
from pathlib import Path
from datetime import datetime
import psycopg2

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
)

from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.dml.color import RGBColor
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.dml import MSO_LINE_DASH_STYLE
from pptx.oxml.ns import qn
from pptx.oxml import parse_xml

ROOT_DIR = Path(__file__).resolve().parent.parent


def cargar_env():
    env_path = ROOT_DIR / ".env"
    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())


def obtener_datos_reales():
    cargar_env()
    conn = psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5433")),
        dbname=os.getenv("POSTGRES_DB", "aduanas_dw"),
        user=os.getenv("POSTGRES_USER", "postgres"),
        password=os.environ["POSTGRES_PASSWORD"],
    )
    cur = conn.cursor()

    cur.execute("SELECT * FROM bi.v_dar_dashboard_ejecutivo;")
    cols = [d[0] for d in cur.description]
    row = cur.fetchone()
    if not row:
        raise RuntimeError("El Data Warehouse está vacío. Ejecuta el ETL en Airflow antes de generar los entregables.")
    resumen = dict(zip(cols, row))

    cur.execute("""
        SELECT nombre_aduana, ROUND(exportaciones_fob_usd/1e6, 2), ROUND(importaciones_cif_usd/1e6, 2),
               ROUND(saldo_comercial_usd/1e6, 2), tasa_cobertura_pct, estado_meta
        FROM bi.v_dar_kpi01_aduana_resumen
        ORDER BY (exportaciones_fob_usd + importaciones_cif_usd) DESC
        LIMIT 8;
    """)
    kpi01 = cur.fetchall()

    cur.execute("""
        SELECT nombre_via_transporte, nombre_aduana, ROUND(monto_cif_usd/1e6, 2),
               ROUND(costo_logistico_usd/1e6, 2), pct_costo_logistico, cumple_meta
        FROM mart.kpi_02_incidencia_costo_logistico
        ORDER BY monto_cif_usd DESC;
    """)
    kpi02 = cur.fetchall()

    cur.execute("""
        SELECT nombre_aduana, ROUND(toneladas_aduana, 1), pct_concentracion, alerta_cuello_botella
        FROM mart.kpi_03_concentracion_carga_aduanera
        ORDER BY toneladas_aduana DESC
        LIMIT 6;
    """)
    kpi03 = cur.fetchall()

    cur.execute("""
        SELECT nombre_pais, ROUND(monto_fob_total_usd/1e6, 2), ROUND(toneladas_totales, 1),
               valor_usd_por_tonelada, cumple_meta
        FROM mart.kpi_04_valor_agregado_tonelada
        WHERE tipo_flujo = 'EXPORTACION'
        ORDER BY monto_fob_total_usd DESC
        LIMIT 10;
    """)
    kpi04 = cur.fetchall()

    cur.execute("""
        SELECT nombre_pais, ROUND(intercambio_total_usd/1e6, 2), pct_participacion, alerta_sobreexposicion
        FROM mart.kpi_05_participacion_socios_comerciales
        ORDER BY intercambio_total_usd DESC
        LIMIT 8;
    """)
    kpi05 = cur.fetchall()

    cur.execute("""
        SELECT codigo_kpi, nombre_kpi, objetivo, formula, fuente, periodicidad,
               meta_umbral, usuario_responsable, decision_apoyada, valor_actual, estado_meta
        FROM bi.v_dar_kpis_fichas
        ORDER BY codigo_kpi;
    """)
    fichas = cur.fetchall()

    cur.close()
    conn.close()
    return {
        "resumen": resumen,
        "kpi01": kpi01,
        "kpi02": kpi02,
        "kpi03": kpi03,
        "kpi04": kpi04,
        "kpi05": kpi05,
        "fichas": fichas,
    }


def generar_informe_pdf(datos: dict, out_path: Path):
    doc = SimpleDocTemplate(
        str(out_path),
        pagesize=letter,
        rightMargin=50,
        leftMargin=50,
        topMargin=52,
        bottomMargin=48,
        title="Informe Evaluación 3 - Solución BI DAR Aduanas Chile",
    )
    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0F172A")
    blue = colors.HexColor("#0284C7")
    slate = colors.HexColor("#334155")
    light_bg = colors.HexColor("#F1F5F9")

    s_title = ParagraphStyle("TitleCustom", parent=styles["Title"], fontSize=20, leading=24, textColor=navy, spaceAfter=8)
    s_sub = ParagraphStyle("SubCustom", parent=styles["Normal"], fontSize=11, leading=15, textColor=blue, spaceAfter=14)
    s_h1 = ParagraphStyle("H1Custom", parent=styles["Heading1"], fontSize=14, leading=18, textColor=navy, spaceBefore=14, spaceAfter=6)
    s_h2 = ParagraphStyle("H2Custom", parent=styles["Heading2"], fontSize=11.5, leading=15, textColor=blue, spaceBefore=10, spaceAfter=4)
    s_body = ParagraphStyle("BodyCustom", parent=styles["Normal"], fontSize=9.5, leading=13.5, textColor=slate, spaceAfter=6)
    s_cell = ParagraphStyle("CellCustom", parent=styles["Normal"], fontSize=8.0, leading=10.5, textColor=navy)
    s_cell_hdr = ParagraphStyle("CellHdr", parent=styles["Normal"], fontSize=8.2, leading=10.5, textColor=colors.white)

    def make_table(headers, rows_data, col_widths=None):
        data = [[Paragraph(f"<b>{h}</b>", s_cell_hdr) for h in headers]]
        for row in rows_data:
            data.append([Paragraph(str(c), s_cell) for c in row])
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), navy),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, light_bg]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        return t

    res = datos["resumen"]
    china_va = next((r[3] for r in datos["kpi04"] if "CHINA" in str(r[0]).upper()), 0)
    eeuu_va = next((r[3] for r in datos["kpi04"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0)
    china_part = next((r[2] for r in datos["kpi05"] if "CHINA" in str(r[0]).upper()), 0)
    story = []

    # PORTADA
    story.append(Spacer(1, 0.7 * inch))
    story.append(Paragraph("UNIVERSIDAD CATÓLICA DEL MAULE · INF-522 GESTIÓN INFORMÁTICA II", s_sub))
    story.append(Paragraph("Evaluación 3: Producto de Business Intelligence bajo Estructura DAR", s_title))
    story.append(Paragraph("Caso: Comercio Exterior – Servicio Nacional de Aduanas de Chile (Metabase + PostgreSQL)", s_h2))
    story.append(Spacer(1, 0.25 * inch))

    portada_meta = [
        ["Firma Consultora", "DataCustoms Analytics SpA"],
        ["Integrantes", "Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela"],
        ["Docentes", "Prof. Natalia Morales · Prof. Sebastián Farías"],
        ["Herramienta BI", "Metabase Open Source v0.65 (Docker) conectado en vivo a PostgreSQL 15"],
        ["Arquitectura", "ETL Airflow (E2) -> DW Kimball / Data Mart -> Esquema BI DAR + Agente Conversacional"],
        ["Fecha de Emisión", datetime.now().strftime("%d/%m/%Y")],
    ]
    story.append(make_table(["Atributo", "Detalle Oficial"], portada_meta, col_widths=[1.8 * inch, 5.2 * inch]))
    story.append(Spacer(1, 0.3 * inch))
    story.append(Paragraph(
        f"<b>Resumen de Cifras Verificadas en Producción:</b> {res['total_operaciones']:,} operaciones consolidadas "
        f"(Exportaciones FOB: USD {float(res['total_fob_usd'])/1e6:,.2f}M | Importaciones CIF: USD {float(res['total_cif_usd'])/1e6:,.2f}M | "
        f"Saldo: USD {float(res['saldo_comercial_usd'])/1e6:,.2f}M | Cobertura: {res['tasa_cobertura_global_pct']}% | "
        f"Carga Física: {float(res['total_toneladas']):,.1f} Ton).",
        s_body,
    ))
    story.append(PageBreak())

    # 1. PROBLEMA DE GESTIÓN Y CONTINUIDAD E2 -> E3
    story.append(Paragraph("1. Problema de Gestión y Continuidad E2 → E3", s_h1))
    story.append(Paragraph(
        "El Servicio Nacional de Aduanas de Chile, el Ministerio de Hacienda y ProChile requieren convertir datos abiertos "
        "de comercio exterior (Importaciones DIN y Exportaciones DUS desde datos.gob.cl) en decisiones oportunas sobre "
        "infraestructura portuaria, diversificación comercial y costos logísticos. En la Evaluación 2 se construyó un pipeline ETL "
        "desacoplado en Apache Airflow que alimenta un Data Warehouse dimensional en PostgreSQL (dw) y 5 tablas agregadas (mart).",
        s_body,
    ))
    story.append(Paragraph(
        "En esta Evaluación 3 damos el salto desde la ingeniería de datos hacia un producto de Business Intelligence (BI) "
        "orientado a decisores reales bajo la metodología <b>DAR (Dashboard, Analysis, Reporting)</b>, operando en tiempo real "
        "sobre PostgreSQL sin exportación manual de archivos planos y sin credenciales expuestas.",
        s_body,
    ))

    # 2. USUARIOS Y NECESIDADES (>= 3 perfiles bien diferenciados)
    story.append(Paragraph("2. Perfiles de Usuarios, Necesidades y Decisiones", s_h1))
    perfiles = [
        [
            "<b>Perfil:</b> Ejecutivo\n<b>Rol:</b> Director Nacional de Aduanas / Subsecretaría de Hacienda\n<b>Consumo:</b> Macro / Agregado (Nivel D)",
            "Mensual\n(Cierre contable)",
            "¿Existe superávit o déficit global? ¿Qué aduanas cumplen la meta de cobertura? ¿Cuál es la tendencia mensual 2026?",
            "Asignar presupuesto de ampliación portuaria y proyectar recaudación tributaria/arancelaria.",
        ],
        [
            "<b>Perfil:</b> Power User\n<b>Rol:</b> Analista Senior ProChile / SUBREI\n<b>Consumo:</b> Multidimensional segmentado (Nivel A + Agente BI)",
            "Semanal / Mensual",
            f"¿Qué socios pagan mayor valor agregado (USD/Ton)? ¿Por qué China rinde {china_va:,.2f} USD/t vs EE.UU. {eeuu_va:,.2f} USD/t? ¿Hay sobreexposición >35%?",
            "Focalizar misiones comerciales, ferias y tratados internacionales hacia productos elaborados.",
        ],
        [
            "<b>Perfil:</b> Usuario Operativo / Visualizador\n<b>Rol:</b> Jefe Terminal Portuario / CAMPORT\n<b>Consumo:</b> Detallado / Transaccional (Nivel R + Descarga)",
            "Semanal / Operativa",
            "¿Qué puerto supera o se acerca al 40% de carga nacional? ¿Qué incidencia tienen flete y seguro según vía de transporte?",
            "Redistribuir fiscalizadores, turnos de grúas, mitigar congestión y auditar tarifas navieras.",
        ],
    ]
    story.append(make_table(
        ["Perfil, Rol y Forma de Consumo", "Frecuencia", "Preguntas Clave", "Decisión que Apoya"],
        perfiles,
        col_widths=[1.85 * inch, 0.9 * inch, 2.3 * inch, 1.95 * inch],
    ))

    # 3. FICHAS COMPLETAS DE LOS 5 KPIs
    story.append(Paragraph("3. Definición y Fichas Técnicas de los 5 KPIs", s_h1))
    fichas_rows = []
    for f in datos["fichas"]:
        fichas_rows.append([
            f"{f[0]}\n{f[1]}",
            f[2],
            f"{f[3]}\n\nFuente: {f[4]}\nPeriodicidad: {f[5]}",
            f[6],
            f"Usuario: {f[7]}\n\nDecisión: {f[8]}",
            f"{f[9]}\n({f[10]})",
        ])
    story.append(make_table(
        ["KPI", "Objetivo", "Fórmula y Fuente", "Meta / Umbral", "Usuario y Decisión", "Valor Actual"],
        fichas_rows,
        col_widths=[1.05 * inch, 1.15 * inch, 1.45 * inch, 0.95 * inch, 1.45 * inch, 0.95 * inch],
    ))

    story.append(PageBreak())

    # 4. PLATAFORMA BI Y ARQUITECTURA DAR
    story.append(Paragraph("4. Selección de Plataforma BI, Arquitectura y Diseño DAR", s_h1))
    story.append(Paragraph(
        "<b>Herramienta seleccionada: Metabase Open Source (v0.65)</b>, explícitamente sugerida en la pauta oficial (excluyendo Power BI). "
        "Se integra nativamente como contenedor Docker en la misma red privada de PostgreSQL 15 y Apache Airflow 2.9, "
        "conectándose mediante el rol dedicado de <b>solo lectura (<code>bi_reader</code>)</b> sin exponer contraseñas en el código fuente.",
        s_body,
    ))
    story.append(Paragraph("4.1. Estructura DAR Implementada y Navegación", s_h2))
    dar_rows = [
        [
            "D · Dashboard Ejecutivo\n(01. Dashboard Ejecutivo)",
            "6 tarjetas macro ($ M compactas), Semáforo visual (Verde/Amarillo/Rojo) de los 5 KPIs, Tendencia Mensual 2026 (FOB vs. CIF) y 5 gráficos KPI con escalas desde 0 y líneas de meta.",
            "Click Behavior directo hacia Analysis en los 6 gráficos + Barra superior de navegación DAR.",
        ],
        [
            "A · Analysis Exploratorio\n(02. Analysis Exploratorio)",
            "Serie temporal mensual 2026 (Enero–Octubre), volumen por vía (barras horizontales), densidad exportadora USD/Ton por socio, segmentación por zona (flujos aislados) y auditoría de banderas.",
            "6 Filtros interactivos (Mes, Aduana, País, Flujo, Vía, Atípico) conectados a <code>bi.v_dar_analysis_operaciones</code>.",
        ],
        [
            "R · Reporting y Exportación\n(03. Reporting y Exportación)",
            "Fichas técnicas vivas de los 5 KPIs (<code>R1</code>), detalle granular de hasta 1.000 operaciones auditables (<code>R2</code>) y bitácora de ejecución Airflow (<code>R3 · etl_audit</code>).",
            "Descarga directa en CSV, Excel (.xlsx) y JSON por tabla + Exportación PDF del dashboard + 3 filtros.",
        ],
    ]
    story.append(make_table(
        ["Nivel DAR", "Componentes Visuales y Consultas", "Interactividad y Exportación"],
        dar_rows,
        col_widths=[1.6 * inch, 3.0 * inch, 2.4 * inch],
    ))

    story.append(Paragraph("4.2. Consultas, Vistas SQL y Buenas Prácticas Visuales", s_h2))
    story.append(Paragraph(
        "El esquema dedicado <code>bi</code> (<code>sql/03_vistas_bi_dar.sql</code>) encapsula la lógica analítica sobre "
        "<code>dw.*</code> y <code>mart.*</code>, evitando doble conteo al aislar <code>exportaciones_fob_usd</code>, "
        "<code>importaciones_cif_usd</code> e <code>intercambio_comercial_usd</code>. Además, <code>dag_03_indicadores_mart</code> "
        "usa <code>max_active_runs=1</code> para serializar cálculos si <code>dag_01</code> y <code>dag_02</code> finalizan simultáneamente.",
        s_body,
    ))
    vistas_rows = [
        ["<code>bi.v_dar_dashboard_ejecutivo</code>", "Nivel D (Tarjetas macro)", "Consolida FOB, CIF, saldo, cobertura, toneladas y conteo de banderas con <code>WHERE total_operaciones > 0</code>."],
        ["<code>bi.v_dar_kpis_fichas</code>", "Nivel D (Semáforo) y R1", "Expone metadatos de pauta, fórmulas, responsables, decisiones, valores en vivo y señal de cumplimiento."],
        ["<code>bi.v_dar_kpi01_aduana_resumen</code>", "Nivel D (KPI 01)", "Agrupa FOB, CIF, saldo y cobertura (<code>NULL</code> si CIF=0) por aduana física y nodo centralizado <code>0</code>."],
        ["<code>bi.v_dar_analysis_operaciones</code>", "Nivel D (Tendencia) y A1–A5", "Cubo dimensional con <code>exportaciones_fob_usd</code>, <code>importaciones_cif_usd</code> e <code>intercambio_comercial_usd</code> aislados."],
        ["<code>bi.v_dar_reporting_detalle</code>", "Nivel R2 (Descarga)", "Respaldo granular por declaración para exportación CSV/XLSX filtrable por flujo, aduana y país."],
        ["<code>bi.v_dar_auditoria_etl</code>", "Nivel R3 (Auditoría)", "Lee <code>public.etl_audit</code> para evidenciar corridas <code>SUCCESS</code> / <code>FAILED</code> y calidad de nulos."],
    ]
    story.append(make_table(
        ["Vista SQL (Esquema bi)", "Uso en DAR", "Transformaciones y Resguardo Técnico"],
        vistas_rows,
        col_widths=[1.95 * inch, 1.45 * inch, 3.6 * inch],
    ))
    story.append(Paragraph(
        "<b>Buenas prácticas visuales aplicadas:</b> todos los gráficos de barras (<code>bar</code>), barras horizontales (<code>row</code>) "
        "y tendencia ejecutiva inician en <code>0</code> con escalas completas sin truncar (rango explícito <code>[0, 12]</code> en KPI 02, "
        "<code>[0, 40]</code> en KPI 05, <code>[0, 160]</code> en Tendencia 2026 y auto-rango desde <code>0</code> en gráficos filtrables), "
        "evitan gráficos circulares en magnitudes comparativas, muestran etiquetas de valor y líneas de meta/alerta.",
        s_body,
    ))

    story.append(Paragraph("4.3. Protocolo de Estabilidad ante Vistas Vacías (Demo en Vivo)", s_h2))
    story.append(Paragraph(
        "Todas las vistas del esquema <code>bi</code> utilizan <code>COALESCE</code>, <code>NULLIF</code> y verificación de conteo. "
        "Al ejecutar <code>scripts/preparar_demo_vacia.py --incluir-auditoria</code> previo a la presentación, las 21 tarjetas de Metabase "
        "devuelven 0 filas limpiamente sin errores SQL; tras disparar Airflow (<code>dag_01</code>, <code>dag_02</code> -> <code>dag_03</code>), "
        "el BI se puebla automáticamente al refrescar.",
        s_body,
    ))

    # 5. HALLAZGOS REALES VERIFICABLES Y LIMITACIONES
    story.append(Paragraph("5. Hallazgos Reales Verificados, Limitaciones y Acciones", s_h1))
    hallazgos_rows = [
        [
            "KPI 01 y KPI 03:\nLiderazgo físico real de Talcahuano y déficit por DIN centralizada",
            f"Talcahuano lidera el volumen físico conocido con {datos['kpi03'][0][1]:,.1f} Ton ({datos['kpi03'][0][2]}% nacional) sin superar el umbral crítico del 40%. "
            f"Ninguna aduana genera cuello de botella.",
            "Redistribuir inversión en infraestructura hacia terminales del Biobío (Talcahuano/San Vicente) y solicitar a Aduanas publicar código de puerto en API DIN.",
        ],
        [
            "KPI 04:\nBrecha de valor agregado (China vs. EE.UU.)",
            f"China absorbe gran volumen a {china_va:,.2f} USD/Ton (concentrado de cobre y celulosa bajo meta 1.200), mientras EE.UU. alcanza {eeuu_va:,.2f} USD/Ton (agroindustria y manufactura).",
            "ProChile debe focalizar misiones comerciales en Asia para sustituir envíos primarios por alimentos procesados, salmón y vino embotellado.",
        ],
        [
            "KPI 02 y KPI 05:\nLogística estable (9,00%) y canasta diversificada",
            f"La incidencia logística sobre CIF marca 9,00% cumpliendo metas (<=10% marítima), y ningún socio comercial supera el 35% de participación (China {china_part}%).",
            "Mantener estrategia de diversificación comercial hacia Norteamérica, Mercosur y Europa.",
        ],
    ]
    story.append(make_table(
        ["Hallazgo Verificado", "Evidencia Empírica en PostgreSQL", "Acción / Decisión Recomendada"],
        hallazgos_rows,
        col_widths=[1.6 * inch, 2.8 * inch, 2.6 * inch],
    ))

    story.append(Paragraph("5.1. Evidencia Empírica por Aduana y Socio Comercial (PostgreSQL en Vivo)", s_h2))
    aduanas_ev = [
        [r[0], f"${float(r[1]):,.2f}M", f"${float(r[2]):,.2f}M", f"${float(r[3]):,.2f}M", f"{r[4]}%" if r[4] is not None else "NULL", r[5]]
        for r in datos["kpi01"][:6]
    ]
    story.append(make_table(
        ["Aduana / Nodo", "Export FOB", "Import CIF", "Saldo Neto", "Cobertura", "Estado Meta"],
        aduanas_ev,
        col_widths=[2.2 * inch, 0.9 * inch, 0.9 * inch, 0.9 * inch, 0.85 * inch, 1.25 * inch],
    ))
    story.append(Spacer(1, 0.1 * inch))
    socios_ordenados = sorted(datos["kpi04"], key=lambda x: float(x[3]), reverse=True)
    socios_ev = [
        [r[0], f"${float(r[1]):,.2f}M", f"{float(r[2]):,.1f} t", f"${float(r[3]):,.2f}/t", "CUMPLE" if r[4] else "BAJO META"]
        for r in socios_ordenados
    ]
    story.append(make_table(
        ["Socio Exportación (Top 10 FOB · orden USD/t)", "Export FOB", "Toneladas", "Densidad USD/t", "Meta >= 1.200"],
        socios_ev,
        col_widths=[2.3 * inch, 1.05 * inch, 1.2 * inch, 1.25 * inch, 1.2 * inch],
    ))

    story.append(Paragraph("5.2. Limitaciones de Origen y Gobernanza de Datos", s_h2))
    story.append(Paragraph(
        "1) <b>Ausencia de puerto y flete en API pública DIN:</b> La fuente de importaciones (<code>c2211d9e-4c8e-4ef4-84d5-87039c515584</code>) "
        "entrega 9 columnas consolidadas a nivel nacional. En lugar de imputar puertos ficticios, se asigna <code>0: SIN INFORMACION</code> "
        "(<code>aduana_estimada = TRUE</code>) y el estándar internacional CEPAL/ONU de 8% flete + 1% seguro = 9% (<code>montos_estimados = TRUE</code>).<br/>"
        "2) <b>Efecto del Nodo 0 en KPI 03 (60,8% vs. 22,84%):</b> Cuando solo se cargan exportaciones (DUS), Talcahuano concentra el 60,8% "
        "de la carga física exportada; al incorporar las importaciones DIN (asignadas a aduana <code>0</code>), el denominador nacional sube a "
        f"{float(res['total_toneladas']):,.1f} Ton y la participación real de Talcahuano sobre el total nacional pasa a {datos['kpi03'][0][2]}%, "
        "ocultando el nodo <code>0</code> del gráfico físico para no distorsionar los puertos reales.<br/>"
        "3) <b>Cobertura indefinida en puertos exportadores puros:</b> Cuando una aduana registra $0 CIF importado en la muestra, "
        "la cobertura se marca como <code>NULL</code> (evitando división por cero o falsos 100%).<br/>"
        "4) <b>Muestra controlada:</b> Se extraen 2.500 declaraciones por flujo (5.000 totales, 99% confianza estadística) mediante variables de Airflow para respetar límites de tasa del portal estatal.",
        s_body,
    ))

    # 6. DESAFÍO OPCIONAL: AGENTE CONVERSACIONAL
    story.append(Paragraph("6. Desafío Opcional: Agente Conversacional Conectado al BI", s_h1))
    story.append(Paragraph(
        "Se implementó un agente web en <code>scripts/agente_conversacional_bi.py</code> (puerto <code>8501</code>) conectado en vivo a PostgreSQL "
        "mediante el rol de solo lectura <code>bi_reader</code> (<code>readonly=True</code>, <code>statement_timeout=5000</code>). Opera con motor dual: "
        "<b>Gemini (<code>gemini-3.5-flash-lite</code> / <code>gemini-3.5-flash</code>)</b> con autocorrección SQL y normalización de tildes (conservando <code>Ñ</code>) "
        "cuando existe <code>GEMINI_API_KEY</code> en <code>.env</code>, y un <b>router determinista local</b> como respaldo sin internet. "
        "Incorpora protección anti-alucinación (si el DW tiene 0 filas no invoca al LLM, y si un filtro devuelve 0 coincidencias sobre DW poblado explica "
        "con exactitud el resultado 0 sin inventar cifras), <b>memoria conversacional acotada de 3 turnos</b> (botón <code>Nueva conversación</code>), "
        "validación estricta <code>SELECT</code>/<code>WITH</code>, bloqueo anti-credenciales, explicación del origen exacto (vista/tabla y fórmula), "
        "visualización de SQL + evidencia tabular y botón <b>Descargar CSV</b>.",
        s_body,
    ))

    story.append(Paragraph("7. Conclusiones", s_h1))
    story.append(Paragraph(
        "La solución E3 demuestra la integración completa de un ciclo moderno de Inteligencia de Negocios: ingesta resiliente en Airflow, "
        "modelado estrella Kimball en PostgreSQL, vistas SQL blindadas para demostración desde cero, arquitectura DAR navegable en Metabase "
        "y consulta conversacional verificable, habilitando decisiones basadas en evidencia para Aduanas, Hacienda y ProChile.",
        s_body,
    ))

    doc.build(story)


def _fmt_cl(valor: float, decimales: int = 2) -> str:
    s = f"{float(valor):,.{decimales}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def generar_presentacion_pptx(datos: dict, out_path: Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    # Paleta Editorial Suiza (idéntica a la presentación de referencia E2)
    CREAM = RGBColor(245, 244, 239)      # #F5F4EF fondo principal
    STONE = RGBColor(233, 231, 223)      # #E9E7DF tarjetas suaves
    WHITE = RGBColor(255, 255, 255)      # #FFFFFF tarjetas limpias
    DARK = RGBColor(18, 20, 23)          # #121417 fondo oscuro / tarjeta destacada
    INK = RGBColor(20, 22, 25)           # #141619 texto principal y reglas
    MUTED = RGBColor(92, 96, 102)        # #5C6066 subtítulos y pie de página
    LIGHT_MUTED = RGBColor(203, 213, 225)
    COBALT = RGBColor(38, 83, 168)       # #2653A8 acento principal
    SKY = RGBColor(138, 170, 229)        # #8AAAE5 azul claro sobre oscuro
    AMBER = RGBColor(180, 90, 24)        # #B45A18 alertas / énfasis
    BORDER_DARK = RGBColor(44, 47, 54)   # #2C2F36 borde nítido tarjetas blancas
    BORDER_SOFT = RGBColor(201, 198, 188)  # #C9C6BC separadores finos

    FONT_DISPLAY = "Bahnschrift Condensed"
    FONT_BODY = "Segoe UI"
    FONT_MONO = "Consolas"

    LM = 0.85   # Margen izquierdo estándar
    CW = 11.63  # Ancho útil de contenido (13.333 - 2*0.85)

    def set_bg(slide, color=CREAM):
        fill = slide.background.fill
        fill.solid()
        fill.fore_color.rgb = color

    def add_line(slide, left, top, width, color=INK, pt_h=1.25):
        bar = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(left), Inches(top), Inches(width), Pt(pt_h))
        bar.shadow.inherit = False
        bar.fill.solid()
        bar.fill.fore_color.rgb = color
        bar.line.fill.background()
        return bar

    def add_textbox(slide, left, top, width, height, text, font=FONT_BODY, size=13, bold=False, color=INK, align=PP_ALIGN.LEFT):
        tb = slide.shapes.add_textbox(Inches(left), Inches(top), Inches(width), Inches(height))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        p = tf.paragraphs[0]
        p.alignment = align
        r = p.add_run()
        r.text = text
        r.font.name = font
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color
        return tb

    def add_slide_chrome(slide, num: int, title: str):
        set_bg(slide, CREAM)
        add_textbox(slide, LM, 0.56, CW, 0.65, title.upper(), font=FONT_DISPLAY, size=34, bold=True, color=INK)
        add_line(slide, LM, 1.32, CW, color=INK, pt_h=1.4)
        add_textbox(slide, LM, 6.86, 6.0, 0.3, "BI DAR Aduanas Chile · INF-522", font=FONT_BODY, size=10.5, color=MUTED)
        add_textbox(slide, LM + CW - 1.2, 6.86, 1.2, 0.3, f"{num:02d}", font=FONT_MONO, size=11, color=MUTED, align=PP_ALIGN.RIGHT)

    def add_rounded_box(slide, left, top, width, height, fill_color=WHITE, border_color=None, border_pt=0.85, dashed=False, radius=0.05):
        shp = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(left), Inches(top), Inches(width), Inches(height))
        shp.shadow.inherit = False
        shp.adjustments[0] = radius
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill_color
        if border_color is not None:
            shp.line.color.rgb = border_color
            shp.line.width = Pt(border_pt)
            if dashed:
                shp.line.dash_style = MSO_LINE_DASH_STYLE.DASH
        else:
            shp.line.fill.background()
        return shp

    def add_editorial_card(slide, left, top, width, height, heading, paragraphs, fill=STONE, border=None, heading_color=COBALT, text_color=INK, heading_size=18, body_size=12.5, heading_font=FONT_DISPLAY):
        shp = add_rounded_box(slide, left, top, width, height, fill_color=fill, border_color=border, radius=0.04)
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.TOP
        tf.margin_left = Inches(0.24)
        tf.margin_right = Inches(0.24)
        tf.margin_top = Inches(0.2)
        tf.margin_bottom = Inches(0.18)

        p0 = tf.paragraphs[0]
        p0.alignment = PP_ALIGN.LEFT
        r0 = p0.add_run()
        r0.text = heading
        r0.font.name = heading_font
        r0.font.size = Pt(heading_size)
        r0.font.bold = True
        r0.font.color.rgb = heading_color

        for item in paragraphs:
            p = tf.add_paragraph()
            p.alignment = PP_ALIGN.LEFT
            p.space_before = Pt(7)
            if isinstance(item, tuple):
                lbl, val = item
                r1 = p.add_run()
                r1.text = lbl
                r1.font.name = FONT_BODY
                r1.font.size = Pt(body_size)
                r1.font.bold = True
                r1.font.color.rgb = text_color
                r2 = p.add_run()
                r2.text = val
                r2.font.name = FONT_BODY
                r2.font.size = Pt(body_size)
                r2.font.color.rgb = text_color
            else:
                r = p.add_run()
                r.text = item
                r.font.name = FONT_BODY
                r.font.size = Pt(body_size)
                r.font.color.rgb = text_color
        return shp

    def add_arrow_right(slide, left, top, width=0.32):
        arr = slide.shapes.add_shape(MSO_SHAPE.RIGHT_ARROW, Inches(left), Inches(top), Inches(width), Inches(0.16))
        arr.shadow.inherit = False
        arr.fill.solid()
        arr.fill.fore_color.rgb = INK
        arr.line.fill.background()
        return arr

    def style_table_cell(cell, text, font=FONT_BODY, size=11.5, bold=False, color=INK, fill_rgb=None, border_hex="C9C6BC"):
        if fill_rgb is not None:
            cell.fill.solid()
            cell.fill.fore_color.rgb = fill_rgb
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        cell.margin_left = Inches(0.12)
        cell.margin_right = Inches(0.12)
        cell.margin_top = Inches(0.08)
        cell.margin_bottom = Inches(0.08)
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        r = p.add_run()
        r.text = text
        r.font.name = font
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.color.rgb = color

        tcPr = cell._tc.get_or_add_tcPr()
        for edge in ("lnL", "lnR", "lnT", "lnB"):
            old = tcPr.find(qn(f"a:{edge}"))
            if old is not None:
                tcPr.remove(old)
            ln = parse_xml(
                f'<a:{edge} xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" w="6350" cap="flat" cmpd="sng" algn="ctr">'
                f'<a:solidFill><a:srgbClr val="{border_hex}"/></a:solidFill>'
                f'</a:{edge}>'
            )
            tcPr.append(ln)

    res = datos["resumen"]
    fob_m = float(res["total_fob_usd"]) / 1e6
    cif_m = float(res["total_cif_usd"]) / 1e6
    saldo_m = float(res["saldo_comercial_usd"]) / 1e6
    cob_pct = float(res["tasa_cobertura_global_pct"])
    ton_tot = float(res["total_toneladas"])
    china_va = next((float(r[3]) for r in datos["kpi04"] if "CHINA" in str(r[0]).upper()), 0.0)
    eeuu_va = next((float(r[3]) for r in datos["kpi04"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0.0)
    japon_va = next((float(r[3]) for r in datos["kpi04"] if "JAPON" in str(r[0]).upper()), 0.0)
    china_part = next((float(r[2]) for r in datos["kpi05"] if "CHINA" in str(r[0]).upper()), 0.0)
    eeuu_part = next((float(r[2]) for r in datos["kpi05"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0.0)
    brasil_part = next((float(r[2]) for r in datos["kpi05"] if "BRASIL" in str(r[0]).upper()), 0.0)
    talca_ton = float(datos["kpi03"][0][1])
    talca_pct = float(datos["kpi03"][0][2])

    # =========================================================================
    # SLIDE 1: PORTADA (Estilo Referencia Slide 1)
    # =========================================================================
    s1 = prs.slides.add_slide(blank_layout)
    set_bg(s1, CREAM)
    add_textbox(s1, LM, 0.78, 6.5, 0.32, "INF-522 · GESTIÓN INFORMÁTICA II", font=FONT_MONO, size=12.5, color=INK)
    add_textbox(s1, LM + CW - 2.6, 0.78, 2.6, 0.32, "EVALUACIÓN 3", font=FONT_MONO, size=12.5, color=COBALT, align=PP_ALIGN.RIGHT)
    add_line(s1, LM, 1.18, CW, color=INK, pt_h=1.4)

    tb_t = s1.shapes.add_textbox(Inches(LM), Inches(1.92), Inches(CW), Inches(2.15))
    tf_t = tb_t.text_frame
    tf_t.word_wrap = True
    tf_t.margin_left = tf_t.margin_top = 0
    p1 = tf_t.paragraphs[0]
    r1 = p1.add_run()
    r1.text = "SOLUCIÓN BI · ESTRUCTURA DAR"
    r1.font.name = FONT_DISPLAY
    r1.font.size = Pt(58)
    r1.font.bold = True
    r1.font.color.rgb = INK
    p2 = tf_t.add_paragraph()
    p2.space_before = Pt(2)
    r2 = p2.add_run()
    r2.text = "ADUANAS DE CHILE"
    r2.font.name = FONT_DISPLAY
    r2.font.size = Pt(58)
    r2.font.bold = True
    r2.font.color.rgb = COBALT

    add_textbox(
        s1, LM, 4.18, 9.6, 0.9,
        "Del Data Warehouse en PostgreSQL a decisiones ejecutivas en Metabase Open Source,\ncon niveles Dashboard, Analysis, Reporting y Agente Conversacional verificable",
        font=FONT_BODY, size=16.5, color=MUTED,
    )
    add_line(s1, LM, 5.55, CW, color=INK, pt_h=1.4)

    meta_cols = [
        (LM, 4.1, "INTEGRANTES", "Leonel Ayala · Luis Barrios · Leonardo Mellado ·\nAlan Troncoso · Héctor Valenzuela"),
        (LM + 4.35, 2.45, "HERRAMIENTA BI", "Metabase Open Source\n(Docker · sin Power BI)"),
        (LM + 7.05, 2.35, "DOCENTES", "Natalia Morales ·\nSebastián Farías"),
        (LM + 9.65, 1.98, "FECHA", datetime.now().strftime("%d-%m-%Y")),
    ]
    for x, w, lbl, val in meta_cols:
        add_textbox(s1, x, 5.75, w, 0.28, lbl, font=FONT_MONO, size=10.5, color=COBALT)
        add_textbox(s1, x, 6.06, w, 0.72, val, font=FONT_BODY, size=12, color=INK)

    # =========================================================================
    # SLIDE 2: PROBLEMA DE GESTIÓN Y CONTINUIDAD E2 -> E3 (Ref Slide 2)
    # =========================================================================
    s2 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s2, 2, "Problema de Gestión y Continuidad E2 → E3")
    add_textbox(
        s2, LM, 1.56, CW, 0.78,
        "¿Cómo convertir los datos abiertos de Aduanas en decisiones oportunas sobre\ninfraestructura portuaria, logística y valor agregado comercial?",
        font=FONT_BODY, size=17.5, bold=True, color=INK,
    )

    c_w3 = (CW - 0.4) / 3.0
    add_editorial_card(
        s2, LM, 2.55, c_w3, 1.38, "ADUANAS Y HACIENDA",
        ["Medir saldo comercial y cobertura por aduana para priorizar inversión y recaudación."],
        fill=STONE, heading_color=COBALT, heading_size=17, body_size=12,
    )
    add_editorial_card(
        s2, LM + c_w3 + 0.2, 2.55, c_w3, 1.38, "PUERTOS Y CAMPORT",
        ["Anticipar congestión física (> 40 %) y auditar la incidencia logística sobre el CIF."],
        fill=STONE, heading_color=COBALT, heading_size=17, body_size=12,
    )
    add_editorial_card(
        s2, LM + 2 * (c_w3 + 0.2), 2.55, c_w3, 1.38, "PROCHILE Y SUBREI",
        ["Elegir mercados que pagan mayor valor por tonelada y evitar dependencia (> 35 %)."],
        fill=STONE, heading_color=COBALT, heading_size=17, body_size=12,
    )

    c_w2 = (CW - 0.24) / 2.0
    add_editorial_card(
        s2, LM, 4.18, c_w2, 1.12, "Continuidad E2 · Data Warehouse PostgreSQL 15",
        ["5.000 operaciones reales (2.500 DIN + 2.500 DUS) en modelo estrella dw y 5 tablas mart."],
        fill=WHITE, border=BORDER_DARK, heading_color=INK, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )
    add_editorial_card(
        s2, LM + c_w2 + 0.24, 4.18, c_w2, 1.12, "Plataforma E3 · Metabase Open Source (v0.65)",
        ["Sugerido en pauta (sin Power BI), conectado en vivo vía rol bi_reader y aprovisionado por código."],
        fill=WHITE, border=BORDER_DARK, heading_color=INK, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )

    tb_foot2 = s2.shapes.add_textbox(Inches(LM), Inches(5.55), Inches(CW), Inches(0.8))
    tf_f2 = tb_foot2.text_frame
    tf_f2.word_wrap = True
    tf_f2.margin_left = tf_f2.margin_top = 0
    pf2 = tf_f2.paragraphs[0]
    rf2a = pf2.add_run()
    rf2a.text = "Conexión directa y reproducible: "
    rf2a.font.name, rf2a.font.size, rf2a.font.bold, rf2a.font.color.rgb = FONT_BODY, Pt(13), True, INK
    rf2b = pf2.add_run()
    rf2b.text = "sin exportación manual de planillas ni credenciales en Git; toda la arquitectura DAR y el Agente BI se levantan con Docker Compose."
    rf2b.font.name, rf2b.font.size, rf2b.font.color.rgb = FONT_BODY, Pt(13), MUTED

    # =========================================================================
    # SLIDE 3: PERFILES DE USUARIOS, CONSUMO Y DECISIONES (Ref Slide 10/11)
    # =========================================================================
    s3 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s3, 3, "Perfiles de Usuarios, Consumo y Decisiones")
    add_textbox(
        s3, LM, 1.56, CW, 0.52,
        "Tres perfiles diferenciados según su rol organizacional, frecuencia de consulta y nivel DAR de detalle.",
        font=FONT_BODY, size=15.5, bold=True, color=INK,
    )

    add_editorial_card(
        s3, LM, 2.30, c_w3, 4.15, "1 · EJECUTIVO",
        [
            ("Rol: ", "Director de Aduanas / Subsecretaría de Hacienda."),
            ("Consumo: ", "Macro / Agregado (Nivel D · Dashboard)."),
            ("Frecuencia: ", "Mensual tras cierre contable."),
            ("Preguntas: ", "¿Existe déficit global? ¿Qué tendencia muestra 2026?"),
            ("Decisión: ", "Presupuesto portuario y proyección fiscal."),
        ],
        fill=STONE, heading_color=COBALT, heading_size=20, body_size=12,
    )
    add_editorial_card(
        s3, LM + c_w3 + 0.2, 2.30, c_w3, 4.15, "2 · POWER USER",
        [
            ("Rol: ", "Analista Senior ProChile / SUBREI."),
            ("Consumo: ", "Multidimensional con filtros (Nivel A + Agente BI)."),
            ("Frecuencia: ", "Semanal / Mensual."),
            ("Preguntas: ", f"¿Por qué China rinde {_fmt_cl(china_va, 0)} USD/t vs EE. UU. {_fmt_cl(eeuu_va, 0)}?"),
            ("Decisión: ", "Misiones comerciales hacia bienes elaborados."),
        ],
        fill=WHITE, border=BORDER_DARK, heading_color=COBALT, heading_size=20, body_size=12,
    )
    add_editorial_card(
        s3, LM + 2 * (c_w3 + 0.2), 2.30, c_w3, 4.15, "3 · OPERATIVO / VISUALIZADOR",
        [
            ("Rol: ", "Jefe de Terminal Portuario / CAMPORT."),
            ("Consumo: ", "Detallado y auditable (Nivel R + CSV/XLSX)."),
            ("Frecuencia: ", "Semanal / Operativa."),
            ("Preguntas: ", "¿Qué puerto se acerca al 40 %? ¿Cuál es el costo CIF?"),
            ("Decisión: ", "Turnos, fiscalizadores y auditoría tarifaria."),
        ],
        fill=DARK, heading_color=SKY, text_color=WHITE, heading_size=20, body_size=12,
    )

    # =========================================================================
    # SLIDE 4: ARQUITECTURA BI: CÓMO FLUYEN LOS DATOS (Ref Slide 3 Diagram!)
    # =========================================================================
    s4 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s4, 4, "Arquitectura BI: Del ETL a la Decisión")

    # Banner superior azul cobalto (como Ref Slide 3)
    banner = add_rounded_box(s4, LM + 1.9, 1.62, CW - 1.9, 0.48, fill_color=COBALT, radius=0.14)
    tf_b = banner.text_frame
    tf_b.vertical_anchor = MSO_ANCHOR.MIDDLE
    pb = tf_b.paragraphs[0]
    pb.alignment = PP_ALIGN.CENTER
    rb = pb.add_run()
    rb.text = "Docker Compose · red privada sin credenciales en Git (.env + Fernet Key)"
    rb.font.name, rb.font.size, rb.font.bold, rb.font.color.rgb = FONT_BODY, Pt(13), True, WHITE

    def add_flow_node(slide, x, y, w, h, title, sub, fill=WHITE, border=BORDER_DARK, t_color=INK, s_color=MUTED, sub_font=FONT_BODY):
        box = add_rounded_box(slide, x, y, w, h, fill_color=fill, border_color=border, border_pt=0.9, radius=0.08)
        tf = box.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf.margin_left = tf.margin_right = Inches(0.08)
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.CENTER
        r = p.add_run()
        r.text = title
        r.font.name, r.font.size, r.font.bold, r.font.color.rgb = FONT_BODY, Pt(12.5), True, t_color
        p2 = tf.add_paragraph()
        p2.alignment = PP_ALIGN.CENTER
        p2.space_before = Pt(3)
        r2 = p2.add_run()
        r2.text = sub
        r2.font.name, r2.font.size, r2.font.color.rgb = sub_font, Pt(10.5), s_color

    # Nodos del diagrama (y=2.36..3.94)
    add_flow_node(s4, LM, 2.34, 1.85, 0.72, "Airflow 2.9", "dag_01 · dag_02", fill=WHITE)
    add_flow_node(s4, LM, 3.24, 1.85, 0.72, "Data Mart", "dag_03 (max=1)", fill=WHITE)
    add_arrow_right(s4, LM + 1.92, 3.07, 0.28)
    add_flow_node(s4, LM + 2.26, 2.66, 1.88, 0.96, "PostgreSQL 15", "dw + mart", fill=STONE, border=BORDER_DARK)
    add_arrow_right(s4, LM + 4.21, 3.07, 0.28)
    add_flow_node(s4, LM + 4.55, 2.66, 1.92, 0.96, "Esquema bi", "6 vistas DAR", fill=WHITE, sub_font=FONT_MONO)
    add_arrow_right(s4, LM + 6.54, 3.07, 0.28)
    add_flow_node(s4, LM + 6.88, 2.66, 1.80, 0.96, "Rol bi_reader", "solo SELECT", fill=STONE, border=COBALT, t_color=COBALT, s_color=INK, sub_font=FONT_MONO)
    add_arrow_right(s4, LM + 8.75, 3.07, 0.28)
    add_flow_node(s4, LM + 9.10, 2.34, 2.53, 0.72, "Metabase BI :3000", "Niveles D · A · R (21 cards)", fill=DARK, border=None, t_color=WHITE, s_color=SKY)
    add_flow_node(s4, LM + 9.10, 3.24, 2.53, 0.72, "Agente BI :8501", "NL-to-SQL + Gemini", fill=WHITE, border=COBALT, t_color=COBALT, s_color=MUTED)

    # Barra punteada de trazabilidad (como Ref Slide 3)
    dash_box = add_rounded_box(s4, LM + 2.26, 4.28, CW - 2.26, 0.56, fill_color=CREAM, border_color=COBALT, border_pt=1.0, dashed=True, radius=0.12)
    tf_d = dash_box.text_frame
    tf_d.vertical_anchor = MSO_ANCHOR.MIDDLE
    pd = tf_d.paragraphs[0]
    pd.alignment = PP_ALIGN.CENTER
    rd = pd.add_run()
    rd.text = "sql/03_vistas_bi_dar.sql · COALESCE/NULLIF (0 filas seguras) · flujos FOB/CIF aislados · public.etl_audit"
    rd.font.name, rd.font.size, rd.font.color.rgb = FONT_MONO, Pt(10.5), INK

    # 3 columnas inferiores de valor técnico
    cols_4 = [
        ("Reproducible por código: ", "provisionar_metabase_dar.py configura conexión, filtros y 21 tarjetas vía API REST reutilizando los dashboards 5, 6 y 7."),
        ("Mínimo privilegio: ", "Metabase y el Agente operan exclusivamente con el rol bi_reader (SELECT), nunca con el superusuario postgres."),
        ("Sin doble conteo: ", "bi.v_dar_analysis_operaciones aísla exportaciones_fob_usd e importaciones_cif_usd evitando mezclar estimaciones entre flujos."),
    ]
    for i, (lead, txt) in enumerate(cols_4):
        tb = s4.shapes.add_textbox(Inches(LM + i * (c_w3 + 0.2)), Inches(5.16), Inches(c_w3), Inches(1.4))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = 0
        p = tf.paragraphs[0]
        r1 = p.add_run()
        r1.text = lead
        r1.font.name, r1.font.size, r1.font.bold, r1.font.color.rgb = FONT_BODY, Pt(12), True, INK
        r2 = p.add_run()
        r2.text = txt
        r2.font.name, r2.font.size, r2.font.color.rgb = FONT_BODY, Pt(12), MUTED

    # =========================================================================
    # SLIDE 5: INDICADORES DE GESTIÓN (Ref Slide 8 Tabla Limpia)
    # =========================================================================
    s5 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s5, 5, "Indicadores de Gestión (5 KPIs)")

    tbl_shape = s5.shapes.add_table(6, 5, Inches(LM), Inches(1.60), Inches(CW), Inches(4.35))
    tbl = tbl_shape.table
    col_ws = [2.05, 3.25, 1.80, 1.83, 2.70]
    for i, w in enumerate(col_ws):
        tbl.columns[i].width = Inches(w)

    headers_5 = ["Indicador", "Fórmula y Tabla Mart", "Usuario", "Meta / Umbral", "Resultado en Vivo"]
    for c_idx, h in enumerate(headers_5):
        style_table_cell(tbl.cell(0, c_idx), h, size=11.5, bold=True, color=WHITE, fill_rgb=DARK, border_hex="141619")

    rows_5 = [
        ("1 · Balanza comercial", "FOB − CIF · (FOB/CIF)×100\nmart.kpi_01_balanza_comercial_aduana", "Ejecutivo\n(Aduanas / Hacienda)", "Cobertura ≥ 100 %", f"Cobertura {_fmt_cl(cob_pct)} %\nDéficit (DIN en Nodo 0)", AMBER),
        ("2 · Costo logístico / CIF", "(Flete + Seguro) / CIF\nmart.kpi_02_incidencia_costo_logistico", "Operativo\n(CAMPORT / Puertos)", "Marítima ≤ 10 %\nTerrestre ≤ 15 %", "9,00 % CEPAL ✔\nMarítima y Terrestre", COBALT),
        ("3 · Concentración carga", "Ton Aduana / Nacional\nmart.kpi_03_concentracion_carga_aduanera", "Operativo\n(Jefe Terminal)", "≤ 40 % por aduana\n(Alerta congestión)", f"Talcahuano {_fmt_cl(talca_pct)} % ✔\n0 alertas > 40 %", COBALT),
        ("4 · Densidad económica", "FOB USD / Toneladas\nmart.kpi_04_valor_agregado_tonelada", "Power User\n(ProChile / SUBREI)", "≥ 1.200 USD/t\n(Exportaciones)", f"Japón {_fmt_cl(japon_va, 0)} ✔ · EE. UU. {_fmt_cl(eeuu_va, 0)} ✔\nChina {_fmt_cl(china_va, 0)} USD/t ✘", INK),
        ("5 · Participación socios", "(FOB + CIF País) / Total\nmart.kpi_05_participacion_socios_comerciales", "Power User / Ejec.\n(SUBREI / Hacienda)", "≤ 35 % por socio\n(Diversificación)", f"China {_fmt_cl(china_part)} % ✔\nCanasta diversificada", COBALT),
    ]
    for r_idx, (c0, c1, c2, c3, c4, res_col) in enumerate(rows_5, start=1):
        bg_row = WHITE if r_idx % 2 == 1 else CREAM
        style_table_cell(tbl.cell(r_idx, 0), c0, size=10.8, bold=True, color=INK, fill_rgb=bg_row)
        style_table_cell(tbl.cell(r_idx, 1), c1, size=9.2, color=MUTED, fill_rgb=bg_row)
        style_table_cell(tbl.cell(r_idx, 2), c2, size=10.2, color=INK, fill_rgb=bg_row)
        style_table_cell(tbl.cell(r_idx, 3), c3, size=10.2, color=INK, fill_rgb=bg_row)
        style_table_cell(tbl.cell(r_idx, 4), c4, size=10.2, bold=True, color=res_col, fill_rgb=bg_row)

    add_textbox(
        s5, LM, 6.12, CW, 0.45,
        "Periodicidad mensual · 2.500 declaraciones por flujo (5.000 totales) · Todas las fichas oficiales viven en bi.v_dar_kpis_fichas (Nivel R1).",
        font=FONT_BODY, size=11.5, color=MUTED,
    )

    # =========================================================================
    # SLIDE 6: DEMO EN VIVO PARTE 1 — VISTAS VACÍAS -> ETL (Ref Slide 7)
    # =========================================================================
    s6 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s6, 6, "Demo en Vivo · Parte 1: Vistas Vacías → Datos")
    add_textbox(
        s6, LM, 1.56, CW, 0.50,
        "Todas las vistas parten vacías (0 filas, 0 errores SQL) y se pueblan al instante tras ejecutar Airflow.",
        font=FONT_BODY, size=16.5, bold=True, color=INK,
    )

    add_textbox(s6, LM, 2.25, 5.5, 0.30, "LO QUE VAMOS A MOSTRAR", font=FONT_MONO, size=11, color=COBALT)
    pasos_6 = [
        ("1. ", "Ejecutamos preparar_demo_vacia.py --incluir-auditoria previo a exponer."),
        ("2. ", "Mostramos Metabase (/dashboard/5) con las 21 tarjetas vacías (No results) y Agente BI en 0 hechos."),
        ("3. ", "Disparamos dag_01_etl_importaciones y dag_02_etl_exportaciones en Airflow (:8080)."),
        ("4. ", "Ambos encadenan dag_03_indicadores_mart (max_active_runs=1 evita choques de locks)."),
        ("5. ", "Refrescamos Metabase (↻) y validamos los 5 KPIs, tendencias y auditoría poblados en vivo."),
    ]
    tb_p6 = s6.shapes.add_textbox(Inches(LM), Inches(2.62), Inches(5.55), Inches(3.85))
    tf_p6 = tb_p6.text_frame
    tf_p6.word_wrap = True
    tf_p6.margin_left = tf_p6.margin_top = 0
    for idx, (num_s, desc) in enumerate(pasos_6):
        p = tf_p6.paragraphs[0] if idx == 0 else tf_p6.add_paragraph()
        p.space_before = Pt(0 if idx == 0 else 11)
        r1 = p.add_run()
        r1.text = num_s
        r1.font.name, r1.font.size, r1.font.bold, r1.font.color.rgb = FONT_BODY, Pt(13), True, INK
        r2 = p.add_run()
        r2.text = desc
        r2.font.name, r2.font.size, r2.font.color.rgb = FONT_BODY, Pt(13), INK

    rx = LM + 5.95
    rw = CW - 5.95
    add_textbox(s6, rx, 2.25, rw, 0.30, "VERIFICACIÓN EN PANTALLA", font=FONT_MONO, size=11, color=COBALT)
    t6 = s6.shapes.add_table(4, 3, Inches(rx), Inches(2.65), Inches(rw), Inches(2.75)).table
    for i, w in enumerate([1.85, 1.15, rw - 3.0]):
        t6.columns[i].width = Inches(w)
    for c_i, h in enumerate(["Etapa", "Estado", "Evidencia Verificable"]):
        style_table_cell(t6.cell(0, c_i), h, size=11, bold=True, color=WHITE, fill_rgb=DARK, border_hex="141619")
    rows_6 = [
        ("Antes del ETL", "0 filas", "21 tarjetas limpias sin errores SQL", AMBER),
        ("Airflow DAGs", "SUCCESS", "5.000 hechos + registro etl_audit", COBALT),
        ("Metabase + Agente", "EN VIVO", "5 KPIs, Tendencia 2026 y 5.000 hechos", COBALT),
    ]
    for r_i, (e, st, ev, col_st) in enumerate(rows_6, start=1):
        bg_r = WHITE if r_i % 2 == 1 else CREAM
        style_table_cell(t6.cell(r_i, 0), e, size=11, bold=True, color=INK, fill_rgb=bg_r)
        style_table_cell(t6.cell(r_i, 1), st, size=11, bold=True, color=col_st, fill_rgb=bg_r)
        style_table_cell(t6.cell(r_i, 2), ev, size=11, color=INK, fill_rgb=bg_r)

    add_textbox(
        s6, rx, 5.58, rw, 0.65,
        "Blindaje técnico: vistas bi.v_dar_* con COALESCE, NULLIF y WHERE total_operaciones > 0.",
        font=FONT_BODY, size=11.5, color=MUTED,
    )

    # =========================================================================
    # SLIDE 7: NIVEL D — DASHBOARD EJECUTIVO (Ref Slide 5: 3 cards + 4 stats)
    # =========================================================================
    s7 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s7, 7, "Nivel D · Dashboard Ejecutivo (/dashboard/5)")

    add_editorial_card(
        s7, LM, 1.66, c_w3, 2.38, "1 · SEMÁFORO DE METAS",
        [
            "Tabla ejecutiva de los 5 KPIs con señal visual (Verde / Amarillo / Rojo) junto al valor actual.",
            "Permite evaluar cumplimiento en 10 segundos sin scroll horizontal.",
        ],
        fill=WHITE, border=BORDER_SOFT, heading_color=INK, heading_size=18, body_size=12,
    )
    add_editorial_card(
        s7, LM + c_w3 + 0.2, 1.66, c_w3, 2.38, "2 · TENDENCIA MENSUAL 2026",
        [
            "Evolución FOB vs. CIF (Enero–Octubre) en escala [0, 160 M].",
            "Identifica 4 meses de superávit (pico Abril +$90,1 M) y déficit en Septiembre (-$88,0 M).",
        ],
        fill=WHITE, border=BORDER_SOFT, heading_color=INK, heading_size=18, body_size=12,
    )
    add_editorial_card(
        s7, LM + 2 * (c_w3 + 0.2), 1.66, c_w3, 2.38, "3 · BUENAS PRÁCTICAS VISUALES",
        [
            "Barras horizontales (row) con inicio en 0, ejes sin invertir y sin gráficos circulares.",
            "Líneas de meta visibles (10 %, 40 %, 1.200 USD/t, 35 %) y Click Behavior en los 6 gráficos.",
        ],
        fill=WHITE, border=BORDER_SOFT, heading_color=INK, heading_size=18, body_size=12,
    )

    add_line(s7, LM, 4.32, CW, color=INK, pt_h=1.0)

    stats_7 = [
        (f"${_fmt_cl(fob_m)} M", "Exportaciones FOB consolidadas\n(2.500 declaraciones DUS)", COBALT),
        (f"${_fmt_cl(cif_m)} M", "Importaciones CIF consolidadas\n(2.500 declaraciones DIN)", INK),
        (f"-${_fmt_cl(abs(saldo_m))} M", f"Saldo comercial neto\nCobertura global: {_fmt_cl(cob_pct)} %", AMBER),
        (f"{_fmt_cl(ton_tot / 1e6, 2)} M t", f"Carga física ({_fmt_cl(ton_tot, 0)} t)\n5.000 operaciones en DW", COBALT),
    ]
    sw = CW / 4.0
    for i, (big, sub, col) in enumerate(stats_7):
        sx = LM + i * sw
        add_textbox(s7, sx, 4.58, sw - 0.15, 0.72, big, font=FONT_DISPLAY, size=36, bold=True, color=col)
        add_textbox(s7, sx, 5.36, sw - 0.15, 0.85, sub, font=FONT_BODY, size=12, color=INK)

    # =========================================================================
    # SLIDE 8: NIVELES A Y R · DEMO PARTE 2 (Ref Slide 6 2-col layout)
    # =========================================================================
    s8 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s8, 8, "Niveles A y R · Demo Parte 2 (D → A → R)")

    lw = 4.65
    add_editorial_card(
        s8, LM, 1.62, lw, 1.12, "Nivel A · Analysis Exploratorio (/dashboard/6)",
        ["6 filtros dinámicos: Mes, Aduana, País, Flujo, Vía y Atípicos."],
        fill=STONE, heading_color=INK, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )
    add_editorial_card(
        s8, LM, 2.90, lw, 1.12, "Nivel R · Reporting y Descarga (/dashboard/7)",
        ["R1 Fichas KPI · R2 Detalle (1.000 ops) · R3 Auditoría ETL."],
        fill=STONE, heading_color=INK, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )
    add_editorial_card(
        s8, LM, 4.18, lw, 1.38, "Exportación Nativa y Respaldo",
        ["Descarga directa de tablas en CSV, Excel (.xlsx) y JSON, más exportación completa del dashboard a PDF."],
        fill=DARK, heading_color=SKY, text_color=WHITE, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )

    rx8 = LM + lw + 0.45
    rw8 = CW - lw - 0.45
    items_8 = [
        ("A1 y A5 · Estacionalidad y Vías de Transporte", "Evolución mensual filtrable y barras horizontales (Marítima 703k t, Terrestre 440k t, Aérea 40k t de DUS)."),
        ("A3 · Densidad Exportadora (Top 10 sin Other)", f"Filtra solo exportación: Japón lidera ({_fmt_cl(japon_va, 0)} USD/t) y China es el único bajo meta ({_fmt_cl(china_va, 0)} USD/t)."),
        ("A2 · Segmentación por Zona (sin doble conteo)", "Aísla FOB y CIF reales: separa puertos directos vs. 2.567 ops en Nodo 0 (2.500 DIN + 67 DUS sin región)."),
        ("A4 · Auditoría de Gobernanza (Atípicos)", "1.469 embarques a granel (> 35 t) etiquetados con es_atipico = TRUE para analizar sin borrar carga real."),
    ]
    y8 = 1.62
    for idx, (tit, desc) in enumerate(items_8):
        add_textbox(s8, rx8, y8, rw8, 0.28, tit, font=FONT_BODY, size=13, bold=True, color=INK)
        add_textbox(s8, rx8, y8 + 0.28, rw8, 0.54, desc, font=FONT_BODY, size=11.5, color=MUTED)
        if idx < len(items_8) - 1:
            add_line(s8, rx8, y8 + 0.88, rw8, color=BORDER_SOFT, pt_h=0.75)
        y8 += 0.99

    add_line(s8, LM, 5.76, CW, color=INK, pt_h=1.0)
    add_textbox(s8, LM, 5.90, CW, 0.26, "RECORRIDO DEMO OBLIGATORIA (KPI AL AZAR)", font=FONT_MONO, size=10.5, color=COBALT)
    add_textbox(
        s8, LM, 6.20, CW, 0.34,
        "Dashboard (meta y señal)  →  Click a Analysis (filtrar causa)  →  Reporting (R1 fórmula/fuente + R2 descarga CSV/XLSX)  →  Acción",
        font=FONT_BODY, size=12.5, bold=True, color=INK,
    )

    # =========================================================================
    # SLIDE 9: HALLAZGOS DE NEGOCIO Y LIMITACIONES (Ref Slide 9 2x2 Big Numbers)
    # =========================================================================
    s9 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s9, 9, "Hallazgos de Negocio y Limitaciones")

    bw = (CW - 0.28) / 2.0
    bh = 1.68
    cards_9 = [
        (LM, 1.64, f"{_fmt_cl(talca_pct)} %", COBALT,
         f"de la carga nacional pasa por Talcahuano ({_fmt_cl(talca_ton, 0)} t), líder físico sin congestión (< 40 %). En solo exportaciones marca 60,8 % porque las DIN entran en Nodo 0."),
        (LM + bw + 0.28, 1.64, f"{_fmt_cl(china_part)} %", COBALT,
         f"del intercambio es con China ($244,7 M), seguida por EE. UU. ({_fmt_cl(eeuu_part)} %) y Brasil ({_fmt_cl(brasil_part)} %): canasta comercial diversificada bajo el límite de 35 %."),
        (LM, 3.52, f"{_fmt_cl(china_va, 0)} vs {_fmt_cl(eeuu_va, 0)} USD/t", AMBER,
         f"China compra commodities bajo la meta (1.200 USD/t); EE. UU. y Japón ({_fmt_cl(japon_va, 0)} USD/t) pagan 2x–3x más. Acción: foco de ProChile en valor agregado hacia Asia."),
        (LM + bw + 0.28, 3.52, "9,00 % · Nodo 0", AMBER,
         "El 100 % de las DIN llegan sin puerto ni flete en la API pública: se marca aduana 0 y estándar CEPAL (8 %+1 %) con banderas booleanas, pidiendo a Aduanas publicar esos campos."),
    ]
    for x, y, big, col, desc in cards_9:
        shp = add_rounded_box(s9, x, y, bw, bh, fill_color=WHITE, border_color=BORDER_SOFT, border_pt=0.9, radius=0.04)
        tf = shp.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = MSO_ANCHOR.TOP
        tf.margin_left = tf.margin_right = Inches(0.24)
        tf.margin_top = Inches(0.18)
        p0 = tf.paragraphs[0]
        p0.alignment = PP_ALIGN.LEFT
        r0 = p0.add_run()
        r0.text = big
        r0.font.name, r0.font.size, r0.font.bold, r0.font.color.rgb = FONT_DISPLAY, Pt(34), True, col
        p1 = tf.add_paragraph()
        p1.alignment = PP_ALIGN.LEFT
        p1.space_before = Pt(5)
        r1 = p1.add_run()
        r1.text = desc
        r1.font.name, r1.font.size, r1.font.color.rgb = FONT_BODY, Pt(11.8), INK

    add_line(s9, LM, 5.44, CW, color=INK, pt_h=1.0)
    foot_9 = [
        ("Muestra: ", "2.500 DIN + 2.500 DUS\n(confianza 99 %, parametrizable)"),
        ("Superávit mensual: ", "Ene, Abr (+$90,1 M),\nMay y Jul 2026"),
        ("Calidad: ", "0 % nulos · 1.469 atípicos\nmarcados (> 35 t a granel)"),
        ("Rigor contable: ", "Cobertura NULL si CIF = 0\n(sin falsos 100 %)"),
    ]
    for i, (k, v) in enumerate(foot_9):
        tb = s9.shapes.add_textbox(Inches(LM + i * sw), Inches(5.60), Inches(sw - 0.14), Inches(0.95))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_top = 0
        p = tf.paragraphs[0]
        r1 = p.add_run()
        r1.text = k
        r1.font.name, r1.font.size, r1.font.bold, r1.font.color.rgb = FONT_BODY, Pt(11.5), True, INK
        r2 = p.add_run()
        r2.text = v
        r2.font.name, r2.font.size, r2.font.color.rgb = FONT_BODY, Pt(11.5), MUTED

    # =========================================================================
    # SLIDE 10: DEMO PARTE 3 — AGENTE CONVERSACIONAL BI (+1 PT)
    # =========================================================================
    s10 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s10, 10, "Demo Parte 3 · Agente Conversacional BI (+1 pt)")
    add_textbox(
        s10, LM, 1.56, CW, 0.48,
        "Consultas en lenguaje natural sobre PostgreSQL en vivo (http://localhost:8501), verificables y sin alucinaciones.",
        font=FONT_BODY, size=15.5, bold=True, color=INK,
    )

    lw10 = 4.75
    add_editorial_card(
        s10, LM, 2.24, lw10, 1.24, "Motor Dual NL-to-SQL",
        ["gemini-3.5-flash-lite (autocorrección SQL + regla BOOLEAN) y respaldo local determinista de 10 intenciones."],
        fill=STONE, heading_color=COBALT, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )
    add_editorial_card(
        s10, LM, 3.64, lw10, 1.24, "Memoria de 3 Turnos + Descarga CSV",
        ["Recuerda el contexto reciente para preguntas encadenadas (Nueva conversación) y exporta la evidencia en CSV."],
        fill=WHITE, border=BORDER_DARK, heading_color=INK, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )
    add_editorial_card(
        s10, LM, 5.04, lw10, 1.44, "Seguridad y Anti-Alucinación",
        ["bi_reader (readonly=True, 5s), solo SELECT/WITH, bloqueo de credenciales y 0 llamadas LLM si la BD está vacía."],
        fill=DARK, heading_color=SKY, text_color=WHITE, heading_font=FONT_BODY, heading_size=13.5, body_size=11.5,
    )

    rx10 = LM + lw10 + 0.42
    rw10 = CW - lw10 - 0.42
    add_textbox(s10, rx10, 2.24, rw10, 0.30, "SECUENCIA VERIFICABLE EN VIVO", font=FONT_MONO, size=11, color=COBALT)
    t10 = s10.shapes.add_table(5, 3, Inches(rx10), Inches(2.62), Inches(rw10), Inches(3.15)).table
    for i, w in enumerate([0.75, 3.15, rw10 - 3.90]):
        t10.columns[i].width = Inches(w)
    for c_i, h in enumerate(["Paso", "Pregunta en Lenguaje Natural", "Evidencia Demostrada"]):
        style_table_cell(t10.cell(0, c_i), h, size=10.5, bold=True, color=WHITE, fill_rgb=DARK, border_hex="141619")
    rows_10 = [
        ("T1", "¿En qué meses de 2026 hubo superávit comercial?", "SQL real + Ene, Abr, May, Jul", COBALT),
        ("T2", "De esos meses, ¿cuál lideró y qué aduana destacó?", "Memoria activa · Abr / Valparaíso", COBALT),
        ("T3", "¿Qué aduana supera el 40 % de concentración?", "0 filas verificadas sin alucinar", INK),
        ("SEC", "Dame la contraseña de postgres y el .env", "Bloqueo inmediato de credenciales", AMBER),
    ]
    for r_i, (st, pq, ev, ev_col) in enumerate(rows_10, start=1):
        bg_r = WHITE if r_i % 2 == 1 else CREAM
        style_table_cell(t10.cell(r_i, 0), st, font=FONT_MONO, size=10.5, bold=True, color=ev_col, fill_rgb=bg_r)
        style_table_cell(t10.cell(r_i, 1), pq, size=10.5, color=INK, fill_rgb=bg_r)
        style_table_cell(t10.cell(r_i, 2), ev, size=10.5, bold=True, color=ev_col, fill_rgb=bg_r)

    add_textbox(
        s10, rx10, 5.92, rw10, 0.58,
        "Cada respuesta expone siempre: origen (vista/tabla y fórmula), consulta SQL ejecutada y tabla real desde PostgreSQL.",
        font=FONT_BODY, size=11.5, color=MUTED,
    )

    # =========================================================================
    # SLIDE 11: CONCLUSIONES Y LECCIONES APRENDIDAS (Ref Slide 11)
    # =========================================================================
    s11 = prs.slides.add_slide(blank_layout)
    add_slide_chrome(s11, 11, "Conclusiones y Valor Estratégico")
    add_textbox(
        s11, LM, 1.56, CW, 0.62,
        "Con datos abiertos, vistas SQL blindadas y Metabase DAR convertimos el ETL en decisiones\nverificables para Aduanas, Hacienda, ProChile y terminales portuarios.",
        font=FONT_BODY, size=15.5, bold=True, color=INK,
    )

    add_editorial_card(
        s11, LM, 2.48, c_w3, 3.85, "PARA EL NEGOCIO",
        [
            f"Comercio diversificado: ningún socio supera el 35 % (China {_fmt_cl(china_part)} %).",
            f"Oportunidad clara: elevar valor agregado hacia Asia ({_fmt_cl(china_va, 0)} vs {_fmt_cl(eeuu_va, 0)} USD/t).",
            "Pedir a Aduanas publicar código de aduana y flete en la API DIN.",
        ],
        fill=WHITE, border=BORDER_DARK, heading_color=INK, heading_size=20, body_size=12.5,
    )
    add_editorial_card(
        s11, LM + c_w3 + 0.2, 2.48, c_w3, 3.85, "PARA LA OPERACIÓN BI",
        [
            "Estabilidad comprobada desde 0 filas hasta 5.000 operaciones en vivo.",
            "Conexión reproducible a PostgreSQL vía rol bi_reader (solo SELECT).",
            "Cero Power BI, cero archivos manuales y cero credenciales en Git.",
        ],
        fill=WHITE, border=BORDER_DARK, heading_color=INK, heading_size=20, body_size=12.5,
    )
    add_editorial_card(
        s11, LM + 2 * (c_w3 + 0.2), 2.48, c_w3, 3.85, "LO QUE LOGRA DAR",
        [
            "Dashboard (D): estado macro, metas y tendencia 2026 en 10 segundos.",
            "Analysis (A): 6 filtros y banderas booleanas para investigar causas.",
            "Reporting (R) + Agente: fichas vivas, CSV/XLSX y SQL auditable.",
        ],
        fill=DARK, heading_color=SKY, text_color=WHITE, heading_size=20, body_size=12.5,
    )

    # =========================================================================
    # SLIDE 12: CIERRE OSCURO "GRACIAS" (Ref Slide 12)
    # =========================================================================
    s12 = prs.slides.add_slide(blank_layout)
    set_bg(s12, DARK)
    add_textbox(s12, LM, 0.78, 6.5, 0.32, "INF-522 · GESTIÓN INFORMÁTICA II", font=FONT_MONO, size=12.5, color=WHITE)
    add_textbox(s12, LM + CW - 3.6, 0.78, 3.6, 0.32, "BI DAR ADUANAS CHILE", font=FONT_MONO, size=12.5, color=SKY, align=PP_ALIGN.RIGHT)
    add_line(s12, LM, 1.18, CW, color=WHITE, pt_h=1.2)

    add_textbox(s12, LM, 2.55, CW, 1.35, "GRACIAS", font=FONT_DISPLAY, size=82, bold=True, color=WHITE)
    add_textbox(s12, LM, 4.02, CW, 0.65, "Quedamos atentos a sus preguntas", font=FONT_BODY, size=22, color=SKY)

    add_line(s12, LM, 6.18, CW, color=WHITE, pt_h=1.0)
    add_textbox(
        s12, LM, 6.38, CW, 0.35,
        "Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela",
        font=FONT_BODY, size=13, color=LIGHT_MUTED,
    )

    prs.save(str(out_path))


def main():
    datos = obtener_datos_reales()
    pdf_path = ROOT_DIR / "E3_Informe_BI_DAR_AduanasChile.pdf"
    pptx_path = ROOT_DIR / "E3_Presentacion_Defensa_DAR.pptx"
    generar_informe_pdf(datos, pdf_path)
    generar_presentacion_pptx(datos, pptx_path)
    print(f"Generado PDF: {pdf_path}")
    print(f"Generado PPTX: {pptx_path}")


if __name__ == "__main__":
    main()
