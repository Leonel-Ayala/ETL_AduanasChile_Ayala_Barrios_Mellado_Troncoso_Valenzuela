-- ==============================================================================
-- VISTAS ANALÍTICAS PARA ESTRUCTURA DAR (Dashboard, Analysis, Reporting)
-- Evaluación 3 - INF-522 | Business Intelligence con Metabase sobre PostgreSQL
-- ==============================================================================
-- Principios de diseño:
-- 1. Conexión directa en vivo al Data Warehouse (dw) y Data Mart (mart).
-- 2. Seguridad ante "Vistas Vacías" para demostración en vivo: todas las vistas
--    devuelven 0 filas cuando dw.fact_comercio_exterior está vacío, evitando
--    errores de división por cero o alertas en Metabase previo a ejecutar el ETL.
-- 3. Cero credenciales embebidas en el script SQL.
-- ==============================================================================

CREATE SCHEMA IF NOT EXISTS bi;

-- ------------------------------------------------------------------------------
-- NIVEL D (DASHBOARD): Resumen Ejecutivo Nacional (1 fila cuando hay datos)
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_dashboard_ejecutivo AS
WITH hechos AS (
    SELECT
        COUNT(*) AS total_operaciones,
        COUNT(*) FILTER (WHERE tipo_flujo = 'EXPORTACION') AS total_exportaciones_reg,
        COUNT(*) FILTER (WHERE tipo_flujo = 'IMPORTACION') AS total_importaciones_reg,
        COALESCE(SUM(CASE WHEN tipo_flujo = 'EXPORTACION' THEN monto_fob_usd ELSE 0 END), 0) AS total_fob_usd,
        COALESCE(SUM(CASE WHEN tipo_flujo = 'IMPORTACION' THEN monto_cif_usd ELSE 0 END), 0) AS total_cif_usd,
        COALESCE(SUM(peso_toneladas), 0) AS total_toneladas,
        COUNT(*) FILTER (WHERE es_atipico) AS registros_atipicos,
        COUNT(*) FILTER (WHERE aduana_estimada) AS registros_aduana_estimada,
        COUNT(*) FILTER (WHERE montos_estimados) AS registros_montos_estimados,
        MAX(fecha_carga_dw) AS fecha_ultima_carga
    FROM dw.fact_comercio_exterior
),
kpi_log AS (
    SELECT COALESCE(ROUND(AVG(pct_costo_logistico), 2), 0) AS incidencia_logistica_promedio_pct
    FROM mart.kpi_02_incidencia_costo_logistico
),
kpi_conc AS (
    SELECT
        COALESCE(MAX(pct_concentracion), 0) AS max_concentracion_aduana_pct,
        COUNT(*) FILTER (WHERE alerta_cuello_botella) AS alertas_cuello_botella
    FROM mart.kpi_03_concentracion_carga_aduanera
),
kpi_soc AS (
    SELECT
        COALESCE(MAX(pct_participacion), 0) AS max_participacion_socio_pct,
        COUNT(*) FILTER (WHERE alerta_sobreexposicion) AS alertas_sobreexposicion
    FROM mart.kpi_05_participacion_socios_comerciales
),
kpi_va AS (
    SELECT
        COUNT(*) FILTER (WHERE tipo_flujo = 'EXPORTACION') AS total_paises_export,
        COUNT(*) FILTER (WHERE tipo_flujo = 'EXPORTACION' AND cumple_meta) AS paises_valor_agregado
    FROM mart.kpi_04_valor_agregado_tonelada
)
SELECT
    h.total_operaciones,
    h.total_exportaciones_reg,
    h.total_importaciones_reg,
    h.total_fob_usd,
    h.total_cif_usd,
    (h.total_fob_usd - h.total_cif_usd) AS saldo_comercial_usd,
    CASE
        WHEN h.total_fob_usd >= h.total_cif_usd THEN 'SUPERÁVIT'
        ELSE 'DÉFICIT'
    END AS estado_balanza_nacional,
    CASE
        WHEN h.total_cif_usd > 0 THEN ROUND((h.total_fob_usd / h.total_cif_usd) * 100.0, 2)
        ELSE NULL
    END AS tasa_cobertura_global_pct,
    ROUND(h.total_toneladas, 2) AS total_toneladas,
    kl.incidencia_logistica_promedio_pct,
    kc.max_concentracion_aduana_pct,
    kc.alertas_cuello_botella,
    ks.max_participacion_socio_pct,
    ks.alertas_sobreexposicion,
    kva.paises_valor_agregado,
    kva.total_paises_export,
    h.registros_atipicos,
    h.registros_aduana_estimada,
    h.registros_montos_estimados,
    h.fecha_ultima_carga
