# GUION COMPLETO DE DEFENSA – EVALUACIÓN 3 (BI DAR + DEMO EN VIVO)
**Asignatura:** INF-522 Gestión Informática II | Universidad Católica del Maule  
**Herramienta BI:** Metabase Open Source v0.65 (Docker, puerto `3000`) + PostgreSQL 15 + Apache Airflow 2.9  
**Integrantes:** Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela  
**Duración objetivo:** **9 min 30 seg** (dentro del rango `8–10 minutos` sugerido en la pauta + preguntas individuales)  
**Ponderación clave:** **Presentación grupal (25%) + Preguntas individuales (35%) = 60% de la nota en vivo** (+1,0 pt desafío opcional Agente Conversacional).

---

## 1. Checklist Obligatorio ANTES de Entrar a la Presentación (¡Crítico!)

La pauta exige explícitamente: *"al momento de presentar, todas las vistas del BI deben estar vacías"*. Ejecutar en este orden exacto antes de proyectar:

1. Verificar que Docker Desktop y los 5 contenedores estén activos (`docker ps`):
   - `aduanas-postgres-dw` (`5433:5432`)
   - `aduanas-airflow-webserver` (`8080`) y `aduanas-airflow-scheduler`
   - `aduanas-metabase-bi` (`3000`)
   - `aduanas-bi-agent` (`8501`)
2. **Vaciar la base de datos antes de proyectar:**
   ```powershell
   python scripts/preparar_demo_vacia.py --incluir-auditoria
   ```
3. Dejar abiertas **3 pestañas en el navegador** (y el PowerPoint `E3_Presentacion_Defensa_DAR.pptx` en pantalla completa):
   - **Pestaña 1:** Metabase Dashboard D (`http://localhost:3000/dashboard/5`) mostrando *"No results"* en todas las tarjetas (`0` filas, `0` errores SQL).
   - **Pestaña 2:** Apache Airflow (`http://localhost:8080`) listo para disparar `dag_01_etl_importaciones` y `dag_02_etl_exportaciones`.
   - **Pestaña 3:** Agente Conversacional BI (`http://localhost:8501`) mostrando `PostgreSQL en vivo · 0 hechos cargados`.

---

## 2. Distribución Equilibrada de Slides, Tiempos y Responsables

| Slide | Tema de la Lámina | Responsable | Tiempo | Qué ocurre en pantalla |
| :---: | :--- | :--- | :---: | :--- |
| **1–2** | Portada · Problema de Gestión y Continuidad E2 → E3 | **Leonel Ayala** | 1:00 | Presentación del equipo, salto del DW de E2 a BI DAR y justificación de Metabase (sin Power BI). |
| **3** | 3 Perfiles de Usuarios, Consumo y Decisiones | **Luis Barrios** | 0:50 | Ejecutivo (D), Power User (A + Agente), Operativo/Visualizador (R + descarga). |
| **4–5** | Arquitectura BI, Capa SQL `bi.*` y Catálogo de 5 KPIs | **Héctor Valenzuela** | 1:30 | Flujo Docker, rol `bi_reader` solo lectura, cero secretos, 6 vistas `bi.*`, `max_active_runs=1` y tabla de 5 KPIs. |
| **6** | **DEMO 1:** Vistas Vacías (`0` filas) → ETL en Vivo | **Leonel Ayala** | 1:20 | Mostrar Metabase vacío → Disparar `dag_01` y `dag_02` en Airflow → Refrescar Metabase poblado en vivo. |
| **7** | **DEMO 2A:** Nivel D (Dashboard Ejecutivo) → Click a Analysis | **Alan Troncoso** | 1:20 | 6 tarjetas macro, semáforo `🟢/🟡/🔴`, Tendencia 2026, escalas desde 0, Click Behavior hacia Nivel A y 6 filtros. |
| **8** | **DEMO 2B:** Nivel A (banderas/flujos) → Nivel R (Reporting) | **Leonardo Mellado** | 1:10 | `A2`/`A4` sin doble conteo, salto a Nivel R (`R1` fichas vivas, `R2` descarga CSV/XLSX, `R3` `etl_audit`). |
| **9** | Hallazgos Reales Verificados y Limitaciones | **Leonardo Mellado** | 0:55 | Talcahuano (`22,84%` vs `60,8%` por Nodo `0`), China (`$943,47/t`) vs Japón/EE.UU. y `9%` CEPAL. |
| **10** | **DEMO 3:** Agente Conversacional BI (+1 pt) | **Leonel Ayala** | 1:00 | Consulta en lenguaje natural + pregunta de seguimiento (memoria 3 turnos), SQL `SELECT`, origen y CSV. |
| **11–12** | Conclusiones, Lecciones y Cierre (`GRACIAS`) | **Luis Barrios** | 0:30 | Síntesis de valor estratégico, lecciones de operación BI y apertura a preguntas. |

