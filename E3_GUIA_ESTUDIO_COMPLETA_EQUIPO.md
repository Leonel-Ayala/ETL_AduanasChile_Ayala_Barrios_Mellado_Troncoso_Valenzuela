# GUÍA COMPLETA DE ESTUDIO DEL EQUIPO – EVALUACIÓN 3 (BI DAR + AGENTE)
**Proyecto:** Inteligencia de Negocios sobre Comercio Exterior – Servicio Nacional de Aduanas de Chile  
**Asignatura:** INF-522 Gestión Informática II | Universidad Católica del Maule  
**Integrantes:** Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela  
**Propósito de este documento:** Que los **5 integrantes dominen el 100%** de cada tarjeta, tabla, gráfico, KPI, cifra y decisión que se proyectará en la defensa (recordar que **Presentación Grupal 25% + Preguntas Individuales 35% = 60% de la nota**).

---

## 1. Glosario Esencial de Comercio Exterior (Base para las Preguntas Individuales)

| Concepto | Significado Exacto en el Proyecto |
| :--- | :--- |
| **DUS (Exportaciones)** | Declaración Única de Salida. Fuente pública `datos.gob.cl` (`f6fe6014-...`), `2.500` registros cargados por `dag_02_etl_exportaciones`. **Sí informa región/aduana de salida.** |
| **DIN (Importaciones)** | Declaración de Ingreso. Fuente pública `datos.gob.cl` (`c2211d9e-...`), `2.500` registros cargados por `dag_01_etl_importaciones`. **La API pública NO informa puerto de ingreso ni flete/seguro desglosado.** |
| **Valor FOB (`USD`)** | *Free On Board*: valor de la mercancía puesta a bordo en el puerto de embarque (sin incluir flete internacional ni seguro). Es la métrica oficial de **Exportaciones**. |
| **Valor CIF (`USD`)** | *Cost, Insurance and Freight*: valor FOB + Flete internacional + Seguro. Es la métrica oficial de **Importaciones**. |
| **Saldo Comercial (`FOB - CIF`)** | Si es positivo (`FOB >= CIF`) hay **Superávit Comercial**; si es negativo (`FOB < CIF`) hay **Déficit Comercial**. |
| **Tasa de Cobertura (`(FOB / CIF) × 100`)** | Indica qué porcentaje de las importaciones se financia con exportaciones. Meta: `>= 100%`. Si `CIF = 0` (aduana solo exportadora), vale **`NULL`** para evitar división por cero. |
| **Estándar CEPAL/ONU (`9,00%`)** | Como la API DIN solo entrega CIF total, en `src/transform.py` se estima flete = `8%` y seguro = `1%` (`9%` costo logístico, `91%` FOB estimado), marcando **`montos_estimados = TRUE`**. |
| **Nodo `0: SIN INFORMACION`** | Aduana asignada cuando la API no entrega código de puerto/región (todas las `2.500` DIN + `67` DUS sin región = `2.567` operaciones), marcada con **`aduana_estimada = TRUE`**. |
| **Rol `bi_reader`** | Usuario dedicado de PostgreSQL con permisos **exclusivos de `SELECT`** sobre `dw`, `mart`, `bi` y `public.etl_audit`. Metabase y el Agente BI jamás usan el superusuario `postgres`. |

---

## 2. Nivel D · `01. Dashboard Ejecutivo (D)` (`http://localhost:3000/dashboard/5`)

**¿Quién lo usa?** **Perfil 1 — Ejecutivo** (*Director Nacional de Aduanas / Subsecretaría de Hacienda*), consumo mensual macro, sin filtros técnicos complejos.  
**¿Qué decisión apoya?** Asignación presupuestaria en infraestructura portuaria y proyección de recaudación arancelaria/tributaria.  
**Navegación:** Barra superior DAR + *Click Behavior* en los **6 gráficos** para saltar directamente a `Analysis (A)`.

### 2.1. Las 6 Tarjetas Macro Superiores (`bi.v_dar_dashboard_ejecutivo`)

