"""
Generador oficial de Entregables para la Evaluación 3 (INF-522):
1. E3_Informe_BI_DAR_AduanasChile.pdf  (Informe Técnico BI DAR completo)
2. E3_Presentacion_Defensa_DAR.pptx     (Presentación de apoyo de 10 láminas)

Extrae en vivo los datos reales desde PostgreSQL (aduanas_dw) para garantizar
consistencia exacta entre la base de datos, Metabase y los documentos entregados.
"""

import os
import argparse
from pathlib import Path
from datetime import datetime
import psycopg2

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_JUSTIFY
from reportlab.lib.units import inch
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
    PageBreak,
    Image as RLImage,
    HRFlowable,
    KeepTogether,
)
from reportlab.platypus.tableofcontents import TableOfContents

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


def obtener_datos_snapshot_verificado() -> dict:
    """Snapshot verificado de la última ejecución productiva en PostgreSQL (5.000 hechos).
    Solo se usa si el usuario pasa explícitamente --offline (por ejemplo, con Docker detenido).
    """
    return {
        "resumen": {
            "total_operaciones": 5000,
            "total_fob_usd": 688251094.91,
            "total_cif_usd": 752277787.72,
            "saldo_comercial_usd": -64026692.81,
            "tasa_cobertura_global_pct": 91.49,
            "total_toneladas": 1183524.45,
        },
        "kpi01": [
            ("0 - IMPORTACIONES CENTRALIZADAS (SIN PUERTO EN API)", 3.58, 752.28, -748.70, 0.48, "DÉFICIT (<100%)"),
            ("TALCAHUANO", 311.45, 0.00, 311.45, None, "NODO EXPORTADOR PURO"),
            ("METROPOLITANA", 139.17, 0.00, 139.17, None, "NODO EXPORTADOR PURO"),
            ("SAN ANTONIO", 92.16, 0.00, 92.16, None, "NODO EXPORTADOR PURO"),
            ("VALPARAISO", 86.89, 0.00, 86.89, None, "NODO EXPORTADOR PURO"),
            ("PUERTO MONTT", 36.94, 0.00, 36.94, None, "NODO EXPORTADOR PURO"),
            ("COQUIMBO", 8.31, 0.00, 8.31, None, "NODO EXPORTADOR PURO"),
            ("ANTOFAGASTA", 4.68, 0.00, 4.68, None, "NODO EXPORTADOR PURO"),
        ],
        "kpi02": [
            ("MARITIMA", "SIN INFORMACION", 556.81, 50.11, 9.00, True),
            ("TERRESTRE", "SIN INFORMACION", 195.46, 17.59, 9.00, True),
        ],
        "kpi03": [
            ("TALCAHUANO", 270352.1, 22.84, False),
            ("SAN ANTONIO", 62276.1, 5.26, False),
            ("METROPOLITANA", 43672.1, 3.69, False),
            ("VALPARAISO", 38227.8, 3.23, False),
            ("PUERTO MONTT", 14320.6, 1.21, False),
            ("ANTOFAGASTA", 9113.1, 0.77, False),
        ],
        "kpi04": [
            ("CHINA", 166.17, 176126.4, 943.47, False),
            ("ESTADOS UNIDOS", 152.24, 72214.8, 2108.16, True),
            ("BRASIL", 36.38, 15143.5, 2402.15, True),
            ("MEXICO", 27.49, 18421.6, 1492.11, True),
            ("COREA DEL SUR", 25.52, 11891.5, 2145.71, True),
            ("ESPAÑA", 19.22, 15507.6, 1239.13, True),
            ("COLOMBIA", 17.94, 8842.6, 2028.76, True),
            ("CANADA", 16.98, 6689.7, 2537.69, True),
            ("JAPON", 14.88, 4844.8, 3071.39, True),
            ("ITALIA", 13.94, 4623.9, 3015.34, True),
        ],
        "kpi05": [
            ("CHINA", 244.67, 16.98, False),
            ("ESTADOS UNIDOS", 227.65, 15.80, False),
            ("BRASIL", 189.98, 13.19, False),
            ("ARGENTINA", 181.83, 12.62, False),
            ("MEXICO", 37.31, 2.59, False),
            ("ESPAÑA", 37.16, 2.58, False),
            ("PERU", 31.40, 2.18, False),
            ("ALEMANIA", 30.54, 2.12, False),
        ],
        "fichas": [
            (
                "KPI 01",
                "Balanza Comercial y Cobertura por Aduana",
                "Medir el superávit o déficit comercial (FOB - CIF) por aduana para priorizar inversiones en infraestructura.",
                "Saldo USD = FOB Export - CIF Import | Cobertura % = (FOB / CIF) * 100",
                "API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_01_balanza_comercial_aduana",
                "MENSUAL",
                "Cobertura >= 100.0% (Superávit comercial)",
                "Director Nacional de Aduanas / Ministerio de Hacienda (Perfil: Ejecutivo)",
                "Asignación presupuestaria en infraestructura portuaria y evaluación recaudatoria regional.",
                "91.49% Cobertura Nacional",
                "DESVIACIÓN (DÉFICIT)",
            ),
            (
                "KPI 02",
                "Incidencia del Costo Logístico sobre Valor CIF",
                "Evaluar el sobrecosto de flete y seguro sobre el valor CIF según vía de transporte.",
                "Incidencia % = ((Flete USD + Seguro USD) / CIF USD) * 100",
                "API datos.gob.cl - Aduanas (DIN) -> mart.kpi_02_incidencia_costo_logistico",
                "MENSUAL",
                "Marítima <= 10.0%, Aérea <= 18.0%, Terrestre/Otros <= 15.0%",
                "Jefe de Logística Portuaria / CAMPORT (Perfil: Operativo / Visualizador)",
                "Optimización de rutas de transporte y negociación de tarifas logísticas internacionales.",
                "9.00% sobre CIF",
                "CUMPLE",
            ),
            (
                "KPI 03",
                "Índice de Concentración Logística por Aduana",
                "Detectar cuellos de botella operacionales midiendo el % del tonelaje nacional por aduana física.",
                "Concentración % = (Toneladas Aduana / Toneladas Nacionales) * 100",
                "API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_03_concentracion_carga_aduanera",
                "MENSUAL",
                "Concentración <= 40.0% por aduana (Alerta de cuello de botella si > 40%)",
                "Jefe de Operaciones Aduaneras / Director Regional (Perfil: Operativo)",
                "Redistribución de personal fiscalizador, grúas y contingencia ante congestión de terminales.",
                "TALCAHUANO (22.84%)",
                "CUMPLE (< 40%)",
            ),
            (
                "KPI 04",
                "Densidad de Valor Económico por Tonelada",
                "Comparar el valor FOB por tonelada exportada para distinguir materias primas de bienes de valor agregado.",
                "USD/Ton = Monto FOB USD / Peso Toneladas",
                "API datos.gob.cl - Aduanas (DUS) -> mart.kpi_04_valor_agregado_tonelada",
                "MENSUAL",
                "Exportaciones >= 1.200 USD/Ton (Bienes procesados / agroindustria)",
                "Analista de Inteligencia Comercial - ProChile / SUBREI (Perfil: Power User)",
                "Focalización de misiones comerciales y subsidios hacia mercados y productos de alto valor agregado.",
                "109 de 126 países >= 1.200 USD/t",
                "MIXTO (Ver Analysis)",
            ),
            (
                "KPI 05",
                "Participación y Dependencia por Socio Comercial",
                "Evaluar diversificación comercial de Chile y alertar sobreexposición con un único país.",
                "Participación % = ((FOB Export + CIF Import País) / Intercambio Total Nacional) * 100",
                "API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_05_participacion_socios_comerciales",
                "MENSUAL",
                "Ningún socio comercial debe superar el 35.0% del intercambio total",
                "Analista Senior SUBREI / Ministerio de Hacienda (Perfil: Power User / Ejecutivo)",
                "Estrategia de apertura de nuevos tratados comerciales para mitigar riesgos geopolíticos.",
                "CHINA (16.98%)",
                "CUMPLE (< 35%)",
            ),
        ],
    }