FROM hechos h
CROSS JOIN kpi_log kl
CROSS JOIN kpi_conc kc
CROSS JOIN kpi_soc ks
CROSS JOIN kpi_va kva
WHERE h.total_operaciones > 0;

-- ------------------------------------------------------------------------------
-- NIVEL D & R: Fichas Técnicas y Estado en Vivo de los 5 KPIs
-- Permite verificar fórmula, fuente, usuario responsable y decisión en el BI
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_kpis_fichas AS
WITH base_check AS (
    SELECT COUNT(*) AS n FROM dw.fact_comercio_exterior
),
k1 AS (
    SELECT
        ROUND(
            (COALESCE(SUM(exportaciones_fob_usd), 0) / NULLIF(SUM(importaciones_cif_usd), 0)) * 100.0,
            2
        )::TEXT || '% Cobertura Nacional' AS valor_actual,
        CASE
            WHEN COALESCE(SUM(exportaciones_fob_usd), 0) >= COALESCE(SUM(importaciones_cif_usd), 0)
            THEN 'CUMPLE'
            ELSE 'DESVIACIÓN (DÉFICIT)'
        END AS estado_meta,
        MAX(fecha_calculo) AS fecha_calculo
    FROM mart.kpi_01_balanza_comercial_aduana
),
k2 AS (
    SELECT
        COALESCE(ROUND(AVG(pct_costo_logistico), 2), 0)::TEXT || '% sobre CIF' AS valor_actual,
        CASE
            WHEN BOOL_AND(cumple_meta) THEN 'CUMPLE'
            ELSE 'DESVIACIÓN'
        END AS estado_meta,
        MAX(fecha_calculo) AS fecha_calculo
    FROM mart.kpi_02_incidencia_costo_logistico
),
k3 AS (
    SELECT
        (SELECT nombre_aduana || ' (' || pct_concentracion::TEXT || '%)'
         FROM mart.kpi_03_concentracion_carga_aduanera
         ORDER BY toneladas_aduana DESC LIMIT 1) AS valor_actual,
        CASE
            WHEN COALESCE(SUM(CASE WHEN alerta_cuello_botella THEN 1 ELSE 0 END), 0) = 0
            THEN 'CUMPLE (< 40%)'
            ELSE 'ALERTA CONGESTIÓN'
        END AS estado_meta,
        MAX(fecha_calculo) AS fecha_calculo
    FROM mart.kpi_03_concentracion_carga_aduanera
),
k4 AS (
    SELECT
        COUNT(*) FILTER (WHERE cumple_meta)::TEXT || ' de ' || COUNT(*)::TEXT || ' países >= 1.200 USD/t' AS valor_actual,
        'MIXTO (Ver Analysis)' AS estado_meta,
        MAX(fecha_calculo) AS fecha_calculo
    FROM mart.kpi_04_valor_agregado_tonelada
    WHERE tipo_flujo = 'EXPORTACION'
),
k5 AS (
    SELECT
        (SELECT nombre_pais || ' (' || pct_participacion::TEXT || '%)'
         FROM mart.kpi_05_participacion_socios_comerciales
         ORDER BY intercambio_total_usd DESC LIMIT 1) AS valor_actual,
        CASE
            WHEN COALESCE(SUM(CASE WHEN alerta_sobreexposicion THEN 1 ELSE 0 END), 0) = 0
            THEN 'CUMPLE (< 35%)'
            ELSE 'ALERTA SOBREEXPOSICIÓN'
        END AS estado_meta,
        MAX(fecha_calculo) AS fecha_calculo
    FROM mart.kpi_05_participacion_socios_comerciales
)
SELECT * FROM (
    SELECT
        'KPI 01'::VARCHAR(10) AS codigo_kpi,
        'Balanza Comercial y Cobertura por Aduana'::TEXT AS nombre_kpi,
        'Medir el superávit o déficit comercial (FOB - CIF) por aduana para priorizar inversiones en infraestructura.'::TEXT AS objetivo,
        'Saldo USD = FOB Export - CIF Import | Cobertura % = (FOB / CIF) * 100'::TEXT AS formula,
        'API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_01_balanza_comercial_aduana'::TEXT AS fuente,
        'MENSUAL'::VARCHAR(30) AS periodicidad,
        'Cobertura >= 100.0% (Superávit comercial)'::TEXT AS meta_umbral,
        'Director Nacional de Aduanas / Ministerio de Hacienda (Perfil: Ejecutivo)'::TEXT AS usuario_responsable,
        'Asignación presupuestaria en infraestructura portuaria y evaluación recaudatoria regional.'::TEXT AS decision_apoyada,
        k1.valor_actual,
        k1.estado_meta,
        k1.fecha_calculo
    FROM k1
    UNION ALL
    SELECT
        'KPI 02',
        'Incidencia del Costo Logístico sobre Valor CIF',
        'Evaluar el sobrecosto de flete y seguro sobre el valor CIF según vía de transporte.',
        'Incidencia % = ((Flete USD + Seguro USD) / CIF USD) * 100',
        'API datos.gob.cl - Aduanas (DIN) -> mart.kpi_02_incidencia_costo_logistico',
        'MENSUAL',
        'Marítima <= 10.0%, Aérea <= 18.0%, Terrestre/Otros <= 15.0%',
        'Jefe de Logística Portuaria / CAMPORT (Perfil: Operativo / Visualizador)',
        'Optimización de rutas de transporte y negociación de tarifas logísticas internacionales.',
        k2.valor_actual,
        k2.estado_meta,
        k2.fecha_calculo
    FROM k2
    UNION ALL
    SELECT
        'KPI 03',
        'Índice de Concentración Logística por Aduana',
        'Detectar cuellos de botella operacionales midiendo el % del tonelaje nacional por aduana física.',
        'Concentración % = (Toneladas Aduana / Toneladas Nacionales) * 100',
        'API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_03_concentracion_carga_aduanera',
        'MENSUAL',
        'Concentración <= 40.0% por aduana (Alerta de cuello de botella si > 40%)',
        'Jefe de Operaciones Aduaneras / Director Regional (Perfil: Operativo)',
        'Redistribución de personal fiscalizador, grúas y contingencia ante congestión de terminales.',
        k3.valor_actual,
        k3.estado_meta,
        k3.fecha_calculo
    FROM k3
    UNION ALL
    SELECT
        'KPI 04',
        'Densidad de Valor Económico por Tonelada',
        'Comparar el valor FOB por tonelada exportada para distinguir materias primas de bienes de valor agregado.',
        'USD/Ton = Monto FOB USD / Peso Toneladas',
        'API datos.gob.cl - Aduanas (DUS) -> mart.kpi_04_valor_agregado_tonelada',
        'MENSUAL',
        'Exportaciones >= 1.200 USD/Ton (Bienes procesados / agroindustria)',
        'Analista de Inteligencia Comercial - ProChile / SUBREI (Perfil: Power User)',
        'Focalización de misiones comerciales y subsidios hacia mercados y productos de alto valor agregado.',
        k4.valor_actual,
        k4.estado_meta,
        k4.fecha_calculo
    FROM k4
    UNION ALL
    SELECT
        'KPI 05',
        'Participación y Dependencia por Socio Comercial',
        'Evaluar diversificación comercial de Chile y alertar sobreexposición con un único país.',
        'Participación % = ((FOB Export + CIF Import País) / Intercambio Total Nacional) * 100',
        'API datos.gob.cl - Aduanas (DIN y DUS) -> mart.kpi_05_participacion_socios_comerciales',
        'MENSUAL',
        'Ningún socio comercial debe superar el 35.0% del intercambio total',
        'Analista Senior SUBREI / Ministerio de Hacienda (Perfil: Power User / Ejecutivo)',
        'Estrategia de apertura de nuevos tratados comerciales para mitigar riesgos geopolíticos.',
        k5.valor_actual,
        k5.estado_meta,
        k5.fecha_calculo
    FROM k5
) fichas
WHERE (SELECT n FROM base_check) > 0;