---

## 3. Guion Literal Palabra por Palabra (Slide 1 a Slide 12)

### SLIDE 1 y SLIDE 2 — Portada, Problema de Gestión y Continuidad E2 → E3
- **Habla:** **Leonel Ayala** (`1:00 min`)
- **Acción en pantalla:** Proyectar Slide 1 (Portada) y pasar a Slide 2 tras presentar al equipo.
- **Guion exacto:**
  > *"Buenos días profesores Natalia Morales y Sebastián Farías. Somos el equipo de DataCustoms Analytics: Luis Barrios, Leonardo Mellado, Alan Troncoso, Héctor Valenzuela y quien les habla, Leonel Ayala. Hoy presentamos nuestra solución de Business Intelligence para la Evaluación 3, aplicada al comercio exterior del Servicio Nacional de Aduanas de Chile."*
  >
  > *(Pasa a Slide 2)*
  >
  > *"En la Evaluación 2 dejamos funcionando un pipeline ETL desacoplado en Apache Airflow que extrae declaraciones reales de importación DIN y exportación DUS desde datos.gob.cl, las limpia y las carga en un Data Warehouse Kimball en PostgreSQL junto con cinco tablas de indicadores. Sin embargo, tener los datos en la base no resuelve el problema de gestión si los decisores siguen dependiendo de consultas manuales o planillas sueltas.*
  >
  > *En esta Evaluación 3 cerramos esa brecha construyendo un producto de BI conectado en vivo a PostgreSQL bajo la metodología DAR —Dashboard, Analysis y Reporting— usando Metabase Open Source en Docker, respetando la exclusión de Power BI, sin archivos exportados manualmente y sin credenciales en el código. Ahora le doy el pase a Luis, quien explicará los perfiles de usuario que guiaron el diseño."*

---

### SLIDE 3 — Perfiles de Usuarios, Consumo y Decisiones
- **Habla:** **Luis Barrios** (`0:50 min`)
- **Acción en pantalla:** Proyectar Slide 3 señalando las tres tarjetas de perfiles.
- **Guion exacto:**
  > *"Gracias Leonel. Para no caer en un tablero único sobrecargado, diseñamos la solución en torno a tres perfiles concretos de usuario, cada uno con un nivel DAR específico:*
  >
  > *Primero, el perfil **Ejecutivo** —el Director Nacional de Aduanas o la Subsecretaría de Hacienda—, que consume información macro al cierre mensual en el **Nivel D (Dashboard)** para saber si existe superávit o déficit global, qué aduanas lideran y cómo evoluciona la tendencia 2026, apoyando decisiones de presupuesto portuario y recaudación.*
  >
  > *Segundo, el **Power User** —un analista senior de ProChile o SUBREI—, que trabaja semanal o mensualmente en el **Nivel A (Analysis)** y en el **Agente Conversacional**, cruzando seis filtros para investigar por qué China rinde menos valor por tonelada que Estados Unidos o Japón, y así enfocar misiones comerciales hacia bienes con mayor valor agregado.*
  >
  > *Y tercero, el **Usuario Operativo o Visualizador** —un jefe de terminal portuario o CAMPORT—, que necesita el detalle auditable del **Nivel R (Reporting)** para monitorear congestión bajo el umbral del 40%, revisar costos logísticos y descargar registros en CSV o Excel para gestión en terreno. Dejo ahora a Héctor con la arquitectura y los cinco KPIs."*