| Tarjeta en Pantalla | Valor Verificado | Qué significa exactamente |
| :--- | :---: | :--- |
| **Exportaciones FOB (M USD)** | **`$688.25 M`** | Suma real de `monto_fob_usd` de las `2.500` declaraciones de exportación (`DUS`). |
| **Importaciones CIF (M USD)** | **`$752.28 M`** | Suma real de `monto_cif_usd` de las `2.500` declaraciones de importación (`DIN`). |
| **Saldo Comercial Neto (M USD)** | **`-$64.03 M`** | `$688.25M - $752.28M`. Muestra un **déficit comercial neto** en la muestra consolidada Ene–Oct 2026. |
| **Tasa de Cobertura Global** | **`91.49%`** | `($688.25M / $752.28M) × 100`. Bajo la meta de `>= 100%` (señal de desviación). |
| **Carga Física Movilizada (Ton)** | **`1,183,524 t`** | Total de toneladas métricas movilizadas (`~444,658 t` exportadas + `~738,866 t` importadas). |
| **Declaraciones en DW** | **`5,000`** | Total exacto de hechos únicos en `dw.fact_comercio_exterior` (`2.500` DIN + `2.500` DUS; `0` duplicados). |

### 2.2. Tabla `Semáforo Ejecutivo de los 5 KPIs y Metas` (`bi.v_dar_kpis_fichas`)

Resume en 1 segundo los 5 indicadores con señal visual (**`🟢 CUMPLE`**, **`🟡 MIXTO`**, **`🔴 DESVIACIÓN`**):
- **KPI 01 (`🔴 DESVIACIÓN (DÉFICIT)`):** `91.49% Cobertura Nacional` vs meta `>= 100.0%`.
- **KPI 02 (`🟢 CUMPLE`):** `9.00% sobre CIF` vs meta `Marítima <= 10.0%, Aérea <= 18.0%, Terrestre/Otros <= 15.0%`.
- **KPI 03 (`🟢 CUMPLE (< 40%)`):** `TALCAHUANO (22.84%)` vs meta `<= 40.0%` (0 alertas de cuello de botella).
- **KPI 04 (`🟡 MIXTO (Ver Analysis)`):** `109 de 126 países >= 1.200 USD/t`, pero el principal destino en volumen (**China**) está bajo meta (`943.47 USD/t`).
- **KPI 05 (`🟢 CUMPLE (< 35%)`):** `CHINA (16.98%)` vs límite `<= 35.0%` (canasta comercial diversificada).

### 2.3. Los 6 Gráficos del Dashboard Ejecutivo

1. **`KPI 01 · Exportaciones FOB por Aduana (M USD)`** *(Barras horizontales `row` desde `0`, vista `bi.v_dar_kpi01_aduana_resumen`)*
   - **Qué muestra:** Los 10 puertos/aduanas físicas reales (`codigo_aduana > 0`) ordenados de mayor a menor exportación FOB: **Talcahuano (`$311.45M`)**, **Metropolitana (`$139.17M`)**, **San Antonio (`$92.16M`)**, **Valparaíso (`$86.89M`)**, **Puerto Montt (`$36.94M`)**, Coquimbo (`$8.31M`), Antofagasta (`$4.68M`), Iquique (`$1.96M`), Punta Arenas (`$1.77M`), Arica (`$1.33M`).
   - **Por qué no muestra barras de importación:** Porque las importaciones DIN no informan puerto en la API y se consolidan en el **Nodo `0`** (`$752.28M CIF`), que se visualiza en las tarjetas macro y en la tabla `A2` para no distorsionar los puertos reales.
   - **Decisión:** Priorizar inversión en terminales exportadores del Biobío (Talcahuano/San Vicente) y solicitar a Aduanas publicar el código de aduana en la API DIN.