-- ------------------------------------------------------------------------------
-- NIVEL D & A: Resumen KPI 01 por Aduana (Acumulado del período, limpio)
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_kpi01_aduana_resumen AS
SELECT
    a.codigo_aduana,
    CASE
        WHEN a.codigo_aduana = 0 THEN '0 - IMPORTACIONES CENTRALIZADAS (SIN PUERTO EN API)'
        ELSE a.nombre_aduana
    END AS nombre_aduana,
    a.zona_geografica,
    SUM(k.exportaciones_fob_usd) AS exportaciones_fob_usd,
    SUM(k.importaciones_cif_usd) AS importaciones_cif_usd,
    SUM(k.saldo_comercial_usd) AS saldo_comercial_usd,
    CASE
        WHEN SUM(k.importaciones_cif_usd) > 0 THEN
            ROUND((SUM(k.exportaciones_fob_usd) / SUM(k.importaciones_cif_usd)) * 100.0, 2)
        ELSE NULL
    END AS tasa_cobertura_pct,
    CASE
        WHEN SUM(k.saldo_comercial_usd) >= 0 THEN 'SUPERÁVIT'
        ELSE 'DÉFICIT'
    END AS estado_balanza,
    CASE
        WHEN SUM(k.importaciones_cif_usd) = 0 THEN 'NODO EXPORTADOR PURO'
        WHEN SUM(k.exportaciones_fob_usd) >= SUM(k.importaciones_cif_usd) THEN 'CUMPLE META (>=100%)'
        ELSE 'DÉFICIT (<100%)'
    END AS estado_meta