---

### SLIDE 4 y SLIDE 5 — Arquitectura BI, Capa SQL y Catálogo de 5 KPIs
- **Habla:** **Héctor Valenzuela** (`1:30 min`)
- **Acción en pantalla:** Proyectar Slide 4 (diagrama de flujo) y luego pasar a Slide 5 (tabla de 5 KPIs).
- **Guion exacto:**
  > *"Gracias Luis. En la lámina 4 se observa cómo fluyen los datos de punta a punta dentro de una misma red privada de Docker Compose: las APIs de datos.gob.cl ingresan por Apache Airflow hacia las capas raw, staging, dw y mart en PostgreSQL 15.*
  >
  > *Para la capa de BI creamos el esquema semántico `bi` en `sql/03_vistas_bi_dar.sql`, con seis vistas que centralizan los cálculos y aíslan las columnas `exportaciones_fob_usd`, `importaciones_cif_usd` e `intercambio_comercial_usd` para evitar cualquier doble conteo. Además, ni Metabase ni el Agente usan el superusuario `postgres`: ambos se conectan mediante el rol dedicado `bi_reader`, restringido únicamente a permisos `SELECT`, con todas las claves aisladas en `.env`. Y en Airflow configuramos `dag_03_indicadores_mart` con `max_active_runs=1` para serializar el recálculo si los flujos de importación y exportación terminan al mismo tiempo.*
  >
  > *(Pasa a Slide 5)*
  >
  > *Sobre esa capa servimos los cinco indicadores de gestión verificables: **KPI 01** de Balanza Comercial y Cobertura por Aduana con meta de cobertura mayor o igual al 100%; **KPI 02** de Incidencia del Costo Logístico sobre CIF con meta menor o igual al 10% en vía marítima; **KPI 03** de Concentración de Carga con umbral de alerta sobre el 40%; **KPI 04** de Densidad de Valor Exportado con meta de 1.200 dólares por tonelada; y **KPI 05** de Participación de Socios con alerta de sobreexposición sobre el 35%. Ahora volvemos con Leonel para la primera demostración en vivo."*

---

### SLIDE 6 — DEMO EN VIVO PARTE 1: Vistas Vacías (`0` filas) → ETL en Vivo
- **Habla:** **Leonel Ayala** (`1:20 min`)
- **Acción en pantalla:**
  1. Mostrar brevemente Slide 6.
  2. Cambiar a **Pestaña 1 (Metabase `/dashboard/5`)**: mostrar todas las tarjetas en *"No results"* (`0` filas, sin errores SQL).
  3. Cambiar a **Pestaña 2 (Airflow `localhost:8080`)**: disparar `dag_01_etl_importaciones` y `dag_02_etl_exportaciones` (que gatillan automáticamente `dag_03_indicadores_mart`).
  4. Esperar a que finalicen en verde (`SUCCESS`), volver a **Pestaña 1 (Metabase)** y presionar **Refrescar** para mostrar las 5.000 operaciones y todos los gráficos poblándose en vivo.
- **Guion exacto:**
  > *"Cumpliendo el protocolo de demostración obligatoria, todas las vistas de nuestro BI están completamente vacías. Como pueden ver en Metabase, las 21 tarjetas devuelven cero filas de manera limpia, sin errores de división por cero ni excepciones SQL, gracias a que nuestras vistas `bi.*` aplican `COALESCE`, `NULLIF` y control de conteo.*
  >
  > *(Cambia a Airflow y dispara `dag_01` y `dag_02`)*
  >
  > *Ahora disparamos en tiempo real los DAGs de importaciones DIN y exportaciones DUS en Airflow. Mientras extraen las 2.500 declaraciones por flujo —5.000 en total—, ambos encadenan automáticamente a `dag_03_indicadores_mart`, que recalcula las cinco tablas del Data Mart de forma serializada.*
  >
  > *(Cuando quedan en verde, vuelve a Metabase y presiona refrescar)*
  >
  > *Refrescamos el navegador en Metabase y vemos cómo el tablero ejecutivo se puebla al instante desde PostgreSQL: 688,25 millones en exportaciones FOB, 752,28 millones en importaciones CIF, saldo neto de -64,03 millones, 91,49% de cobertura y 5.000 declaraciones únicas. Le doy el pase a Alan para recorrer el Nivel D y el salto hacia Analysis."*