2. **`KPI 03 · Concentración de Carga por Aduana (%)`** *(Barras horizontales `row`, meta línea punteada **`Alerta: 40%`**, tabla `mart.kpi_03_concentracion_carga_aduanera`)*
   - **Fórmula:** `(Toneladas Aduana Física / Toneladas Nacionales Totales) × 100`, excluyendo `codigo_aduana = 0` del ranking visual.
   - **Qué muestra:** **Talcahuano `22.84%`** (`270.352,08 t`), **San Antonio `5.26%`** (`62.276,13 t`), **Metropolitana `3.69%`**, **Valparaíso `3.23%`**, **Puerto Montt `1.21%`**, Antofagasta `0.77%`, Coquimbo `0.31%`, Arica `0.14%`. **0 alertas > 40%**.
   - **¡CLAVE PARA LA DEFENSA! ¿Por qué Talcahuano marca `60,8%` cuando solo corre `dag_02` (Exportaciones) y baja a `22,84%` cuando corren ambos DAGs?**
     - Con solo exportaciones, el denominador nacional es `~444.658 t` → `270.352 / 444.658 = 60,8%` (las 8 aduanas suman `~99,6%`).
     - Al cargar las `2.500` importaciones DIN (`~738.866 t` en `codigo_aduana = 0`), el denominador sube a **`1.183.524,45 t`** (`2,66x` mayor) → `270.352 / 1.183.524 = 22,84%`. El **`62,45%`** que no aparece en las barras físicas corresponde a la carga DIN del nodo `0`, que **se conserva en el denominador** para no sobreestimar falsamente a Talcahuano.

3. **`KPI 04 · Densidad de Valor Exportado (USD/Ton)`** *(Barras horizontales `row`, meta línea punteada **`Meta: 1.200 USD/t`**, tabla `mart.kpi_04_valor_agregado_tonelada`)*
   - **Fórmula:** `Monto FOB Exportado USD / Toneladas Exportadas` (solo `tipo_flujo = 'EXPORTACION'`).
   - **¡CLAVE PARA LA DEFENSA! ¿Por qué `JAPON` aparece número 1 arriba y `CHINA` abajo?**
     - Este gráfico **NO ordena por volumen ni por monto total vendido** (ese es `KPI 05`). Toma los **Top 10 socios exportadores por monto FOB** y los **ordena de mayor a menor valor por tonelada (`USD/Ton`)** para ver quién paga más valor agregado por kilo:

     | Puesto en Gráfico | País Destino | Export FOB | Toneladas | Densidad (`USD/Ton`) | Cumple Meta (`>= 1.200`) |
     | :---: | :--- | ---: | ---: | ---: | :---: |
     | **1** | **JAPON** | `$14.88M` | `4.844,8 t` | **`3.071,39`** | ✅ CUMPLE (envíos de alto valor/kg) |
     | **2** | **ITALIA** | `$13.94M` | `4.623,9 t` | **`3.015,34`** | ✅ CUMPLE |
     | **3** | **CANADA** | `$16.98M` | `6.689,7 t` | **`2.537,69`** | ✅ CUMPLE |
     | **4** | **BRASIL** | `$36.38M` | `15.143,5 t` | **`2.402,15`** | ✅ CUMPLE |
     | **5** | **COREA DEL SUR** | `$25.52M` | `11.891,5 t` | **`2.145,71`** | ✅ CUMPLE |
     | **6** | **ESTADOS UNIDOS** | `$152.24M` | `72.214,8 t` | **`2.108,16`** | ✅ CUMPLE (gran volumen + valor agregado) |
     | **7** | **COLOMBIA** | `$17.94M` | `8.842,6 t` | **`2.028,76`** | ✅ CUMPLE |
     | **8** | **MEXICO** | `$27.49M` | `18.421,6 t` | **`1.492,11`** | ✅ CUMPLE |
     | **9** | **ESPAÑA** | `$19.22M` | `15.507,6 t` | **`1.239,13`** | ✅ CUMPLE (al límite) |
     | **10** | **CHINA** | **`$166.17M`** | **`176.126,4 t`** | **`943,47`** | ❌ **BAJO META** (commodities masivos) |

   - **Hallazgo y Decisión:** China es el mayor comprador en monto (`$166.17M`) y volumen (`176k t`), pero es el **único del Top 10 bajo la meta de `1.200 USD/t`** (cobre en bruto/celulosa). **ProChile / SUBREI** debe focalizar misiones comerciales hacia Asia para agregar valor (alimentos procesados, salmón, vino embotellado).