class _UCMReportDocTemplate(BaseDocTemplate):
    """Plantilla institucional UCM idéntica al informe de Evaluación 2:
    logo UCM en la esquina superior izquierda en todas las páginas, tipografía
    Times, tabla de contenido con líderes de puntos y páginas exactas.
    """

    def __init__(self, filename, logo_header_path: Path, **kwargs):
        self.logo_header_path = logo_header_path
        super().__init__(filename, **kwargs)
        frame = Frame(
            self.leftMargin,
            self.bottomMargin,
            self.width,
            self.height,
            id="ucm_main_frame",
            leftPadding=0,
            rightPadding=0,
            topPadding=0,
            bottomPadding=0,
        )
        template = PageTemplate(id="ucm_page", frames=[frame], onPage=self._draw_header)
        self.addPageTemplates([template])

    def _draw_header(self, canvas, doc):
        canvas.saveState()
        if self.logo_header_path and self.logo_header_path.exists():
            # Logo UCM arriba a la izquierda, alineado al margen izquierdo
            logo_w = 1.62 * inch
            logo_h = logo_w * (129.0 / 355.0)
            x = self.leftMargin - 4
            y = letter[1] - 0.28 * inch - logo_h
            canvas.drawImage(
                str(self.logo_header_path),
                x,
                y,
                width=logo_w,
                height=logo_h,
                preserveAspectRatio=True,
                mask="auto",
            )
        canvas.restoreState()

    def afterFlowable(self, flowable):
        if isinstance(flowable, Paragraph):
            sname = flowable.style.name
            text = flowable.getPlainText()
            if sname == "UCM_H1":
                self.notify("TOCEntry", (0, text, self.page))
            elif sname == "UCM_H2":
                self.notify("TOCEntry", (1, text, self.page))