---

### SLIDE 7 — DEMO EN VIVO PARTE 2A: Nivel D (Dashboard Ejecutivo) → Nivel A (Analysis)
- **Habla:** **Alan Troncoso** (`1:20 min`)
- **Acción en pantalla:**
  1. Mostrar Slide 7 brevemente o trabajar directamente en **Metabase `/dashboard/5`**.
  2. Señalar las 6 tarjetas macro, el **Semáforo Ejecutivo (`🟢/🟡/🔴`)**, la **Tendencia Mensual 2026** y los 5 gráficos KPI (ejes desde `0` y líneas de meta/alerta).
  3. Hacer **clic en un gráfico** (ej. `KPI 04` o `KPI 01`) para demostrar el **Click Behavior** saltando directamente a **Nivel A (`/dashboard/6`)**.
  4. Aplicar 1 o 2 filtros en Nivel A (ej. `País Socio = CHINA` o `Aduana = TALCAHUANO`) y mostrar cómo se recalculan `A1`, `A3` y `A5`.
- **Guion exacto:**
  > *"Gracias Leonel. Aquí en el **Nivel D (Dashboard Ejecutivo)** priorizamos que un directivo entienda el estado del país en menos de diez segundos: arriba tenemos las seis tarjetas macro en formato compacto, seguidas del Semáforo Ejecutivo que resume los cinco KPIs con señales visuales de cumplimiento —rojo en cobertura por el déficit global, amarillo mixto en valor agregado y verde en costos logísticos, concentración y diversificación.*
  >
  > *Aplicamos buenas prácticas de visualización: todas las barras y la tendencia mensual 2026 parten en cero sin escalas truncadas, evitamos gráficos circulares en magnitudes comparativas y cada KPI incorpora su línea punteada de meta o alerta.*
  >
  > *(Hace clic en un gráfico para saltar a Nivel A `/dashboard/6`)*
  >
  > *Cuando el ejecutivo detecta una alerta —por ejemplo, China bajo la meta de 1.200 dólares por tonelada—, hace clic directamente sobre el gráfico y navega al **Nivel A (Analysis Exploratorio)**. Aquí el Power User cuenta con seis filtros combinables: Mes, Aduana, País Socio, Tipo de Flujo, Vía de Transporte y Registros Atípicos.*
  >
  > *(Aplica filtro `País Socio = CHINA` o `Aduana = TALCAHUANO`)*
  >
  > *Al filtrar, se actualizan en conjunto la serie mensual `A1`, el ranking de densidad exportadora `A3` y las barras horizontales por vía de transporte `A5`. Ahora Leonardo continuará con las tablas de auditoría, el Nivel R y los hallazgos."*

---

### SLIDE 8 y SLIDE 9 — DEMO EN VIVO PARTE 2B (Nivel R) + Hallazgos y Limitaciones
- **Habla:** **Leonardo Mellado** (`2:05 min` totales: `1:10` demo Nivel R + `0:55` Slide 9)
- **Acción en pantalla:**
  1. En **Nivel A (`/dashboard/6`)**, señalar brevemente `A2` (zonas y origen de aduana con flujos aislados) y `A4` (banderas de gobernanza).
  2. Hacer clic en la barra superior **`R: Reporting y Descarga`** (`/dashboard/7`).
  3. Mostrar `R1` (Fichas oficiales vivas de los 5 KPIs), `R2` (Detalle granular con el botón de descarga **CSV / Excel `.xlsx` / JSON**) y `R3` (Bitácora `etl_audit` con la corrida recién ejecutada en vivo).
  4. Volver al PowerPoint en **Slide 9 (Hallazgos y Limitaciones)**.