FROM mart.kpi_01_balanza_comercial_aduana k
JOIN dw.dim_aduana a ON a.codigo_aduana = k.codigo_aduana
GROUP BY a.codigo_aduana, a.nombre_aduana, a.zona_geografica;

-- ------------------------------------------------------------------------------
-- NIVEL A (ANALYSIS): Cubo Analítico Exploratorio con Filtros y Banderas
-- Permite cruzar Tiempo, Aduana, País, Vía, Flujo y Banderas de Gobernanza
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_analysis_operaciones AS
SELECT
    t.anio,
    t.mes,
    t.nombre_mes,
    t.trimestre,
    t.semestre,
    f.tipo_flujo,
    a.codigo_aduana,
    CASE
        WHEN a.codigo_aduana = 0 THEN 'SIN INFORMACION (CENTRALIZADO)'
        ELSE a.nombre_aduana
    END AS nombre_aduana,
    a.zona_geografica,
    p.codigo_pais,
    p.nombre_pais,
    p.continente_region,
    v.codigo_via_transporte,
    v.nombre_via_transporte,
    CASE WHEN f.aduana_estimada THEN 'Estimada / Centralizada' ELSE 'Aduana Directa' END AS origen_aduana,
    CASE WHEN f.montos_estimados THEN 'Estándar CEPAL (8%+1%)' ELSE 'Monto Directo' END AS origen_montos,
    CASE WHEN f.es_atipico THEN 'Atípico (Outlier)' ELSE 'Operación Normal' END AS clasificacion_atipico,
    f.aduana_estimada,
    f.montos_estimados,
    f.peso_estimado,
    f.es_atipico,
    COUNT(*) AS cantidad_operaciones,
    ROUND(SUM(f.peso_toneladas), 4) AS toneladas_totales,
    ROUND(SUM(f.monto_fob_usd), 2) AS monto_fob_usd,
    ROUND(SUM(f.monto_flete_usd), 2) AS monto_flete_usd,
    ROUND(SUM(f.monto_seguro_usd), 2) AS monto_seguro_usd,
    ROUND(SUM(f.monto_cif_usd), 2) AS monto_cif_usd,
    ROUND(SUM(f.costo_logistico_usd), 2) AS costo_logistico_usd,
    ROUND(SUM(f.monto_fob_usd) / NULLIF(SUM(f.peso_toneladas), 0), 2) AS usd_por_tonelada,
    ROUND((SUM(f.costo_logistico_usd) / NULLIF(SUM(f.monto_cif_usd), 0)) * 100.0, 2) AS pct_incidencia_logistica,
    ROUND(SUM(CASE WHEN f.tipo_flujo = 'EXPORTACION' THEN f.monto_fob_usd ELSE 0 END), 2) AS exportaciones_fob_usd,
    ROUND(SUM(CASE WHEN f.tipo_flujo = 'IMPORTACION' THEN f.monto_cif_usd ELSE 0 END), 2) AS importaciones_cif_usd,
    ROUND(SUM(CASE WHEN f.tipo_flujo = 'EXPORTACION' THEN f.monto_fob_usd ELSE f.monto_cif_usd END), 2) AS intercambio_comercial_usd