4. **`KPI 05 · Participación de Socios Comerciales (%)`** *(Barras horizontales `row`, rango `[0, 40]`, alerta **`Alerta: 35%`**, tabla `mart.kpi_05_participacion_socios_comerciales`)*
   - **Fórmula:** `((FOB Export + CIF Import País) / Intercambio Total Nacional) × 100`.
   - **Qué muestra:** **China `16.98%`** (`$244.67M`), **Estados Unidos `15.80%`** (`$227.65M`), **Brasil `13.19%`** (`$189.98M`), **Argentina `12.62%`** (`$181.83M`), México `2.59%`, España `2.58%`, Perú `2.18%`, Alemania `2.12%`, Corea del Sur `1.82%`, Paraguay `1.75%`.
   - **Lectura:** Ningún socio se acerca al umbral crítico de sobreexposición (`35%`) → **0 alertas**, demostrando una canasta diversificada.

5. **`KPI 02 · Costo Logístico sobre CIF (%)`** *(Barras verticales `bar`, rango `[0, 12]`, meta **`Meta <= 10%`**, tabla `mart.kpi_02_incidencia_costo_logistico`)*
   - **Fórmula:** `((Flete USD + Seguro USD) / CIF USD) × 100` sobre importaciones (`DIN`).
   - **Qué muestra:** **`MARITIMA` `9.00%`** (`$556.81M` CIF, `$50.11M` flete+seguro) y **`TERRESTRE` `9.00%`** (`$195.46M` CIF, `$17.59M` flete+seguro). Ambas cumplen sus metas (`<= 10%` marítima, `<= 15%` terrestre).
   - **¡CLAVE PARA LA DEFENSA! ¿Por qué solo salen `MARITIMA` y `TERRESTRE` aquí, pero en `A5` sí sale `AEREA`?**
     - Porque `KPI 02` mide **solo Importaciones DIN** (`WHERE tipo_flujo = 'IMPORTACION'`). En `src/transform.py`, como la API DIN no trae aduana (`codigo_aduana = 0`), las importaciones desde países vecinos (Argentina, Perú, Bolivia) se clasifican como `TERRESTRE` y las del resto del mundo como `MARITIMA`. En cambio, la carga **`AEREA` (`40.474 t`)** proviene de **Exportaciones DUS** despachadas por `Aduana 48 (METROPOLITANA / Aeropuerto AMB)`, por eso sí aparece en `A5` (que junta ambos flujos).

6. **`Tendencia Mensual 2026: Exportaciones FOB vs Importaciones CIF (M USD)`** *(Líneas `line`, rango `[0, 160]`, vista `bi.v_dar_analysis_operaciones`)*
   - **Qué muestra:** Evolución mensual de enero (`2026-01`) a octubre (`2026-10`) cumpliendo explícitamente el requisito *"tendencias"* de la pauta en Nivel D.
   - **Meses con Superávit (`FOB > CIF`):** **Enero** (`$149.15M` vs `$78.68M` → `+$70.47M`), **Abril** (`$133.50M` vs `$43.37M` → **`+$90.13M`**, mayor superávit del año), **Mayo** (`+$6.70M`) y **Julio** (`+$2.84M`).
   - **Meses con Déficit (`CIF > FOB`):** Febrero, Marzo, Junio, Agosto, **Septiembre** (`$25.68M` vs `$113.68M` → **`-$88.00M`**, mayor déficit) y Octubre.

---

## 3. Nivel A · `02. Analysis Exploratorio (A)` (`http://localhost:3000/dashboard/6`)

**¿Quién lo usa?** **Perfil 2 — Power User** (*Analista Senior de Inteligencia Comercial en ProChile / SUBREI*), consumo semanal/mensual para investigar **causas** de variaciones y desviaciones.  
**Filtros interactivos (6 *Field Filters* conectados a las 5 tarjetas `A1`–`A5`):** `Mes`, `Aduana`, `País Socio`, `Tipo de Flujo`, `Vía Transporte`, `Clasificación Atípico`.