- **Guion exacto:**
  > *"Gracias Alan. Antes de pasar a Reporting, en Analysis destacamos `A2` y `A4`, que separan los flujos FOB y CIF sin doble conteo y transparentan nuestras banderas de gobernanza: aduana estimada, montos estimados y registros atípicos.*
  >
  > *(Hace clic en la barra superior hacia `R: Reporting y Descarga`)*
  >
  > *Usando la barra de navegación DAR pasamos al **Nivel R (Reporting y Exportación)**, orientado al perfil operativo y auditoría. Aquí tenemos tres respaldos vivos: `R1` con las fichas oficiales de los cinco KPIs —fórmula, fuente, responsable y decisión—, `R2` con el detalle granular de hasta mil operaciones filtrables y listas para descargar en CSV, Excel o JSON con un clic, y `R3` con la bitácora `public.etl_audit`, donde ya aparece registrada la carga que acabamos de ejecutar en Airflow con cero por ciento de nulos.*
  >
  > *(Vuelve a Slide 9)*
  >
  > *En cuanto a hallazgos reales y limitaciones, destacamos tres puntos clave: primero, **Talcahuano** lidera las exportaciones físicas con 311,45 millones FOB y 270.352 toneladas, representando el **22,84%** nacional, lejos del umbral crítico del 40%. Aquí es importante aclarar el efecto del **Nodo 0**: como la API pública DIN no informa puerto de ingreso ni desglosa flete y seguro, las importaciones se agrupan en el Nodo `0` con la estimación estándar CEPAL del 9% (`8%` flete + `1%` seguro); por eso, con solo exportaciones Talcahuano marca 60,8%, pero al incorporar el total nacional baja a 22,84% real, evitando falsas alertas.*
  >
  > *Segundo, en valor agregado (**KPI 04**), **China** es nuestro mayor comprador en volumen, pero el único del Top 10 bajo la meta con **943,47 dólares por tonelada**, frente a **Japón** (3.071) o **Estados Unidos** (2.108), lo que indica a ProChile la oportunidad de diversificar hacia bienes elaborados. Y tercero, nuestra canasta es diversificada: ningún socio supera el 35% (China marca **16,98%**). Ahora Leonel mostrará el desafío opcional del Agente Conversacional."*

---

### SLIDE 10 — DEMO EN VIVO PARTE 3: Agente Conversacional BI (+1 Punto)
- **Habla:** **Leonel Ayala** (`1:00 min`)
- **Acción en pantalla:**
  1. Cambiar a **Pestaña 3 (`http://localhost:8501`)** (refrescar para que muestre `PostgreSQL en vivo · 5000 hechos cargados`).
  2. Hacer **Pregunta 1** (ej.): `¿En qué meses de 2026 Chile tuvo superávit comercial y de cuánto fue el saldo?`
  3. Mostrar los 4 bloques: respuesta en español, **Origen y Trazabilidad**, **SQL ejecutado (`SELECT`)** y **Tabla de evidencia + botón Descargar CSV**.
  4. Hacer **Pregunta 2 de seguimiento** (demostrando memoria de 3 turnos): `¿Y qué aduana explica principalmente ese superávit en abril?`
  5. *(Si hay tiempo o lo piden, hacer Pregunta 3 rápida de seguridad o KPI 04, ej.: `Compara el valor por tonelada exportada entre China y Estados Unidos`).*
- **Guion exacto:**
  > *"Como desafío opcional integramos un **Agente Conversacional BI** en el puerto 8501, enlazado directamente desde la barra superior de Metabase. Funciona conectado en vivo a PostgreSQL mediante el mismo rol `bi_reader` en modo estrictamente `readonly=True`, validando que solo se ejecuten sentencias `SELECT` o `WITH` y bloqueando cualquier consulta sobre credenciales o archivos de configuración.*
  >
  > *Opera con motor dual —Gemini con respaldo determinista local sin internet—, incorpora protección anti-alucinación (si el DW está vacío no invoca al modelo, y si un filtro da cero filas lo informa sin inventar datos) y mantiene memoria acotada de tres turnos.*
  >
  > *(Ejecuta Pregunta 1 y luego Pregunta 2 de seguimiento)*
  >
  > *Como ven, ante la primera pregunta el agente consulta en vivo la vista analítica, identifica los cuatro meses con superávit —destacando abril con +90,13 millones—, explica exactamente qué vista y fórmula utilizó, expone el SQL ejecutado y permite descargar la evidencia en CSV. Luego, con una pregunta de seguimiento usando la memoria de sesión, profundiza en la aduana que explica ese mes sin repetir el contexto. Le cedo la palabra a Luis para el cierre."*

