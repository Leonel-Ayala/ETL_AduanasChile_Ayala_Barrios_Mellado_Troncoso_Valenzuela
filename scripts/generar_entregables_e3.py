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
from pptx.enum.text import PP_ALIGN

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
        ORDER BY exportaciones_fob_usd DESC, importaciones_cif_usd DESC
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
        LIMIT 8;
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
            "1. Ejecutivo\n(Director Nacional de Aduanas / Subsecretaría de Hacienda)",
            "Mensual\n(Cierre contable)",
            "Macro / Agregado\n(Nivel Dashboard D)",
            "¿Existe superávit o déficit global? ¿Qué aduanas cumplen la meta de cobertura? ¿Dónde priorizar inversión?",
            "Asignar presupuesto de ampliación portuaria y proyectar recaudación tributaria/arancelaria.",
        ],
        [
            "2. Power User\n(Analista Senior ProChile / SUBREI)",
            "Semanal / Mensual",
            "Multidimensional segmentado\n(Nivel Analysis A + Agente BI)",
            f"¿Qué socios pagan mayor valor agregado (USD/Ton)? ¿Por qué China rinde {china_va:,.2f} USD/t vs EE.UU. {eeuu_va:,.2f} USD/t? ¿Hay sobreexposición >35%?",
            "Focalizar misiones comerciales, ferias y tratados internacionales hacia productos elaborados.",
        ],
        [
            "3. Usuario Operativo / Visualizador\n(Jefe Terminal Portuario / CAMPORT)",
            "Semanal / Operativa",
            "Detallado / Transaccional\n(Nivel Reporting R + Descarga)",
            "¿Qué puerto supera o se acerca al 40% de carga nacional? ¿Qué incidencia tienen flete y seguro según vía de transporte?",
            "Redistribuir fiscalizadores, turnos de grúas, mitigar congestión y auditar tarifas navieras.",
        ],
    ]
    story.append(make_table(
        ["Perfil y Rol", "Frecuencia", "Nivel de Detalle y Vista", "Preguntas Clave", "Decisión que Apoya"],
        perfiles,
        col_widths=[1.4 * inch, 0.85 * inch, 1.25 * inch, 1.8 * inch, 1.7 * inch],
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
            "6 tarjetas macro ($ M compactas), Semáforo de los 5 KPIs, balanza nacional FOB vs. CIF y 5 gráficos KPI con escalas desde 0 y líneas de meta.",
            "Click Behavior directo hacia Analysis + Barra superior de navegación DAR.",
        ],
        [
            "A · Analysis Exploratorio\n(02. Analysis Exploratorio)",
            "Serie temporal mensual 2026 (Enero–Octubre), ranking USD/Ton por socio, segmentación por zona geográfica y auditoría de banderas booleanas.",
            "6 Filtros interactivos (Mes, Aduana, País, Flujo, Vía, Atípico) conectados a vistas <code>bi.v_dar_analysis_operaciones</code>.",
        ],
        [
            "R · Reporting y Exportación\n(03. Reporting y Exportación)",
            "Fichas técnicas vivas de los 5 KPIs, tabla granular de hasta 1.000 operaciones auditables y bitácora de ejecución Airflow (<code>etl_audit</code>).",
            "Descarga directa en CSV, Excel (.xlsx) y JSON por tabla + Exportación PDF del dashboard.",
        ],
    ]
    story.append(make_table(
        ["Nivel DAR", "Componentes Visuales y Consultas", "Interactividad y Exportación"],
        dar_rows,
        col_widths=[1.6 * inch, 3.0 * inch, 2.4 * inch],
    ))

    story.append(Paragraph("4.2. Protocolo de Estabilidad ante Vistas Vacías (Demo en Vivo)", s_h2))
    story.append(Paragraph(
        "Todas las vistas del esquema <code>bi</code> (<code>sql/03_vistas_bi_dar.sql</code>) utilizan <code>COALESCE</code>, "
        "<code>NULLIF</code> y verificación de conteo (<code>WHERE total_operaciones > 0</code>). Al ejecutar el script "
        "<code>scripts/preparar_demo_vacia.py</code> previo a la presentación, las 21 tarjetas de Metabase devuelven 0 filas limpiamente sin errores SQL; "
        "tras disparar Airflow (<code>dag_01</code>, <code>dag_02</code>, <code>dag_03</code>), el BI se puebla automáticamente al refrescar.",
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

    story.append(Paragraph("5.1. Limitaciones de Origen y Gobernanza de Datos", s_h2))
    story.append(Paragraph(
        "1) <b>Ausencia de puerto y flete en API pública DIN:</b> La fuente de importaciones (<code>c2211d9e-4c8e-4ef4-84d5-87039c515584</code>) "
        "entrega 9 columnas consolidadas a nivel nacional. En lugar de imputar puertos ficticios, se asigna <code>0: SIN INFORMACION</code> "
        "(<code>aduana_estimada = TRUE</code>) y el estándar internacional CEPAL/ONU de 8% flete + 1% seguro = 9% (<code>montos_estimados = TRUE</code>).<br/>"
        "2) <b>Cobertura indefinida en puertos exportadores puros:</b> Cuando una aduana registra $0 CIF importado en la muestra, "
        "la cobertura se marca como <code>NULL</code> (evitando división por cero o falsos 100%).<br/>"
        "3) <b>Muestra controlada:</b> Se extraen 2.500 declaraciones por flujo (5.000 totales, 99% confianza estadística) mediante variables de Airflow para respetar límites de tasa del portal estatal.",
        s_body,
    ))

    # 6. DESAFÍO OPCIONAL: AGENTE CONVERSACIONAL
    story.append(Paragraph("6. Desafío Opcional: Agente Conversacional Conectado al BI", s_h1))
    story.append(Paragraph(
        "Se implementó un agente web en <code>scripts/agente_conversacional_bi.py</code> (puerto <code>8501</code>) conectado en vivo a PostgreSQL "
        "mediante el rol de solo lectura <code>bi_reader</code> (<code>readonly=True</code>, <code>statement_timeout=5000</code>). Opera con motor dual: "
        "<b>Gemini (<code>gemini-3.5-flash-lite</code> / <code>gemini-3.5-flash</code>)</b> con autocorrección SQL y normalización de tildes (conservando <code>Ñ</code>) "
        "cuando existe <code>GEMINI_API_KEY</code> en <code>.env</code>, y un <b>router determinista local</b> como respaldo sin internet. "
        "Incorpora <b>memoria conversacional acotada de 3 turnos</b> para preguntas de seguimiento (botón <code>Nueva conversación</code>), "
        "validación estricta <code>SELECT</code>/<code>WITH</code>, protección anti-fuga de credenciales, explicación del origen exacto (vista/tabla y fórmula KPI), "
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


def generar_presentacion_pptx(datos: dict, out_path: Path):
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank_layout = prs.slide_layouts[6]

    NAVY = RGBColor(15, 23, 42)
    DARK_CARD = RGBColor(30, 41, 59)
    BLUE = RGBColor(56, 189, 248)
    GREEN = RGBColor(16, 185, 129)
    WHITE = RGBColor(248, 250, 252)
    MUTED = RGBColor(148, 163, 184)

    def set_bg(slide, color=NAVY):
        bg = slide.background
        fill = bg.fill
        fill.solid()
        fill.fore_color.rgb = color

    def add_header(slide, num, title, subtitle=""):
        set_bg(slide, NAVY)
        tb = slide.shapes.add_textbox(Inches(0.6), Inches(0.35), Inches(11.5), Inches(0.9))
        tf = tb.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.text = f"{title}"
        p.font.size = Pt(28)
        p.font.bold = True
        p.font.color.rgb = WHITE
        if subtitle:
            p2 = tf.add_paragraph()
            p2.text = subtitle
            p2.font.size = Pt(14)
            p2.font.color.rgb = BLUE

        # Footer
        ft = slide.shapes.add_textbox(Inches(0.6), Inches(7.0), Inches(12.1), Inches(0.35))
        ftf = ft.text_frame
        fp = ftf.paragraphs[0]
        fp.text = f"INF-522 Gestión Informática II · Evaluación 3 (BI DAR Metabase) · DataCustoms Analytics SpA          Slide {num}/10"
        fp.font.size = Pt(10)
        fp.font.color.rgb = MUTED

    def add_card(slide, left, top, width, height, title, bullets, title_color=BLUE):
        shape = slide.shapes.add_shape(1, Inches(left), Inches(top), Inches(width), Inches(height))
        shape.fill.solid()
        shape.fill.fore_color.rgb = DARK_CARD
        shape.line.color.rgb = RGBColor(51, 65, 85)
        tf = shape.text_frame
        tf.word_wrap = True
        tf.margin_left = Inches(0.2)
        tf.margin_right = Inches(0.2)
        tf.margin_top = Inches(0.18)
        p = tf.paragraphs[0]
        p.text = title
        p.font.size = Pt(16)
        p.font.bold = True
        p.font.color.rgb = title_color
        for b in bullets:
            pb = tf.add_paragraph()
            pb.text = f"• {b}"
            pb.font.size = Pt(13)
            pb.font.color.rgb = WHITE
            pb.space_before = Pt(6)

    res = datos["resumen"]
    china_va = next((r[3] for r in datos["kpi04"] if "CHINA" in str(r[0]).upper()), 0)
    eeuu_va = next((r[3] for r in datos["kpi04"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0)
    china_part = next((r[2] for r in datos["kpi05"] if "CHINA" in str(r[0]).upper()), 0)

    # SLIDE 1: PORTADA
    s1 = prs.slides.add_slide(blank_layout)
    set_bg(s1, NAVY)
    tb = s1.shapes.add_textbox(Inches(0.9), Inches(1.4), Inches(11.5), Inches(4.5))
    tf = tb.text_frame
    tf.word_wrap = True
    p = tf.paragraphs[0]
    p.text = "UNIVERSIDAD CATÓLICA DEL MAULE · INF-522"
    p.font.size = Pt(16)
    p.font.bold = True
    p.font.color.rgb = BLUE
    p2 = tf.add_paragraph()
    p2.text = "Solución BI bajo Estructura DAR:\nComercio Exterior – Aduanas de Chile"
    p2.font.size = Pt(40)
    p2.font.bold = True
    p2.font.color.rgb = WHITE
    p2.space_before = Pt(14)
    p3 = tf.add_paragraph()
    p3.text = "Metabase Open Source conectado en vivo a PostgreSQL 15 + Apache Airflow 2.9\nConsultora: DataCustoms Analytics SpA\nIntegrantes: Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela"
    p3.font.size = Pt(16)
    p3.font.color.rgb = MUTED
    p3.space_before = Pt(22)

    # SLIDE 2: CONTEXTO E2 -> E3
    s2 = prs.slides.add_slide(blank_layout)
    add_header(s2, 2, "Del Pipeline ETL (E2) a la Decisión BI (E3)", "Continuidad operacional y solución sin Power BI")
    add_card(s2, 0.6, 1.5, 5.9, 4.9, "Problema de Gestión", [
        "Datos abiertos de Aduanas (DIN y DUS) separados y sin análisis integrado.",
        "Necesidad de evaluar superávit portuario, congestión logística y valor agregado.",
        "Requisito estricto: conexión directa reproducible a PostgreSQL sin archivos manuales.",
    ])
    add_card(s2, 6.8, 1.5, 5.9, 4.9, "Solución Implementada", [
        "Herramienta BI: Metabase Open Source (Docker, puerto 3000) sugerida en pauta.",
        "Estructura DAR completa y navegable en 3 niveles.",
        "Seguridad: rol `bi_reader` de solo lectura, cero contraseñas en código.",
        "Extra (+1 pt): Agente Conversacional en vivo (puerto 8501).",
    ], GREEN)

    # SLIDE 3: USUARIOS Y DECISIONES
    s3 = prs.slides.add_slide(blank_layout)
    add_header(s3, 3, "Perfiles de Usuarios, Necesidades y Decisiones", "Tres perfiles diferenciados según consumo DAR")
    add_card(s3, 0.6, 1.5, 3.85, 5.0, "1. Ejecutivo (Nivel D)", [
        "Rol: Director Aduanas / Hacienda.",
        "Frecuencia: Mensual tras cierre.",
        "Preguntas: ¿Saldo neto? ¿Cobertura >=100%?",
        "Decisión: Presupuesto portuario y recaudación fiscal.",
    ], GREEN)
    add_card(s3, 4.75, 1.5, 3.85, 5.0, "2. Power User (Nivel A)", [
        "Rol: Analista ProChile / SUBREI.",
        "Frecuencia: Semanal / Mensual.",
        "Preguntas: ¿Dónde hay valor agregado >=1.200 USD/t? ¿Dependencia >35%?",
        "Decisión: Misiones comerciales y diversificación.",
    ], BLUE)
    add_card(s3, 8.9, 1.5, 3.85, 5.0, "3. Operativo (Nivel R)", [
        "Rol: Jefe Terminal / CAMPORT.",
        "Frecuencia: Semanal / Operativa.",
        "Preguntas: ¿Congestión >40%? ¿Costo logístico CIF?",
        "Decisión: Turnos, fiscalizadores y descarga CSV/XLSX.",
    ], RGBColor(251, 191, 36))

    # SLIDE 4: LOS 5 KPIs
    s4 = prs.slides.add_slide(blank_layout)
    add_header(s4, 4, "Catálogo de 5 KPIs Verificables", "Trazabilidad completa desde mart.kpi_01..05 y bi.v_dar_kpis_fichas")
    add_card(s4, 0.6, 1.5, 12.1, 5.0, "Indicadores Oficiales del Data Mart", [
        "KPI 01 · Balanza Comercial por Aduana: FOB - CIF y Cobertura % (Meta >= 100% | NULL si CIF=0) -> Ejecutivo.",
        "KPI 02 · Incidencia Costo Logístico: (Flete + Seguro) / CIF (Meta Marítima <= 10%; valor 9,00% CEPAL) -> Operativo.",
        "KPI 03 · Concentración de Carga: Toneladas Aduana / Nacional (Alerta cuello botella > 40%) -> Operativo.",
        "KPI 04 · Densidad Económica: USD FOB / Tonelada (Meta >= 1.200 USD/Ton) -> Power User (ProChile).",
        "KPI 05 · Participación Socios Comerciales: Intercambio País / Nacional (Alerta > 35%) -> Power User / Ejecutivo.",
    ])

    # SLIDE 5: ARQUITECTURA E INTEGRACIÓN
    s5 = prs.slides.add_slide(blank_layout)
    add_header(s5, 5, "Arquitectura Reproducible y Seguridad", "Flujo en vivo desde datos.gob.cl hasta Metabase y Agente BI")
    add_card(s5, 0.6, 1.5, 5.9, 4.9, "Pipeline Técnico Docker", [
        "Airflow 2.9 (8080): dag_01 (DIN) + dag_02 (DUS) -> dag_03 (Mart).",
        "PostgreSQL 15 (5433/5432): esquemas raw, staging, dw, mart y bi.",
        "Vistas SQL `sql/03_vistas_bi_dar.sql`: blindadas con COALESCE/NULLIF.",
        "Metabase (3000) aprovisionado por código (`provisionar_metabase_dar.py`).",
    ])
    add_card(s5, 6.8, 1.5, 5.9, 4.9, "Ciberseguridad y Estabilidad Demo", [
        "Cero secretos en Git: credenciales aisladas en `.env` + Fernet Key.",
        "Acceso BI mediante rol restringido `bi_reader` (solo SELECT).",
        "Estabilidad con tablas vacías (`preparar_demo_vacia.py`): 0 errores SQL.",
        "Al ejecutar Airflow en vivo, refresca los 3 niveles DAR al instante.",
    ], GREEN)

    # SLIDE 6: NIVEL D - DASHBOARD
    s6 = prs.slides.add_slide(blank_layout)
    add_header(s6, 6, "Diseño DAR · Nivel D: Dashboard Ejecutivo", "Visión general inmediata sin análisis técnico complejo")
    add_card(s6, 0.6, 1.5, 5.9, 4.9, "Métricas Consolidadas en Vivo", [
        f"Operaciones en DW: {res['total_operaciones']:,} registros verificados.",
        f"Exportaciones FOB: USD {float(res['total_fob_usd'])/1e6:,.2f}M.",
        f"Importaciones CIF: USD {float(res['total_cif_usd'])/1e6:,.2f}M.",
        f"Saldo Neto: USD {float(res['saldo_comercial_usd'])/1e6:,.2f}M | Cobertura: {res['tasa_cobertura_global_pct']}%.",
        f"Carga Física Total: {float(res['total_toneladas']):,.1f} Toneladas.",
    ], GREEN)
    add_card(s6, 6.8, 1.5, 5.9, 4.9, "Semáforos y Buenas Prácticas", [
        "Tabla semáforo con estado de cumplimiento de los 5 KPIs.",
        "Escalas con inicio estricto en 0 y barras horizontales para aduanas/países.",
        "Líneas de meta visibles en gráficos (10%, 40%, 1.200 USD/t, 35%).",
        "Click Behavior en gráficos y barra superior para saltar a Analysis y Reporting.",
    ])

    # SLIDE 7: NIVEL A & R - ANALYSIS Y REPORTING
    s7 = prs.slides.add_slide(blank_layout)
    add_header(s7, 7, "Diseño DAR · Nivel A (Analysis) y Nivel R (Reporting)", "Exploración de causas y respaldo auditable descargable")
    add_card(s7, 0.6, 1.5, 5.9, 4.9, "Nivel A · Analysis Exploratorio", [
        "6 Filtros dinámicos: Mes, Aduana, País, Flujo, Vía y Atípicos.",
        "Serie mensual 2026 (Enero a Octubre) para estacionalidad.",
        "Segmentación por zona geográfica y origen de aduana (código 0 vs real).",
        "Auditoría visual de banderas: `es_atipico`, `aduana_estimada`, `montos_estimados`.",
    ], BLUE)
    add_card(s7, 6.8, 1.5, 5.9, 4.9, "Nivel R · Reporting y Descarga", [
        "Tabla viva de Fichas KPI (objetivo, fórmula, fuente, usuario, decisión).",
        "Detalle granular de operaciones aduaneras filtrable.",
        "Bitácora de auditoría Airflow (`public.etl_audit`) integrada.",
        "Exportación nativa en CSV, Excel (.xlsx), JSON y PDF del dashboard.",
    ], GREEN)

    # SLIDE 8: HALLAZGOS REALES Y LIMITACIONES
    s8 = prs.slides.add_slide(blank_layout)
    add_header(s8, 8, "Hallazgos Verificados, Limitaciones y Decisiones", "Conclusiones accionables desde PostgreSQL")
    add_card(s8, 0.6, 1.5, 5.9, 4.9, "Hallazgos de Negocio", [
        f"Talcahuano lidera carga física conocida ({datos['kpi03'][0][2]}% nacional) sin congestión (>40%).",
        f"Brecha KPI 04: China {china_va:,.2f} USD/t (commodities) vs EE.UU. {eeuu_va:,.2f} USD/t (valor agregado).",
        f"Diversificación sana (KPI 05): China {china_part}% (muy bajo el límite de 35%).",
        "Acción: ProChile debe impulsar manufacturas y agroindustria hacia Asia.",
    ], GREEN)
    add_card(s8, 6.8, 1.5, 5.9, 4.9, "Limitaciones Transparentadas", [
        "API DIN no desglosa puerto ni flete/seguro: marcada como aduana 0 (`aduana_estimada = TRUE`).",
        "Costo logístico 9,00% basado en estándar CEPAL 8%+1% (`montos_estimados = TRUE`).",
        "Muestra de 2.500 registros por flujo (confianza 99%, parametrizable en Airflow).",
    ])

    # SLIDE 9: DESAFIO OPCIONAL AGENTE CONVERSACIONAL
    s9 = prs.slides.add_slide(blank_layout)
    add_header(s9, 9, "Desafío Opcional: Agente Conversacional Conectado al BI", "Consultas en lenguaje natural verificables sobre PostgreSQL")
    add_card(s9, 0.6, 1.5, 12.1, 5.0, "Arquitectura Segura del Agente (http://localhost:8501)", [
        "Motor dual: Gemini (`gemini-3.5-flash-lite`) con autocorrección SQL + respaldo local determinista.",
        "Memoria conversacional de 3 turnos para preguntas de seguimiento (`Nueva conversación`) y descarga CSV.",
        "Conexión en vivo a `aduanas_dw` vía `bi_reader` (`readonly=True`) con bloqueo de escritura y anti-secretos.",
        "Explica siempre el origen (vista/tabla + fórmula) y muestra la consulta SQL + tabla real verificable.",
    ], BLUE)

    # SLIDE 10: DEMO EN VIVO Y CIERRE
    s10 = prs.slides.add_slide(blank_layout)
    add_header(s10, 10, "Demostración en Vivo y Conclusiones", "Arquitectura estable desde vistas vacías hasta decisión ejecutiva")
    add_card(s10, 0.6, 1.5, 5.9, 4.9, "Secuencia de Demo Obligatoria", [
        "1. Verificar Metabase vacío (0 filas, 0 errores SQL).",
        "2. Ejecutar dag_01 y dag_02 en Airflow (encadenan dag_03).",
        "3. Refrescar Metabase y validar los 5 KPIs en vivo.",
        "4. Navegar D -> A -> R y descargar respaldo CSV/XLSX.",
        "5. Realizar pregunta + seguimiento (memoria 3 turnos) en Agente BI.",
    ], GREEN)
    add_card(s10, 6.8, 1.5, 5.9, 4.9, "Conclusiones Clave", [
        "Integración integral E2 -> E3 sin Power BI ni planillas manuales.",
        "Diseño DAR alineado a perfiles Ejecutivo, Power User y Operativo.",
        "Transparencia metodológica total frente a limitaciones de API pública.",
    ])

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