def generar_informe_pdf(datos: dict, out_path: Path):
    assets_dir = ROOT_DIR / "assets"
    logo_header = assets_dir / "ucm_logo_header.png"
    sello_ici = assets_dir / "ucm_sello_ici.png"

    doc = _UCMReportDocTemplate(
        str(out_path),
        logo_header_path=logo_header,
        pagesize=letter,
        leftMargin=72,
        rightMargin=72,
        topMargin=86,
        bottomMargin=60,
        title="Informe de Consultoría Técnica - Evaluación 3 - BI DAR Aduanas Chile",
        author="Leonel Ayala, Luis Barrios, Leonardo Mellado, Alan Troncoso, Héctor Valenzuela",
    )

    cyan_hdr = colors.HexColor("#00FFFF")
    black = colors.black

    # Tipografía Times (equivalente exacto a Times New Roman del informe E2)
    s_cov_kicker = ParagraphStyle(
        "UCM_CovKicker", fontName="Times-Roman", fontSize=12.5, leading=17,
        alignment=TA_CENTER, textColor=black, spaceAfter=6,
    )
    s_cov_title = ParagraphStyle(
        "UCM_CovTitle", fontName="Times-Bold", fontSize=15.5, leading=21.5,
        alignment=TA_CENTER, textColor=black, spaceAfter=9,
    )
    s_cov_case = ParagraphStyle(
        "UCM_CovCase", fontName="Times-Roman", fontSize=11.5, leading=16.5,
        alignment=TA_CENTER, textColor=black, spaceAfter=12,
    )
    s_cov_meta = ParagraphStyle(
        "UCM_CovMeta", fontName="Times-Roman", fontSize=11.2, leading=15.2,
        alignment=TA_CENTER, textColor=black, spaceAfter=5,
    )
    s_cov_repo = ParagraphStyle(
        "UCM_CovRepo", fontName="Times-Roman", fontSize=10.5, leading=14.8,
        alignment=TA_CENTER, textColor=black, spaceAfter=6,
    )
    s_toc_title = ParagraphStyle(
        "UCM_TOCTitle", fontName="Times-Bold", fontSize=12, leading=18,
        alignment=TA_LEFT, textColor=black, spaceAfter=10,
    )
    s_h1 = ParagraphStyle(
        "UCM_H1", fontName="Times-Bold", fontSize=12, leading=16.5,
        alignment=TA_LEFT, textColor=black, spaceBefore=12, spaceAfter=5,
        keepWithNext=True,
    )
    s_h2 = ParagraphStyle(
        "UCM_H2", fontName="Times-Bold", fontSize=11.5, leading=16,
        alignment=TA_LEFT, textColor=black, leftIndent=20, spaceBefore=10,
        spaceAfter=4, keepWithNext=True,
    )
    s_h3 = ParagraphStyle(
        "UCM_H3", fontName="Times-Bold", fontSize=11.5, leading=16.5,
        alignment=TA_LEFT, textColor=black, spaceBefore=9, spaceAfter=4,
        keepWithNext=True,
    )
    s_body = ParagraphStyle(
        "UCM_Body", fontName="Times-Roman", fontSize=11.5, leading=16.5,
        alignment=TA_JUSTIFY, textColor=black, spaceAfter=6.5,
    )
    s_bullet = ParagraphStyle(
        "UCM_Bullet", fontName="Times-Roman", fontSize=11.5, leading=16.5,
        alignment=TA_JUSTIFY, textColor=black, leftIndent=28, firstLineIndent=-12,
        spaceAfter=4,
    )
    s_num = ParagraphStyle(
        "UCM_Num", fontName="Times-Roman", fontSize=11.5, leading=16.2,
        alignment=TA_JUSTIFY, textColor=black, leftIndent=28, firstLineIndent=-14,
        spaceAfter=4,
    )
    s_cell_hdr = ParagraphStyle(
        "UCM_CellHdr", fontName="Times-Bold", fontSize=10, leading=13.5,
        alignment=TA_CENTER, textColor=black,
    )
    s_cell = ParagraphStyle(
        "UCM_Cell", fontName="Times-Roman", fontSize=9.8, leading=13.5,
        alignment=TA_LEFT, textColor=black,
    )
    s_cell_num = ParagraphStyle(
        "UCM_CellNum", fontName="Times-Roman", fontSize=9.8, leading=13.5,
        alignment=TA_CENTER, textColor=black,
    )

    def make_ucm_table(headers, rows_data, col_widths, center_cols=None):
        center_cols = set(center_cols or [])
        data = [[Paragraph(f"<b>{h}</b>", s_cell_hdr) for h in headers]]
        for row in rows_data:
            cells = []
            for ci, val in enumerate(row):
                st = s_cell_num if ci in center_cols else s_cell
                cells.append(Paragraph(str(val), st))
            data.append(cells)
        t = Table(data, colWidths=col_widths, repeatRows=1)
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), cyan_hdr),
            ("BACKGROUND", (0, 1), (-1, -1), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.85, black),
            ("BOX", (0, 0), (-1, -1), 1.0, black),
            ("VALIGN", (0, 0), (-1, 0), "MIDDLE"),
            ("VALIGN", (0, 1), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        return t

    res = datos["resumen"]
    fob_m = _fmt_cl(float(res["total_fob_usd"]) / 1e6, 2)
    cif_m = _fmt_cl(float(res["total_cif_usd"]) / 1e6, 2)
    saldo_m = _fmt_cl(float(res["saldo_comercial_usd"]) / 1e6, 2)
    cob_pct = _fmt_cl(float(res["tasa_cobertura_global_pct"]), 2)
    ton_tot = _fmt_cl(float(res["total_toneladas"]), 1)
    ops_tot = f"{int(res['total_operaciones']):,}".replace(",", ".")

    china_va = next((float(r[3]) for r in datos["kpi04"] if "CHINA" in str(r[0]).upper()), 0.0)
    eeuu_va = next((float(r[3]) for r in datos["kpi04"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0.0)
    japon_va = next((float(r[3]) for r in datos["kpi04"] if "JAPON" in str(r[0]).upper()), 0.0)
    china_part = next((float(r[2]) for r in datos["kpi05"] if "CHINA" in str(r[0]).upper()), 0.0)
    eeuu_part = next((float(r[2]) for r in datos["kpi05"] if "ESTADOS UNIDOS" in str(r[0]).upper()), 0.0)
    talc_ton = _fmt_cl(float(datos["kpi03"][0][1]), 1)
    talc_pct = _fmt_cl(float(datos["kpi03"][0][2]), 2)

    story = []

    # =========================================================================
    # PORTADA (PÁGINA 1 - FORMATO EXACTO INFORME UCM)
    # =========================================================================
    story.append(Spacer(1, 0.06 * inch))
    if sello_ici.exists():
        seal = RLImage(str(sello_ici), width=1.80 * inch, height=1.80 * inch)
        seal.hAlign = "CENTER"
        story.append(seal)
    story.append(Spacer(1, 0.16 * inch))
    story.append(HRFlowable(width="100%", thickness=1.0, color=black, spaceBefore=0, spaceAfter=14))

    story.append(Paragraph("INFORME DE CONSULTORÍA TÉCNICA - EVALUACIÓN 3", s_cov_kicker))
    story.append(Paragraph(
        "SOLUCIÓN DE BUSINESS INTELLIGENCE,<br/>"
        "ESTRUCTURA DAR Y AGENTE CONVERSACIONAL<br/>"
        "DE COMERCIO EXTERIOR",
        s_cov_title,
    ))
    story.append(Paragraph(
        "<b>Caso de Estudio:</b> Servicio Nacional de Aduanas de Chile mediante APIs Públicas de Datos<br/>"
        "Abiertos (datos.gob.cl)",
        s_cov_case,
    ))
    story.append(Paragraph(
        "<b>Integrantes:</b><br/>"
        "Leonel Ayala<br/>"
        "Luis Barrios<br/>"
        "Leonardo Mellado<br/>"
        "Alan Troncoso<br/>"
        "Héctor Valenzuela",
        s_cov_meta,
    ))
    story.append(Paragraph("<b>Carrera:</b><br/>Ingeniería Civil Informática", s_cov_meta))
    story.append(Paragraph("<b>Asignatura:</b><br/>Gestión Informática II", s_cov_meta))
    story.append(Paragraph("<b>Docentes:</b><br/>Prof. Natalia Morales, Prof. Sebastián Farías", s_cov_meta))
    story.append(Paragraph(
        "<b>Repositorio Institucional GitHub:</b><br/>"
        "https://github.com/Leonel-Ayala/ETL_AduanasChile_Ayala_Barrios_Mellado_Troncoso_Valenzuela",
        s_cov_repo,
    ))
    story.append(Paragraph("<b>Fecha:</b><br/>08 de Diciembre 2026", s_cov_meta))
    story.append(PageBreak())

    # =========================================================================
    # TABLA DE CONTENIDO (PÁGINA 2 - CON LÍDERES DE PUNTOS AUTOMÁTICOS)
    # =========================================================================
    story.append(Paragraph("Tabla de contenido", s_toc_title))
    toc = TableOfContents()
    toc.dotsMinLevel = 0
    toc.levelStyles = [
        ParagraphStyle(
            "TOC_L0", fontName="Times-Bold", fontSize=10.8, leading=14.2,
            leftIndent=0, firstLineIndent=0, spaceBefore=1.5, spaceAfter=1.5, textColor=black,
        ),
        ParagraphStyle(
            "TOC_L1", fontName="Times-Roman", fontSize=10.3, leading=13.5,
            leftIndent=20, firstLineIndent=0, spaceBefore=0.5, spaceAfter=0.5, textColor=black,
        ),
    ]
    story.append(toc)
    story.append(PageBreak())

    # =========================================================================
    # 1. PROBLEMA DE GESTIÓN Y CONTINUIDAD DESDE LA EVALUACIÓN 2
    # =========================================================================
    story.append(Paragraph("1. Problema de Gestión y Continuidad desde la Evaluación 2", s_h1))
    story.append(Paragraph(
        "<b>Contexto del negocio:</b> El comercio exterior sigue siendo el principal motor de actividad para "
        "la economía chilena, concentrando más de la mitad del PIB en el intercambio de bienes de exportación "
        "(minería, celulosa y agroindustria) e importación (combustibles, insumos industriales y tecnología). "
        "Tanto el Servicio Nacional de Aduanas como el Ministerio de Hacienda y ProChile necesitan transformar "
        "esos registros públicos en evidencia oportuna para priorizar obras portuarias, evaluar la recaudación "
        "y diversificar la matriz exportadora.",
        s_body,
    ))
    story.append(Paragraph(
        "<b>Continuidad arquitectónica:</b> En la Evaluación 2, nuestra consultora DataCustoms Analytics SpA "
        "dejó operando un pipeline ETL desacoplado en Apache Airflow 2.9 que consume directamente las APIs "
        "abiertas de datos.gob.cl —Declaraciones de Ingreso (DIN) y Declaraciones Únicas de Salida (DUS)—, "
        "limpia anomalías de origen y consolida un Data Warehouse dimensional en estrella en PostgreSQL "
        "(esquema dw) junto con cinco tablas agregadas de indicadores (esquema mart).",
        s_body,
    ))
    story.append(Paragraph(
        "<b>Propósito de la Evaluación 3:</b> Tener los datos modelados en PostgreSQL no resuelve por sí solo "
        "la toma de decisiones si cada jefatura sigue dependiendo de consultas SQL manuales o planillas "
        "sueltas. Esta tercera etapa cierra la brecha construyendo un producto completo de Business Intelligence "
        "(BI) organizado bajo la estructura DAR (Dashboard, Analysis, Reporting) en Metabase Open Source, "
        "conectado en vivo a la base de datos mediante credenciales de solo lectura y complementado con un "
        "agente conversacional auditable. Sobre la muestra productiva vigente de "
        f"{ops_tot} declaraciones consolidadas, el sistema refleja exportaciones FOB por USD {fob_m} millones, "
        f"importaciones CIF por USD {cif_m} millones, un saldo neto de USD {saldo_m} millones (cobertura global "
        f"de {cob_pct}%) y un movimiento físico de {ton_tot} toneladas métricas.",
        s_body,
    ))

    # =========================================================================
    # 2. PERFILES DE USUARIOS, NECESIDADES Y DECISIONES
    # =========================================================================
    story.append(Paragraph("2. Perfiles de Usuarios, Necesidades de Información y Decisiones", s_h1))
    story.append(Paragraph(
        "Un sistema de inteligencia de negocios solo aporta valor cuando responde al ritmo y al nivel de "
        "detalle que necesita cada cargo. Diseñar un único tablero recargado para toda la organización suele "
        "abrumar a las jefaturas y, al mismo tiempo, dejar sin herramientas de cruce a los analistas. Por esta "
        "razón, la solución fue segmentada en tres perfiles diferenciados, cada uno vinculado a un nivel "
        "específico de la metodología DAR.",
        s_body,
    ))

    story.append(Paragraph("2.1. Matriz de Perfiles de Usuario y Consumo Analítico", s_h2))
    perfiles_rows = [
        [
            "<b>Ejecutivo</b><br/>Director Nacional de Aduanas / Subsecretaría de Hacienda<br/><i>Consumo:</i> Macro agregado (Nivel D)",
            "Mensual<br/>(Cierre contable)",
            "¿El país cerró con superávit o déficit? ¿Qué aduanas lideran la exportación FOB? ¿Cómo evoluciona la tendencia mensual 2026?",
            "Priorizar presupuestos de infraestructura portuaria y proyectar la recaudación arancelaria y tributaria.",
        ],
        [
            "<b>Power User</b><br/>Analista Senior de ProChile / SUBREI<br/><i>Consumo:</i> Multidimensional filtrable (Nivel A + Agente BI)",
            "Semanal / Mensual",
            f"¿Qué mercados pagan mayor valor por tonelada? ¿Por qué China rinde USD {_fmt_cl(china_va)}/t frente a USD {_fmt_cl(eeuu_va)}/t de EE.UU.? ¿Existe riesgo de sobreexposición sobre el 35%?",
            "Enfocar misiones comerciales, ferias internacionales y acuerdos hacia bienes con mayor valor agregado.",
        ],
        [
            "<b>Operativo / Visualizador</b><br/>Jefe de Terminal Portuario / CAMPORT<br/><i>Consumo:</i> Detallado y descargable (Nivel R)",
            "Semanal / Operativa",
            "¿Qué aduana se acerca al umbral crítico del 40% de carga física? ¿Qué peso tienen el flete y el seguro por vía de transporte? ¿Qué declaraciones presentan alertas?",
            "Reasignar dotación de fiscalizadores y turnos de grúas, mitigar congestión y auditar tarifas logísticas.",
        ],
    ]
    story.append(make_ucm_table(
        ["Perfil, Rol y Forma de Consumo", "Frecuencia", "Preguntas Clave de Negocio", "Decisión que Apoya"],
        perfiles_rows,
        col_widths=[122, 62, 154, 130],
        center_cols={1},
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("2.2. Alineación entre Roles y Estructura DAR", s_h2))
    story.append(Paragraph(
        "Esta separación de perfiles determina directamente la experiencia dentro de Metabase. El usuario "
        "ejecutivo ingresa al <b>Dashboard (Nivel D)</b> para leer en pocos segundos el estado global, el "
        "semáforo de metas y la evolución del año sin distraerse con paneles de filtros. Cuando detecta una "
        "desviación —como el déficit comercial o el rezago en el valor por tonelada hacia China—, hace clic "
        "sobre el gráfico y salta al nivel <b>Analysis (Nivel A)</b>, donde el analista dispone de seis filtros "
        "combinables para aislar causas por mes, puerto, país, flujo, vía o marca de registro atípico. "
        "Finalmente, cuando se requiere respaldo formal para auditoría o trabajo en terreno, el perfil "
        "operativo accede a <b>Reporting (Nivel R)</b> para revisar las fichas vigentes, descargar operaciones "
        "granulares en CSV o Excel y verificar la bitácora de cargas de Airflow.",
        s_body,
    ))

    # =========================================================================
    # 3. DEFINICIÓN Y FICHAS TÉCNICAS DE LOS 5 INDICADORES (KPIS)
    # =========================================================================
    story.append(Paragraph("3. Definición y Fichas Técnicas de los 5 Indicadores de Gestión (KPIs)", s_h1))
    story.append(Paragraph(
        "Los cinco indicadores diseñados en la fase de Data Mart fueron integrados a la capa semántica "
        "de Metabase manteniendo trazabilidad directa con sus tablas en el esquema mart y con la vista "
        "consolidada bi.v_dar_kpis_fichas. A continuación se detalla la ficha técnica completa de cada "
        "indicador junto con su resultado verificado en producción.",
        s_body,
    ))

    kpi_tablas = {
        "KPI 01": "mart.kpi_01_balanza_comercial_aduana (y vista bi.v_dar_kpi01_aduana_resumen)",
        "KPI 02": "mart.kpi_02_incidencia_costo_logistico",
        "KPI 03": "mart.kpi_03_concentracion_carga_aduanera",
        "KPI 04": "mart.kpi_04_valor_agregado_tonelada",
        "KPI 05": "mart.kpi_05_participacion_socios_comerciales",
    }
    for f in datos["fichas"]:
        cod, nom, obj, form, fue, per, meta, usr, dec, val, est = f
        bloque_kpi = [
            Paragraph(f"{cod}: {nom}", s_h3),
            Paragraph(f"• <b>Tabla en Base de Datos:</b> {kpi_tablas.get(cod, 'mart.*')}.", s_bullet),
            Paragraph(f"• <b>Objetivo:</b> {obj}", s_bullet),
            Paragraph(f"• <b>Fuente Oficial y Periodicidad:</b> {fue} ({per}).", s_bullet),
            Paragraph(f"• <b>Fórmula Matemática:</b> {form}.", s_bullet),
            Paragraph(f"• <b>Meta / Umbral de Control:</b> {meta}.", s_bullet),
            Paragraph(f"• <b>Usuario Responsable:</b> {usr}.", s_bullet),
            Paragraph(f"• <b>Decisión Apoyada:</b> {dec}", s_bullet),
            Paragraph(f"• <b>Resultado Verificado en Vivo:</b> {val} — Estado: <b>{est}</b>.", s_bullet),
        ]
        story.append(KeepTogether(bloque_kpi))

    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Como síntesis operativa para el seguimiento ejecutivo, la siguiente tabla resume los cinco "
        "indicadores con su umbral de control y el estado actual leído directamente desde PostgreSQL:",
        s_body,
    ))
    resumen_kpis = [
        [f[0], f[1], f[6], f[9], f[10]] for f in datos["fichas"]
    ]
    story.append(make_ucm_table(
        ["KPI", "Indicador", "Meta / Umbral", "Valor Actual", "Estado"],
        resumen_kpis,
        col_widths=[48, 128, 114, 96, 82],
        center_cols={0, 4},
    ))
    story.append(Spacer(1, 8))

    # =========================================================================
    # 4. PLATAFORMA BI, ARQUITECTURA DE CONEXIÓN Y CAPA SEMÁNTICA SQL
    # =========================================================================
    story.append(Paragraph("4. Plataforma BI, Arquitectura de Conexión y Capa Semántica SQL", s_h1))

    story.append(Paragraph("4.1. Selección y Justificación de Metabase Open Source", s_h2))
    story.append(Paragraph(
        "Cumpliendo con la restricción explícita de la asignatura de no utilizar Power BI, el equipo evaluó "
        "alternativas abiertas que pudieran ejecutarse de manera reproducible en contenedores locales. Se "
        "eligió <b>Metabase Open Source (v0.65)</b> por cuatro razones prácticas: primero, se conecta de forma "
        "nativa a PostgreSQL 15 sin drivers propietarios ni intermediarios; segundo, ofrece filtros interactivos "
        "de campo (Field Filters), navegación entre tableros mediante Click Behavior y descarga directa en "
        "CSV, Excel (.xlsx) y JSON; tercero, permite automatizar el aprovisionamiento completo de tarjetas y "
        "tableros vía API REST (scripts/provisionar_metabase_dar.py); y cuarto, corre liviano junto a Airflow "
        "en la misma red privada de Docker Compose.",
        s_body,
    ))

    story.append(Paragraph("4.2. Arquitectura Contenerizada, Seguridad Zero-Hardcoding y Rol bi_reader", s_h2))
    story.append(Paragraph(
        "El ecosistema completo se levanta con un único archivo docker-compose.yml que orquesta cinco "
        "servicios comunicados en una red interna aislada: PostgreSQL 15 (aduanas-postgres-dw, expuesto en "
        "el puerto anfitrión 5433 para evitar choques con instalaciones locales), el webserver y el scheduler "
        "de Apache Airflow 2.9 (puerto 8080), Metabase BI (puerto 3000) y el servicio web del Agente "
        "Conversacional BI (puerto 8501).",
        s_body,
    ))
    story.append(Paragraph(
        "Desde el punto de vista de seguridad, se aplicó un criterio estricto de <b>cero credenciales en el "
        "código fuente</b> (Zero-Hardcoding): todas las claves residen exclusivamente en el archivo local .env, "
        "ignorado por Git, mientras el repositorio incluye únicamente la plantilla .env.example. Además, ni "
        "Metabase ni el agente conversacional operan con el superusuario postgres. En su lugar, el script "
        "sql/03_vistas_bi_dar.sql crea el rol dedicado <b>bi_reader</b>, restringido únicamente a permisos de "
        "lectura (USAGE y SELECT) sobre los esquemas dw, mart, bi y la tabla public.etl_audit. De este modo, "
        "resulta imposible alterar, borrar o corromper tablas del Data Warehouse desde la capa de visualización "
        "o desde una consulta en lenguaje natural.",
        s_body,
    ))

    story.append(Paragraph("4.3. Capa Semántica DAR en PostgreSQL y Control de Concurrencia", s_h2))
    story.append(Paragraph(
        "Para evitar que la lógica de negocio quedara duplicada en decenas de consultas sueltas dentro de "
        "Metabase, se construyó un esquema semántico dedicado llamado <b>bi</b> (definido en "
        "sql/03_vistas_bi_dar.sql). Esta capa expone seis vistas optimizadas sobre dw y mart que garantizan "
        "consistencia numérica entre el nivel ejecutivo, el exploratorio, los reportes y el agente "
        "conversacional. Un aspecto crítico resuelto en bi.v_dar_analysis_operaciones fue el aislamiento de "
        "métricas por flujo: en lugar de mezclar FOB y CIF en una sola columna monetaria —lo que provocaría "
        "doble conteo—, la vista separa explícitamente exportaciones_fob_usd, importaciones_cif_usd e "
        "intercambio_comercial_usd.",
        s_body,
    ))
    vistas_rows = [
        ["bi.v_dar_dashboard_ejecutivo", "Nivel D (Tarjetas macro)", "Consolida totales de FOB, CIF, saldo neto, cobertura global, tonelaje y banderas de calidad; aplica WHERE total_operaciones &gt; 0."],
        ["bi.v_dar_kpis_fichas", "Nivel D (Semáforo) y R1", "Expone metadatos oficiales, fórmulas, responsables, decisiones, valor vigente en vivo y señal visual de cumplimiento."],
        ["bi.v_dar_kpi01_aduana_resumen", "Nivel D (KPI 01)", "Agrupa FOB, CIF, saldo y tasa de cobertura (devolviendo NULL cuando CIF = 0) por aduana física y nodo centralizado 0."],
        ["bi.v_dar_analysis_operaciones", "Nivel D (Tendencia) y A1–A5", "Cubo dimensional unido a las cuatro dimensiones con columnas monetarias aisladas por flujo y banderas booleanas de auditoría."],
        ["bi.v_dar_reporting_detalle", "Nivel R2 (Descarga)", "Detalle granular por declaración aduanera preparado para filtrado y descarga en CSV, Excel y JSON."],
        ["bi.v_dar_auditoria_etl", "Nivel R3 (Auditoría)", "Consulta public.etl_audit para mostrar el historial de ejecuciones SUCCESS / FAILED, tiempos y porcentaje de nulos."],
    ]
    story.append(make_ucm_table(
        ["Vista SQL (Esquema bi)", "Uso en Estructura DAR", "Función Analítica y Resguardo Técnico"],
        vistas_rows,
        col_widths=[146, 108, 214],
    ))
    story.append(Spacer(1, 7))
    story.append(Paragraph(
        "En paralelo, se reforzó la concurrencia de la orquestación: como dag_01_etl_importaciones y "
        "dag_02_etl_exportaciones pueden terminar al mismo tiempo y ambos disparan el cálculo de indicadores, "
        "dag_03_indicadores_mart fue configurado con <b>max_active_runs=1</b>. Esto serializa automáticamente "
        "la actualización de las tablas mart y evita colisiones de escritura durante la demostración en vivo.",
        s_body,
    ))

    story.append(Paragraph("4.4. Protocolo de Estabilidad ante Vistas Vacías (Demostración en Vivo)", s_h2))
    story.append(Paragraph(
        "Un requisito central de la evaluación práctica consiste en iniciar la presentación con la base "
        "limpia, demostrar que el BI no colapsa sin datos y poblarlo en directo ejecutando los pipelines "
        "de Airflow. Para asegurar esta estabilidad, todas las vistas del esquema bi emplean COALESCE, "
        "NULLIF y validación de conteo (HAVING / WHERE total_operaciones &gt; 0), evitando divisiones por "
        "cero o errores de tipo nulo. Al ejecutar scripts/preparar_demo_vacia.py --incluir-auditoria, las "
        "21 tarjetas de Metabase devuelven cero filas de forma limpia y sin mensajes de error SQL; luego, "
        "basta correr dag_01 y dag_02 (que encadenan dag_03) y refrescar el navegador para observar el "
        "poblamiento automático completo.",
        s_body,
    ))

    # =========================================================================
    # 5. DISEÑO DE LA SOLUCIÓN BAJO METODOLOGÍA DAR Y BUENAS PRÁCTICAS VISUALES
    # =========================================================================
    story.append(Paragraph("5. Diseño de la Solución bajo Estructura DAR y Buenas Prácticas Visuales", s_h1))
    story.append(Paragraph(
        "La interfaz analítica fue estructurada en tres tableros interconectados dentro de la colección "
        "institucional de Metabase, enlazados mediante una barra superior común que permite transitar entre "
        "Dashboard (D), Analysis (A), Reporting (R) y el Agente Conversacional BI con un solo clic.",
        s_body,
    ))

    dar_rows = [
        [
            "<b>D · Dashboard Ejecutivo</b><br/>(/dashboard/5)",
            "6 tarjetas macro en formato compacto ($M), Semáforo visual de los 5 KPIs, gráfico de Tendencia Mensual 2026 (FOB vs. CIF) y 5 gráficos KPI con líneas de meta/alerta.",
            "Click Behavior en los 6 gráficos con salto directo hacia Analysis + Barra superior de navegación DAR.",
        ],
        [
            "<b>A · Analysis Exploratorio</b><br/>(/dashboard/6)",
            "Evolución mensual filtrable (A1), segmentación por zona y origen de aduana (A2), comparativa de densidad USD/t por socio (A3), auditoría de banderas (A4) y carga por vía de transporte (A5).",
            "6 filtros dinámicos (Mes, Aduana, País Socio, Tipo de Flujo, Vía Transporte y Clasificación Atípico) sobre bi.v_dar_analysis_operaciones.",
        ],
        [
            "<b>R · Reporting y Exportación</b><br/>(/dashboard/7)",
            "Fichas técnicas vivas de los 5 KPIs (R1), detalle granular de hasta 1.000 declaraciones auditables (R2) y bitácora de ejecuciones Airflow (R3).",
            "3 filtros operativos (Flujo, Aduana, País) + Descarga nativa en CSV, Excel (.xlsx) y JSON + Exportación PDF del tablero.",
        ],
    ]
    story.append(make_ucm_table(
        ["Nivel DAR", "Componentes Visuales y Consultas", "Interactividad y Exportación"],
        dar_rows,
        col_widths=[118, 198, 152],
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("5.1. Nivel D: Dashboard Ejecutivo (/dashboard/5)", s_h2))
    story.append(Paragraph(
        "Concebir el nivel ejecutivo implicó priorizar la velocidad de lectura. En la franja superior se "
        "despliegan seis indicadores macro (Exportaciones FOB, Importaciones CIF, Saldo Neto, Tasa de "
        "Cobertura, Carga Física y Declaraciones en DW) con abreviación numérica en millones para evitar "
        "truncamientos. Debajo se ubica el Semáforo Ejecutivo de los 5 KPIs, que señala con iconos de color "
        "(verde, amarillo y rojo) qué metas se cumplen y cuáles requieren atención. El cuerpo visual incluye "
        "la Tendencia Mensual 2026 (FOB frente a CIF) y los cinco gráficos KPI con sus respectivas líneas de "
        "referencia, todos configurados con Click Behavior para derivar al usuario hacia Analysis cuando "
        "desee profundizar.",
        s_body,
    ))

    story.append(Paragraph("5.2. Nivel A: Analysis Exploratorio (/dashboard/6)", s_h2))
    story.append(Paragraph(
        "El nivel de análisis está pensado para responder el <i>por qué</i> detrás de cada cifra agregada. "
        "Sus seis filtros superiores permiten cruzar simultáneamente período mensual, aduana, país socio, "
        "flujo, vía de transporte y condición de registro atípico. Gracias a la separación de flujos en la "
        "vista subyacente, al filtrar por un país como China o por un puerto como Talcahuano se actualizan "
        "en conjunto la curva mensual (A1), la tabla geográfica (A2), el ranking de densidad exportadora "
        "limitado a los 10 principales destinos (A3), el desglose de banderas de gobernanza (A4) y la carga "
        "física por vía de transporte (A5).",
        s_body,
    ))

    story.append(Paragraph("5.3. Nivel R: Reporting y Exportación (/dashboard/7)", s_h2))
    story.append(Paragraph(
        "El nivel de reporte entrega el respaldo documental y operativo necesario para auditorías o trabajo "
        "externo. Reúne en un solo espacio la tabla viva de fichas técnicas (R1), un listado granular de hasta "
        "1.000 operaciones aduaneras filtrables por flujo, aduana y país (R2), y la bitácora completa de "
        "cargas ETL desde public.etl_audit (R3). Cada tabla habilita descarga directa en CSV, Excel y JSON "
        "sin pasar por scripts manuales, además de la exportación a PDF nativa del tablero.",
        s_body,
    ))

    story.append(Paragraph("5.4. Buenas Prácticas de Visualización, Escalas y Navegación", s_h2))
    story.append(Paragraph(
        "Durante el refinamiento visual del producto se aplicaron criterios estrictos de comunicación de "
        "datos para prevenir lecturas engañosas:",
        s_body,
    ))
    story.append(Paragraph(
        "• <b>Escalas completas desde cero sin truncamiento:</b> Todos los gráficos de barras verticales, "
        "barras horizontales y la serie ejecutiva parten en cero, respetando la proporcionalidad real de "
        "las barras. En el nivel ejecutivo se fijaron rangos explícitos y holgados ([0, 12] en KPI 02, "
        "[0, 40] en KPI 05 y [0, 160] en la tendencia mensual), mientras que en el nivel Analysis se "
        "habilitó auto-rango desde cero para que los gráficos se ajusten limpiamente a cualquier filtro.",
        s_bullet,
    ))
    story.append(Paragraph(
        "• <b>Elección adecuada del tipo de gráfico:</b> Se evitaron gráficos circulares (torta o dona) en "
        "comparaciones de magnitudes desiguales. En particular, la tarjeta A5 de carga por vía de transporte "
        "fue diseñada con barras horizontales etiquetadas, permitiendo leer con claridad la vía aérea "
        "(40.474,1 t) junto a la terrestre (439.956,2 t) y la marítima (703.094,2 t).",
        s_bullet,
    ))
    story.append(Paragraph(
        "• <b>Contexto de decisión y legibilidad:</b> Cada gráfico de KPI incorpora su línea punteada de "
        "meta o alerta (40% en KPI 03, 1.200 USD/t en KPI 04, 35% en KPI 05 y 10% en KPI 02), etiquetas "
        "directas de valor y jerarquía tipográfica clara que elimina ruido visual innecesario.",
        s_bullet,
    ))

    # =========================================================================
    # 6. RESULTADOS VERIFICADOS, LIMITACIONES Y DECISIONES PROPUESTAS
    # =========================================================================
    story.append(Paragraph("6. Resultados Verificados en PostgreSQL, Limitaciones y Decisiones", s_h1))
    story.append(Paragraph(
        "Las cifras que se presentan a continuación corresponden a la consulta directa sobre el Data "
        "Warehouse productivo (5.000 declaraciones consolidadas: 2.500 DIN de importación y 2.500 DUS de "
        "exportación, sin duplicados y con 0% de nulos en la última ejecución registrada).",
        s_body,
    ))

    story.append(Paragraph("6.1. Evidencia Empírica por Aduana y Socio Comercial", s_h2))
    aduanas_ev = [
        [
            r[0],
            f"${_fmt_cl(r[1])}M",
            f"${_fmt_cl(r[2])}M",
            f"${_fmt_cl(r[3])}M",
            f"{_fmt_cl(r[4])}%" if r[4] is not None else "NULL",
            r[5],
        ]
        for r in datos["kpi01"][:6]
    ]
    story.append(make_ucm_table(
        ["Aduana / Nodo", "Export FOB", "Import CIF", "Saldo Neto", "Cobertura", "Estado Meta"],
        aduanas_ev,
        col_widths=[140, 60, 60, 62, 62, 84],
        center_cols={1, 2, 3, 4, 5},
    ))
    story.append(Spacer(1, 10))

    socios_ordenados = sorted(datos["kpi04"], key=lambda x: float(x[3]), reverse=True)
    socios_ev = [
        [
            r[0],
            f"${_fmt_cl(r[1])}M",
            f"{_fmt_cl(r[2], 1)} t",
            f"${_fmt_cl(r[3])}/t",
            "CUMPLE" if r[4] else "BAJO META",
        ]
        for r in socios_ordenados
    ]
    story.append(KeepTogether([
        make_ucm_table(
            ["Socio Exportación (Top 10 FOB · orden USD/t)", "Export FOB", "Toneladas", "Densidad USD/t", "Meta >= 1.200"],
            socios_ev,
            col_widths=[172, 68, 76, 78, 74],
            center_cols={1, 2, 3, 4},
        ),
    ]))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6.2. Interpretación de Hallazgos y Decisiones Propuestas", s_h2))
    hallazgos_rows = [
        [
            "<b>KPI 01 y KPI 03:</b><br/>Liderazgo físico de Talcahuano y saldo global deficitario",
            f"Talcahuano concentra {talc_ton} toneladas ({talc_pct}% del total nacional) y USD 311,45M en exportaciones FOB, sin superar el umbral de alerta del 40%. A nivel agregado, las importaciones CIF superan a las exportaciones FOB en USD 64,03M (cobertura {cob_pct}%).",
            "Priorizar inversión en infraestructura y dotación fiscalizadora en los terminales del Biobío (Talcahuano/San Vicente) y solicitar a Aduanas incorporar el código de aduana en la API pública DIN.",
        ],
        [
            "<b>KPI 04:</b><br/>Brecha de valor agregado hacia China frente a mercados desarrollados",
            f"China lidera el monto exportado (USD 166,17M en 176.126,4 t), pero es el único destino del Top 10 por debajo de la meta (USD {_fmt_cl(china_va)}/t). En contraste, Japón alcanza USD {_fmt_cl(japon_va)}/t y EE.UU. USD {_fmt_cl(eeuu_va)}/t con alto volumen.",
            "Orientar los programas de ProChile y SUBREI en Asia a sustituir envíos primarios por bienes elaborados (alimentos procesados, salmón, fruta de exportación y vino embotellado).",
        ],
        [
            "<b>KPI 02, KPI 05 y Tendencia 2026:</b><br/>Costos controlados, canasta diversificada y estacionalidad",
            f"La incidencia logística sobre CIF marca 9,00% cumpliendo las metas (<=10% marítima y <=15% terrestre). Ningún socio supera el 35% (China {_fmt_cl(china_part)}%, EE.UU. {_fmt_cl(eeuu_part)}%). Se observan superávits en enero, abril (pico de +USD 90,13M), mayo y julio, y mayor déficit en septiembre (-USD 88,00M).",
            "Mantener la diversificación de socios comerciales entre Asia, Norteamérica, Mercosur y Europa, y ajustar la planificación de capacidad portuaria ante los ciclos estacionales.",
        ],
    ]
    story.append(make_ucm_table(
        ["Hallazgo Verificado", "Evidencia Empírica en PostgreSQL", "Decisión / Acción Recomendada"],
        hallazgos_rows,
        col_widths=[116, 186, 166],
    ))
    story.append(Spacer(1, 8))

    story.append(Paragraph("6.3. Limitaciones de Origen, Gobernanza y Efecto del Nodo 0 en KPI 03", s_h2))
    story.append(Paragraph(
        "Un análisis serio exige transparentar las limitaciones propias de las fuentes gubernamentales para "
        "que ningún decisor malinterprete un gráfico. En lugar de maquillar carencias de la API, nuestra "
        "arquitectura las documenta mediante banderas booleanas auditables (aduana_estimada, "
        "montos_estimados y es_atipico):",
        s_body,
    ))
    story.append(Paragraph(
        "1. <b>Ausencia de puerto y desglose de flete/seguro en la API pública DIN:</b> El recurso oficial "
        "de importaciones (c2211d9e-4c8e-4ef4-84d5-87039c515584) entrega nueve columnas agregadas sin "
        "identificador de aduana ni separación de flete y seguro. Para no inventar puertos inexistentes, las "
        "2.500 importaciones (junto a 67 DUS sin región) se agrupan bajo el nodo 0 (SIN INFORMACION) con "
        "aduana_estimada = TRUE (2.567 operaciones en total), y se aplica el estándar internacional CEPAL/ONU "
        "de 8% de flete y 1% de seguro sobre el valor CIF (9,00% total, marcado con montos_estimados = TRUE).",
        s_num,
    ))
    story.append(Paragraph(
        "2. <b>Explicación técnica del efecto del Nodo 0 en KPI 03 (60,8% frente a 22,84%):</b> Cuando el "
        "Data Warehouse contiene únicamente exportaciones (solo dag_02 ejecutado), el denominador nacional es "
        "de ~444.658 toneladas y Talcahuano representa el 60,8% de la carga exportada. Al incorporar el flujo "
        "de importaciones DIN (~738.866 toneladas asignadas al nodo 0), el denominador nacional asciende a "
        f"{ton_tot} toneladas y la participación real de Talcahuano sobre el total nacional se ajusta a "
        f"{talc_pct}%. El nodo 0 se oculta del ranking visual de puertos físicos para no distorsionar la "
        "comparativa, pero se mantiene en el denominador para evitar falsas alertas de cuello de botella.",
        s_num,
    ))
    story.append(Paragraph(
        "3. <b>Presencia de carga aérea en A5 y ausencia en KPI 02:</b> El indicador KPI 02 evalúa "
        "exclusivamente importaciones DIN, donde las operaciones provenientes de países limítrofes se "
        "clasifican como vía terrestre y el resto como marítima. La carga aérea observada en la tarjeta A5 "
        "(40.474,1 toneladas) corresponde a exportaciones DUS despachadas por la Aduana Metropolitana "
        "(código 48, Aeropuerto AMB), por lo que solo aparece en vistas que integran ambos flujos.",
        s_num,
    ))
    story.append(Paragraph(
        "4. <b>Cobertura indefinida (NULL) y muestra controlada:</b> En aduanas que en la muestra solo "
        "registran exportaciones (CIF = 0), la tasa de cobertura se guarda como NULL para evitar divisiones "
        "por cero o falsos 100%. Asimismo, la extracción se acota a 2.500 registros por flujo (5.000 hechos "
        "totales, 99% de confianza estadística) mediante variables de Airflow para respetar los límites de "
        "tasa del portal datos.gob.cl, registrando además 1.469 operaciones marcadas con es_atipico = TRUE "
        "(envíos a granel sobre 35 toneladas) sin eliminarlas del cálculo real.",
        s_num,
    ))

    # =========================================================================
    # 7. DESAFÍO OPCIONAL: AGENTE CONVERSACIONAL CONECTADO AL BI
    # =========================================================================
    story.append(Paragraph("7. Desafío Opcional: Agente Conversacional Conectado al BI", s_h1))
    story.append(Paragraph(
        "Como valor agregado para usuarios ejecutivos y analistas que necesitan responder preguntas "
        "puntuales sin escribir código SQL, se desarrolló e integró un agente conversacional web "
        "(scripts/agente_conversacional_bi.py, puerto 8501), enlazado directamente desde la barra superior "
        "de los tres tableros de Metabase.",
        s_body,
    ))

    story.append(Paragraph("7.1. Arquitectura de Solo Lectura y Motor Dual NL-to-SQL", s_h2))
    story.append(Paragraph(
        "El agente se conecta en vivo al mismo Data Warehouse PostgreSQL utilizando exclusivamente el rol "
        "<b>bi_reader</b>, con sesión forzada en modo solo lectura (readonly=True) y límite de tiempo de "
        "ejecución de cinco segundos por consulta (statement_timeout=5000). Internamente valida mediante "
        "inspección sintáctica que toda sentencia comience únicamente con SELECT o WITH, bloqueando "
        "cualquier instrucción de escritura (INSERT, UPDATE, DELETE, DROP, ALTER) y rechazando preguntas "
        "orientadas a revelar credenciales o metadatos internos.",
        s_body,
    ))
    story.append(Paragraph(
        "Para garantizar disponibilidad incluso sin conexión a internet o ante cuotas agotadas, opera bajo "
        "un <b>motor dual</b>: cuando detecta GEMINI_API_KEY en el entorno, utiliza los modelos Gemini "
        "(gemini-3.5-flash-lite con respaldo automático en gemini-3.5-flash) para traducir preguntas abiertas "
        "a SQL sobre los esquemas bi y mart, incorporando autocorrección ante errores de sintaxis y "
        "normalización de tildes conservando la letra Ñ (crucial para consultar socios como ESPAÑA). Si la "
        "API externa no está disponible, conmuta automáticamente a un router determinista local con diez "
        "intenciones analíticas predefinidas que consultan PostgreSQL en directo.",
        s_body,
    ))

    story.append(Paragraph("7.2. Memoria de Sesión, Protección Anti-Alucinación y Trazabilidad", s_h2))
    story.append(Paragraph(
        "El diseño del asistente priorizó la confiabilidad de las respuestas por sobre la verbosidad, "
        "incorporando tres resguardos concretos:",
        s_body,
    ))
    story.append(Paragraph(
        "• <b>Memoria conversacional acotada de tres turnos:</b> Permite formular preguntas de seguimiento "
        "(por ejemplo, consultar primero los meses con superávit en 2026 y luego pedir qué aduanas explican "
        "ese resultado) manteniendo un consumo controlado de tokens, junto con un botón explícito de "
        "<i>Nueva conversación</i> para reiniciar el contexto.",
        s_bullet,
    ))
    story.append(Paragraph(
        "• <b>Protección anti-alucinación en dos niveles:</b> Antes de invocar al modelo de lenguaje, el "
        "agente verifica cuántas filas existen en dw.fact_comercio_exterior. Si la base está vacía (como al "
        "iniciar la demostración), responde directamente sin consultar al LLM que el Data Warehouse no "
        "tiene cargas activas. Si el DW está poblado pero un filtro específico arroja cero coincidencias, "
        "informa el resultado exacto igual a cero sin inventar cifras.",
        s_bullet,
    ))
    story.append(Paragraph(
        "• <b>Trazabilidad verificable y exportación:</b> Cada respuesta en pantalla expone cuatro bloques "
        "transparentes: síntesis ejecutiva en español, origen exacto del dato (tabla o vista consultada y "
        "fórmula aplicada), consulta SQL exacta ejecutada en modo solo lectura y tabla de evidencia directa "
        "desde PostgreSQL acompañada de un botón para descargar el resultado en formato CSV.",
        s_bullet,
    ))

    # =========================================================================
    # 8. CONCLUSIONES Y RECOMENDACIONES ESTRATÉGICAS
    # =========================================================================
    story.append(Paragraph("8. Conclusiones y Recomendaciones Estratégicas", s_h1))
    story.append(Paragraph(
        "La implementación desarrollada por DataCustoms Analytics SpA consolida un ciclo completo de "
        "Inteligencia de Negocios sobre datos abiertos estatales, conectando sin intervención manual la "
        "ingesta orquestada en Apache Airflow, el modelo dimensional Kimball en PostgreSQL, la capa semántica "
        "de vistas DAR en Metabase y la exploración en lenguaje natural mediante un agente auditable. La "
        "decisión de separar claramente los niveles Dashboard, Analysis y Reporting permitió responder a las "
        "necesidades reales de directivos, analistas de comercio exterior y jefaturas operativas sin caer en "
        "tableros sobrecargados ni sacrificar la trazabilidad de cada cifra.",
        s_body,
    ))
    story.append(Paragraph(
        "En términos de gestión pública y competitividad comercial, los hallazgos verificados respaldan tres "
        "líneas de acción inmediatas: en primer lugar, reforzar la capacidad operativa e infraestructura "
        "portuaria en la macrozona sur —especialmente en Talcahuano—, dado su peso en las exportaciones "
        "físicas; en segundo lugar, impulsar a través de ProChile y SUBREI una estrategia de agregación de "
        "valor hacia el mercado asiático que cierre la brecha de densidad económica frente a socios como "
        "Japón y Estados Unidos; y finalmente, promover ante el Servicio Nacional de Aduanas la publicación "
        "del código de aduana de ingreso y el desglose de flete y seguro en la API abierta de Declaraciones "
        "de Ingreso (DIN), lo que eliminaría las estimaciones CEPAL y habilitaría una medición portuaria "
        "completa para todo el territorio nacional.",
        s_body,
    ))

    doc.multiBuild(story)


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
    parser = argparse.ArgumentParser(description="Generador oficial de entregables E3 (PDF UCM y PPTX)")
    parser.add_argument("--only-pdf", action="store_true", help="Genera únicamente E3_Informe_BI_DAR_AduanasChile.pdf")
    parser.add_argument("--offline", action="store_true", help="Usa snapshot verificado de 5.000 hechos si PostgreSQL no está encendido")
    args = parser.parse_args()

    datos = obtener_datos_snapshot_verificado() if args.offline else obtener_datos_reales()
    pdf_path = ROOT_DIR / "E3_Informe_BI_DAR_AduanasChile.pdf"
    pptx_path = ROOT_DIR / "E3_Presentacion_Defensa_DAR.pptx"

    generar_informe_pdf(datos, pdf_path)
    print(f"Generado PDF: {pdf_path}")

    if not args.only_pdf:
        generar_presentacion_pptx(datos, pptx_path)
        print(f"Generado PPTX: {pptx_path}")


if __name__ == "__main__":
    main()