---

### SLIDE 11 y SLIDE 12 — Conclusiones y Cierre (`GRACIAS`)
- **Habla:** **Luis Barrios** (`0:30 min`)
- **Acción en pantalla:** Proyectar Slide 11 y finalizar en Slide 12 (`GRACIAS`).
- **Guion exacto:**
  > *"Para cerrar, nuestra solución cumple el ciclo completo desde el ETL hasta la decisión: para el negocio, entrega evidencia accionable para invertir en terminales del Biobío, elevar el valor agregado hacia Asia y solicitar a Aduanas publicar puerto y flete en la API DIN; y para la operación de BI, demuestra estabilidad real desde cero filas hasta cinco mil operaciones en vivo, con conexión reproducible, cero Power BI y cero credenciales expuestas.*
  >
  > *(Pasa a Slide 12)*
  >
  > *Muchas gracias por su atención. Quedamos atentos a sus preguntas y al KPI que deseen revisar en detalle."*

---

## 4. Protocolo Exacto para el Punto 2 de la Demo Obligatoria (KPI al Azar)

> *"El docente seleccionará un KPI y solicitará: explicar su decisión asociada, identificar su usuario, mostrar la fórmula y fuente, navegar de Dashboard a Analysis y Reporting, e interpretar un hallazgo con una acción recomendada."*

Ante cualquier KPI que elijan los profesores, **sigan estos 4 pasos exactos en pantalla**:

1. **En Dashboard (D · `/dashboard/5`):** Señalar el gráfico del KPI elegido y su fila en el Semáforo Ejecutivo.
2. **Saltar a Analysis (A · `/dashboard/6`):** Hacer clic en el gráfico y aplicar un filtro pertinente (`País`, `Aduana`, `Mes` o `Tipo de Flujo`) para mostrar la causa.
3. **Saltar a Reporting (R · `/dashboard/7`):** Mostrar `R1 · Fichas Oficiales de los 5 KPIs` (donde se leen **Fórmula, Fuente, Periodicidad, Meta, Usuario Responsable y Decisión**) y el botón de descarga **CSV / Excel** en `R2`.
4. **Cerrar con Hallazgo + Acción según el KPI elegido:**
   - **KPI 01 (Balanza y Cobertura):** Cobertura nacional `91,49%` (déficit de `-$64,03M`); importaciones DIN se concentran en Nodo `0` (`$752,28M`) y puertos físicos como Talcahuano (`$311,45M`) son exportadores puros (`cobertura = NULL`). *Acción:* Priorizar inversión en terminales del Biobío y solicitar a Aduanas publicar código de puerto en API DIN.
   - **KPI 02 (Costo Logístico sobre CIF):** `9,00%` en vías Marítima (`<=10%`) y Terrestre (`<=15%`) bajo estándar CEPAL (`8%` flete + `1%` seguro, `montos_estimados = TRUE`). *Acción:* CAMPORT puede usar esta línea base para auditar sobrecostos frente a tarifas reales en terminales concesionados.
   - **KPI 03 (Concentración de Carga):** Talcahuano lidera con `22,84%` (`270.352 t`) bajo la alerta del `40%` (`0` cuellos de botella). *Acción:* Mantener planificación actual y monitorear estacionalidad en el Biobío sin riesgo inmediato de colapso.
   - **KPI 04 (Densidad de Valor USD/t):** `109` de `126` países cumplen `>= 1.200 USD/t`, pero China (`$943,47/t`) es el único del Top 10 bajo meta frente a Japón (`$3.071,39/t`) y EE.UU. (`$2.108,16/t`). *Acción:* ProChile y SUBREI deben enfocar misiones en Asia hacia alimentos procesados, salmón y vino embotellado.
   - **KPI 05 (Participación de Socios):** China `16,98%`, EE.UU. `15,80%`, Brasil `13,19%`, Argentina `12,62%` — todos bajo el umbral de sobreexposición (`35%`). *Acción:* Mantener diversificación multilateral entre Asia, Norteamérica, Mercosur y Europa.