1. **`A1 · Evolución Mensual 2026: Exportaciones FOB vs Importaciones CIF`** *(Líneas `line`, auto-rango para adaptarse a filtros)*
   - Misma serie temporal que Nivel D, pero **dinámica**: si filtras por `País Socio = CHINA` o `Aduana = TALCAHUANO`, puedes ver exactamente en qué mes cayó o subió ese socio/puerto.
2. **`A5 · Carga Movilizada por Vía de Transporte (Ton)`** *(Barras horizontales `row` desde `0` — reemplaza gráfico de torta por buena práctica visual)*
   - **Cifras totales:** **`MARITIMA` `703.094,2 t`** (`59,4%`), **`TERRESTRE` `439.956,2 t`** (`37,2%`), **`AEREA` `40.474,1 t`** (`3,4%`). Usar barras horizontales con etiquetas permite leer claramente la vía aérea (`40k t`), algo que una torta distorsionaría.
3. **`A3 · Comparativa de Socios: Densidad Exportadora (USD/Ton)`** *(Barras horizontales `row`, `LIMIT 10`, filtro `tipo_flujo = 'EXPORTACION'`, línea `Meta: 1.200 USD/t`)*
   - Permite filtrar `KPI 04` por **Mes**, **Aduana** o **Atípicos** para ver si la baja densidad de China (`943,47 USD/t`) ocurre todo el año o solo en un puerto específico (ej. Talcahuano).
4. **`A2 · Segmentación por Zona Geográfica y Origen de Aduana`** *(Tabla resumen con flujos aislados `exportaciones_fob_usd` e `importaciones_cif_usd`)*
   - **Cifras verificadas:**
     - `OTRA | Estimada / Centralizada`: **`2.567 ops`** (`739.502,46 t`, `$3.58M` FOB, `$752.28M` CIF) → son las **`2.500` DIN** sin puerto + **`67` DUS** cuya región venía en blanco en la API.
     - `SUR | Aduana Directa`: `903 ops` (`284.622,65 t`, `$348.39M` FOB) → liderada por Talcahuano y Puerto Montt.
     - `CENTRO | Aduana Directa`: `1.410 ops` (`144.099,42 t`, `$318.22M` FOB) → Metropolitana, San Antonio y Valparaíso.
     - `NORTE | Aduana Directa`: `100 ops` (`15.001,41 t`, `$16.28M` FOB) → Coquimbo, Antofagasta, Iquique, Arica.
     - `AUSTRAL | Aduana Directa`: `20 ops` (`298,51 t`, `$1.77M` FOB) → Punta Arenas.
   - **Nota de calidad:** La suma de `Export FOB` da exactamente **`$688.25M`** y la suma de `Import CIF` da **`$752.28M`** (cero doble conteo).
5. **`A4 · Auditoría de Gobernanza: Atípicos y Estimaciones Normativas`** *(Tabla con `intercambio_comercial_usd` sin doble conteo)*
   - **Cifras verificadas:**
     - `IMPORTACION | Operación Normal | Estándar CEPAL (8%+1%)`: `1.825 ops` | `9.754,79 t` | `$107.90M`
     - `EXPORTACION | Operación Normal | Monto Directo`: `1.706 ops` | `13.753,63 t` | `$118.15M`
     - `EXPORTACION | Atípico (Outlier) | Monto Directo`: `794 ops` | `430.936,98 t` | `$570.10M`
     - `IMPORTACION | Atípico (Outlier) | Estándar CEPAL (8%+1%)`: `675 ops` | `729.079,04 t` | `$644.37M`
   - **¡CLAVE PARA LA DEFENSA! ¿Por qué `1.469` registros son "Atípicos" y concentran gran parte del monto?**
     - En `src/transform.py`, marcamos `es_atipico = TRUE` cuando un bulto unitario supera **`35.000 kg`** (35 t, límite de un contenedor marítimo de 40 pies), cuando el ratio `USD/kg` es extremo o cuando la declaración supera `$25M USD`. En Chile, la minería (concentrado de cobre), celulosa y combustibles se declaran a granel por miles de toneladas. **No los borramos** porque eliminaríamos la columna vertebral económica del país; los **etiquetamos con una bandera booleana** para que el analista pueda filtrar *"Operación Normal"* vs *"Atípico (Outlier)"* con un clic.