FROM dw.fact_comercio_exterior f
JOIN dw.dim_tiempo t ON t.id_tiempo = f.id_tiempo
JOIN dw.dim_aduana a ON a.id_aduana = f.id_aduana
JOIN dw.dim_pais p ON p.id_pais = f.id_pais
JOIN dw.dim_via_transporte v ON v.id_via_transporte = f.id_via_transporte
GROUP BY
    t.anio, t.mes, t.nombre_mes, t.trimestre, t.semestre,
    f.tipo_flujo,
    a.codigo_aduana, a.nombre_aduana, a.zona_geografica,
    p.codigo_pais, p.nombre_pais, p.continente_region,
    v.codigo_via_transporte, v.nombre_via_transporte,
    f.aduana_estimada, f.montos_estimados, f.peso_estimado, f.es_atipico;

-- ------------------------------------------------------------------------------
-- NIVEL R (REPORTING): Detalle Granular Auditable para Descarga CSV/Excel
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_reporting_detalle AS
SELECT
    f.codigo_operacion,
    f.tipo_flujo,
    t.fecha AS fecha_operacion,
    t.anio,
    t.mes,
    t.nombre_mes,
    a.codigo_aduana,
    a.nombre_aduana,
    a.zona_geografica,
    p.nombre_pais,
    p.continente_region,
    v.nombre_via_transporte,
    f.cantidad_bultos,
    f.peso_bruto_kg,
    f.peso_toneladas,
    f.monto_fob_usd,
    f.monto_flete_usd,
    f.monto_seguro_usd,
    f.monto_cif_usd,
    f.costo_logistico_usd,
    f.aduana_estimada,
    f.montos_estimados,
    f.peso_estimado,
    f.es_atipico,
    f.fecha_carga_dw
FROM dw.fact_comercio_exterior f
JOIN dw.dim_tiempo t ON t.id_tiempo = f.id_tiempo
JOIN dw.dim_aduana a ON a.id_aduana = f.id_aduana
JOIN dw.dim_pais p ON p.id_pais = f.id_pais
JOIN dw.dim_via_transporte v ON v.id_via_transporte = f.id_via_transporte;

-- ------------------------------------------------------------------------------
-- TRAZABILIDAD ETL: Vista de Auditoría de Ejecuciones (para demostrar estabilidad)
-- ------------------------------------------------------------------------------
CREATE OR REPLACE VIEW bi.v_dar_auditoria_etl AS
SELECT
    id_audit,
    dag_id,
    run_id,
    fuente,
    fecha_inicio,
    fecha_fin,
    duracion_seg,
    filas_leidas,
    filas_cargadas,
    porcentaje_nulos,
    estado,
    mensaje_error
FROM public.etl_audit
ORDER BY id_audit DESC;