---

## 5. Banco de Preguntas Individuales (35% de la Nota — Dominar Todos)

1. **¿Por qué eligieron Metabase y no Power BI o el HTML de la E2?**  
   *Respuesta:* Power BI está prohibido en la pauta y un HTML estático no permite filtros ad-hoc ni navegación DAR. Metabase está sugerido en la pauta, es Open Source, corre en Docker junto a PostgreSQL, se aprovisiona por API REST y permite D, A y R con exportación CSV/XLSX/JSON/PDF.
2. **¿Cómo garantizan que el BI parta vacío sin errores SQL?**  
   *Respuesta:* Las 6 vistas de `sql/03_vistas_bi_dar.sql` usan `COALESCE`, `NULLIF` y `WHERE total_operaciones > 0`. Con `scripts/preparar_demo_vacia.py --incluir-auditoria` vaciamos las tablas y las 21 tarjetas responden `0` filas limpiamente hasta que Airflow carga los datos.
3. **¿Cómo evitan exponer credenciales en el código?**  
   *Respuesta:* Todas las claves están en `.env` (ignorado por Git). Ni Metabase ni el Agente usan `postgres`: ambos operan con el rol `bi_reader`, que solo tiene `SELECT` sobre `dw`, `mart`, `bi` y `public.etl_audit`.
4. **¿Por qué Japón aparece primero en `KPI 04` y no China?**  
   *Respuesta:* Porque `KPI 04` mide **densidad de valor (`USD/Ton`)**, no volumen total (ese es `KPI 05`). Toma los Top 10 destinos por monto FOB y los ordena por dólares por tonelada: Japón paga `$3.071,39/t` (alto valor agregado) mientras China compra mucho volumen a `$943,47/t` (commodities).
5. **¿Por qué Talcahuano marca `60,8%` con solo `dag_02` y baja a `22,84%` con ambos DAGs?**  
   *Respuesta:* Porque `KPI 03` divide las toneladas de cada puerto físico entre el **total nacional (`DUS + DIN`)**. Con solo exportaciones DUS el denominador es `~444.658 t` (`60,8%`). Al sumar las importaciones DIN (`~738.866 t` en Nodo `0`), el denominador sube a `1.183.524,45 t` y Talcahuano queda en `22,84%` real. Ocultamos el Nodo `0` del gráfico físico, pero lo conservamos en el denominador para no inflar falsamente a los puertos.
6. **¿Por qué la vía `AEREA` aparece en `A5` pero no en `KPI 02`?**  
   *Respuesta:* Porque `KPI 02` solo evalúa **Importaciones DIN** (donde países limítrofes son `TERRESTRE` y el resto `MARITIMA`), mientras que la carga `AEREA` (`40.474,1 t`) viene de **Exportaciones DUS** despachadas por Aduana 48 (Metropolitana / Aeropuerto AMB), por lo que solo aparece en `A5` que integra ambos flujos.
7. **¿Cómo evitan el doble conteo entre FOB y CIF en `Analysis`?**  
   *Respuesta:* La vista `bi.v_dar_analysis_operaciones` separa explícitamente `exportaciones_fob_usd`, `importaciones_cif_usd` e `intercambio_comercial_usd` usando `CASE WHEN tipo_flujo = ...`, impidiendo mezclar montos de exportación e importación en una sola suma.
8. **¿Cómo evitan que el Agente Conversacional alucine datos o revele secretos?**  
   *Respuesta:* Antes de llamar a Gemini verifica si `dw.fact_comercio_exterior` tiene filas (si hay `0`, responde directo sin LLM); si un filtro devuelve `0` filas lo informa sin inventar cifras; fuerza `readonly=True` y `statement_timeout=5000` con `bi_reader`, valida solo `SELECT`/`WITH`, bloquea palabras sensibles y siempre muestra el SQL exacto, origen y tabla real.