---

## 4. Nivel R · `03. Reporting y Exportación (R)` (`http://localhost:3000/dashboard/7`)

**¿Quién lo usa?** **Perfil 3 — Usuario Operativo / Visualizador** (*Jefe de Terminal Portuario / CAMPORT*), consumo semanal/operativo con necesidad de respaldo granular y descarga.  
**Filtros (3):** `Tipo de Flujo`, `Aduana`, `País Socio` (aplicados sobre `R2`).  
**Exportación:** Al pasar el cursor sobre la esquina superior derecha de cualquier tabla → **Descargar CSV / Excel (`.xlsx`) / JSON**, y menú `⋯` del dashboard → **Exportar como PDF**.

1. **`R1 · Fichas Oficiales de los 5 KPIs`** (`bi.v_dar_kpis_fichas`): Muestra en vivo las 5 filas con `Código`, `Indicador`, `Objetivo`, `Fórmula SQL`, `Fuente`, `Periodicidad`, `Meta / Umbral`, `Usuario Responsable`, `Decisión que Apoya`, `Valor Actual` y `Estado`. **Es tu comodín en el Punto 2 de la demo obligatoria** cuando el profesor elija un KPI al azar.
2. **`R2 · Detalle Granular de Operaciones Aduaneras`** (`bi.v_dar_reporting_detalle`, hasta `1.000` filas): Nivel de declaración individual (`codigo_operacion`, fecha, aduana, país, vía, toneladas, FOB, flete, seguro, CIF y banderas booleanas), filtrable y descargable a Excel/CSV.
3. **`R3 · Bitácora de Auditoría ETL en Vivo`** (`bi.v_dar_auditoria_etl` → `public.etl_audit`): Evidencia auditable de cada corrida ejecutada en Airflow (`dag_01`, `dag_02`, `dag_03`), con duración en segundos, filas leídas/cargadas, `% nulos` y estado (`SUCCESS` / `FAILED`).

---

## 5. Agente Conversacional BI (`http://localhost:8501`, +1 pt opcional)

- **Conexión segura:** Se conecta en vivo a PostgreSQL mediante el rol **`bi_reader` (`readonly=True`, `statement_timeout=5000`)**, bloqueando cualquier comando de escritura (`INSERT/DELETE/DROP/TRUNCATE/PG_ROLES`) y bloqueando peticiones sobre contraseñas, `.env` o llaves Fernet.
- **Motor dual:** Con `GEMINI_API_KEY` en `.env` usa **`gemini-3.5-flash-lite`** (con autocorrección SQL vía `gemini-3.5-flash`, regla de booleanos `TRUE`/`FALSE` y normalización de tildes manteniendo `Ñ`); sin internet o sin cuota cae al **router local determinista** de 10 intenciones verificables.
- **Anti-alucinación:** Si la BD está vacía (`0` hechos antes del ETL), **no llama a Gemini** e informa estado vacío; si un filtro devuelve `0` coincidencias en BD poblada (ej. alertas >40%), informa con precisión `0` filas verificadas sin inventar datos.
- **Memoria de 3 turnos + CSV:** Recuerda hasta 3 turnos (`Memoria: X/3 turnos`, botón `Nueva conversación`) y permite exportar la evidencia tabular con **`Descargar CSV`**.
- **Secuencia recomendada para lucirse en vivo (3 preguntas encadenadas):**
  1. *"¿En qué meses de 2026 Chile tuvo superávit comercial (exportaciones FOB mayores que importaciones CIF) y de cuánto fue el saldo en cada uno?"*
  2. *"De esos meses con superávit, ¿cuál tuvo el mayor saldo positivo y qué aduana lideró?"*
  3. *"En ese mes pico y en esa aduana, ¿cuáles fueron los 3 principales países?"*

---

## 6. Top 10 Preguntas Trampa que Pueden Hacer los Docentes (Estudiar Todos)

1. **¿Por qué no usaron Power BI?** → Está explícitamente prohibido en la pauta (Instrucción 6). Elegimos **Metabase Open Source** (sugerido en el Ítem 6), corre en Docker en la misma red privada de PostgreSQL y permite aprovisionamiento reproducible por código.
2. **¿Cómo garantizan que el BI no falle cuando las tablas parten vacías?** → Todas las vistas en `sql/03_vistas_bi_dar.sql` usan `COALESCE`, `NULLIF` y `WHERE total_operaciones > 0`, devolviendo `0` filas limpias sin errores de división por cero.
3. **¿Por qué Japón está primero en `KPI 04` y `A3`, si China es nuestro principal socio?** → Porque `KPI 04` mide **densidad económica (`USD/Ton`)** ordenada de mayor a menor (Japón paga `3.071 USD/t` en envíos de alto valor por kilo), mientras `KPI 05` mide **participación en intercambio total** donde China es #1 (`16,98%`). China queda al final de `KPI 04` (`943 USD/t`) porque compra grandes volúmenes de materias primas.
4. **¿Por qué Talcahuano marca `60,8%` cuando solo corre `dag_02` y baja a `22,84%` con ambos DAGs?** → Porque al cargar las importaciones DIN (`~739k t` en `codigo_aduana = 0`), el denominador nacional crece de `445k t` a `1,18M t`. Mantenemos el total nacional en el denominador para no inflar falsamente a Talcahuano y excluimos el nodo `0` del ranking físico.
5. **¿Por qué en `KPI 01` la cobertura de Talcahuano y Valparaíso aparece como `NULL`?** → Porque en la muestra de la API pública las importaciones DIN no traen código de puerto (`CIF = 0` en los puertos individuales). Poner `0%` o `100%` sería matemáticamente falso; `NULL` respeta rigor contable.
6. **¿Por qué en `KPI 02` solo aparecen `MARITIMA` y `TERRESTRE` (`9,00%`), mientras en `A5` sí aparece `AEREA`?** → `KPI 02` evalúa solo **importaciones DIN** (que por estándar CEPAL aplican `8%` flete + `1%` seguro = `9%` sobre vías Marítima y Terrestre). La carga `AEREA` (`40.474 t`) de `A5` proviene de **exportaciones DUS** por Aduana Metropolitana (`48`).
7. **¿Por qué `A2` muestra `2.567` operaciones en `OTRA / Estimada` si las importaciones son `2.500`?** → Son las `2.500` importaciones DIN sin puerto + `67` exportaciones DUS (`$3.58M` FOB) cuya región de origen venía vacía en la API estatal.
8. **¿Por qué no borraron los `1.469` registros marcados como `Atípico` en `A4`?** → Porque en comercio exterior chileno los embarques a granel (cobre, celulosa, combustibles) superan las `35 toneladas` por declaración (regla de detección). Eliminarlos destruiría el volumen real; marcarlos con `es_atipico = TRUE` permite analizarlos o filtrarlos con transparencia.
9. **¿Cómo evitaron doble conteo entre FOB y CIF y problemas si corren `dag_01` y `dag_02` a la vez?** → En `bi.v_dar_analysis_operaciones` creamos columnas aisladas (`exportaciones_fob_usd`, `importaciones_cif_usd`, `intercambio_comercial_usd`), y en `dag_03_indicadores_mart` fijamos `max_active_runs=1` para serializar el recálculo SQL sin colisiones de `TRUNCATE`.
10. **¿Cómo aseguran la ciberseguridad en Metabase y en el Agente Conversacional?** → Cero credenciales en Git (solo `.env` ignorado y `.env.example` vacío), conexión vía rol **`bi_reader` solo lectura**, validación regex `SELECT`/`WITH`, timeout de 5 segundos y guardrail que bloquea peticiones de contraseñas o variables de entorno.
