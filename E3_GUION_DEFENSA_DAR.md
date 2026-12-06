# GUION ESTRATÉGICO DE DEFENSA – EVALUACIÓN 3 (BI DAR + DEMO EN VIVO)
**Asignatura:** INF-522 Gestión Informática II | Universidad Católica del Maule  
**Herramienta BI:** Metabase Open Source (Docker, puerto `3000`) + PostgreSQL 15 + Apache Airflow 2.9  
**Integrantes:** Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela  
**Ponderación clave:** **Presentación grupal (25%) + Preguntas individuales (35%) = 60% de la nota en vivo** (+1,0 pt desafío opcional Agente Conversacional).

---

## 1. Checklist Obligatorio ANTES de Entrar a la Presentación (¡Crítico!)

La pauta exige explícitamente: *"al momento de presentar, todas las vistas del BI deben estar vacías"*. Sigue este orden exacto:

1. Verificar que Docker Desktop y los 5 contenedores estén activos (`docker ps`):
   - `aduanas-postgres-dw` (5433/5432)
   - `aduanas-airflow-webserver` (8080) y `aduanas-airflow-scheduler`
   - `aduanas-metabase-bi` (3000)
   - `aduanas-bi-agent` (8501)
2. **Vaciar la base de datos antes de proyectar:**
   ```bash
   python scripts/preparar_demo_vacia.py --incluir-auditoria
   ```
3. Dejar abiertas 3 pestañas en el navegador:
   - Pestaña 1: **Metabase Dashboard D (`http://localhost:3000/dashboard/5` dentro de la colección `E3 - Aduanas Chile (DAR)`)** -> mostrando *"No results"* en todas las tarjetas (0 filas, 0 errores SQL).
   - Pestaña 2: **Apache Airflow (`http://localhost:8080`)** -> listo para disparar `dag_01_etl_importaciones` y `dag_02_etl_exportaciones`.
   - Pestaña 3: **Agente Conversacional BI (`http://localhost:8501`)** -> mostrando `0 hechos cargados`.

---

## 2. Cronograma de Exposición (12 Láminas · 8–10 Minutos + Demo en Vivo)

| Slide | Tema | Responsable Sugerido | Tiempo | Qué demostrar en pantalla |
| :---: | :--- | :--- | :---: | :--- |
| **1–2** | Portada y Continuidad E2 → E3 | **Leonel Ayala** | 1:00 min | Justificación de Metabase (sugerido en pauta, Open Source, sin Power BI) y continuidad del DW. |
| **3** | 3 Perfiles de Usuarios y Decisiones | **Luis Barrios** | 0:50 min | Ejecutivo (D), Power User (A + Agente), Operativo/Visualizador (R + CSV/XLSX). |
| **4–5** | Arquitectura BI, Capa SQL y Catálogo de 5 KPIs | **Héctor Valenzuela** | 1:20 min | Flujo Docker, rol `bi_reader` solo lectura, cero secretos, vistas `bi.v_dar_*` sin doble conteo, `dag_03` (`max_active_runs=1`) y tabla de los 5 KPIs. |
| **6 (DEMO 1)** | **Vistas Vacías (`0` filas) → ETL en Vivo** | **Leonel Ayala** | 1:30 min | Mostrar Metabase vacío → Disparar `dag_01` y `dag_02` en Airflow → Refrescar Metabase y ver los 5 KPIs y Tendencia 2026 llenarse en vivo. |
| **7–8 (DEMO 2)** | **Recorrido DAR: `D → A → R`** | **Alan Troncoso / Leonardo Mellado** | 2:30 min | Nivel D (semáforo `🟢/🟡/🔴`, tendencia y metas) → Click hacia Nivel A (6 filtros, `A3` exportación, `A2`/`A4` sin doble conteo) → Nivel R (`R1` Fichas + `R2` CSV/XLSX + `R3` `etl_audit`). |
| **9** | Hallazgos Reales y Limitaciones | **Leonardo Mellado** | 1:00 min | Talcahuano líder físico (22,84% nacional vs 60,8% DUS por nodo `0`), China (943,47 USD/t) vs EE.UU. (2.108,16 USD/t) y 9% CEPAL. |
| **10 (DEMO 3)** | **Agente Conversacional BI (+1 pt)** | **Leonel Ayala** | 1:15 min | Pregunta + seguimiento en `http://localhost:8501` mostrando **memoria de 3 turnos**, anti-alucinación, SQL `SELECT`, origen y **Descargar CSV**. |
| **11–12** | **Conclusiones y Cierre (`GRACIAS`)** | **Todo el Equipo** | 0:30 min | Síntesis de valor estratégico para Aduanas, Hacienda, ProChile y CAMPORT, y paso a preguntas individuales. |

---

## 3. Protocolo para el Punto 2 de la Demo Obligatoria (KPI al Azar)

> *"El docente seleccionará un KPI y solicitará: explicar su decisión asociada, identificar su usuario, mostrar la fórmula y fuente, navegar de Dashboard a Analysis y Reporting, e interpretar un hallazgo con una acción recomendada."*

Si el docente elige cualquier KPI del 1 al 5, **sigan este guion exacto de 4 pasos en pantalla**:

1. **En Dashboard (D):** Señalen el gráfico y el semáforo de meta del KPI elegido.
2. **Hagan clic hacia Analysis (A):** Apliquen un filtro (ej. `Tipo de Flujo = EXPORTACION`, `País = CHINA`, o `Mes`) para mostrar la causa de la variación temporal o por socio.
3. **Hagan clic hacia Reporting (R):** Muestren la tarjeta **`R1 · Fichas Oficiales de los 5 KPIs`** donde aparecen **en vivo** la **Fórmula SQL, Fuente, Periodicidad, Meta, Usuario Responsable y Decisión que Apoya**, y muestren el botón de descarga **CSV / Excel (.xlsx)** en **`R2 · Detalle Granular`**.
4. **Cierren con Hallazgo + Acción:**
   - **Si toca KPI 01:** Déficit global por importaciones DIN sin puerto desagregado (`aduana 0`) y nodos exportadores como Talcahuano con cobertura `NULL` (exportación pura) → *Acción:* Solicitar a Aduanas publicar código de puerto en API DIN e invertir en terminales del Biobío.
   - **Si toca KPI 02:** Incidencia de 9,00% en vías Marítima y Terrestre (cumple meta `<=10%` y `<=15%`), explicando estándar CEPAL (8% flete + 1% seguro) marcado con `montos_estimados = TRUE` → *Acción:* CAMPORT puede auditar desvíos frente a tarifas reales en terminales concesionados.
   - **Si toca KPI 03:** Talcahuano lidera con 22,84% nacional (~270k ton), muy por debajo del umbral de alerta de congestión (40%) → *Acción:* Mantener dotación actual sin riesgo inmediato de cuello de botella.
   - **Si toca KPI 04:** China registra ~943 USD/Ton (commodities bajo meta 1.200) vs EE.UU. ~2.108 USD/Ton (agroindustria y manufactura) → *Acción:* ProChile debe focalizar misiones comerciales en Asia para sustituir materias primas brutas por salmón, vino y fruta procesada.
   - **Si toca KPI 05:** China lidera con 16,98% seguido de EE.UU. (15,80%) y Brasil (13,19%), todos bajo el umbral de sobreexposición (35%) → *Acción:* Mantener estrategia de apertura multilateral hacia Europa y Mercosur.

---

## 4. Banco de Preguntas Individuales (35% de la Nota — Todos Deben Dominarlas)

1. **¿Por qué eligieron Metabase y no Power BI o solo el HTML de E2?**  
   *Respuesta:* Power BI está prohibido en la pauta y un HTML estático no ofrece exploración ad-hoc ni filtros dinámicos DAR. Metabase está sugerido oficialmente en la pauta, es Open Source, corre en Docker junto a PostgreSQL y permite crear los 3 niveles DAR navegables con descarga nativa CSV/XLSX/PDF.
2. **¿Cómo garantizan que el BI parta vacío sin romperse ni mostrar errores SQL?**  
   *Respuesta:* Mediante las vistas de `sql/03_vistas_bi_dar.sql` que aplican `COALESCE`, `NULLIF` y `WHERE total_operaciones > 0`. Con el script `preparar_demo_vacia.py` truncamos las tablas transaccionales y todas las vistas devuelven 0 filas limpiamente hasta que Airflow ejecuta el ETL.
3. **¿Cómo evitan exponer credenciales en la conexión a PostgreSQL?**  
   *Respuesta:* Ni Metabase ni el Agente Conversacional usan código con contraseñas ni el superusuario `postgres`. Todo reside en `.env` (ignorado por Git) y la lectura usa el rol dedicado `bi_reader` restringido exclusivamente a permisos `SELECT` sobre `dw`, `mart`, `bi` y `public.etl_audit`.
4. **¿Qué diferencia hay entre Dashboard, Analysis y Reporting en su diseño?**  
   *Respuesta:* **Dashboard (D)** entrega tarjetas macro y semáforos de cumplimiento para el Ejecutivo; **Analysis (A)** incorpora 6 filtros interactivos, series mensuales 2026 y banderas de gobernanza para que el Power User investigue causas; **Reporting (R)** entrega las fichas formales, auditoría ETL y registros granulares descargables en CSV/XLSX para el perfil Operativo.
5. **¿Cómo verifican que el Agente Conversacional (+1 pt) no inventa datos ni expone secretos?**  
   *Respuesta:* El agente consulta en vivo `aduanas_dw` usando `bi_reader` en modo `readonly=True`, valida por regex que la consulta sea únicamente `SELECT` o `WITH`, bloquea palabras sensibles (`password`, `.env`, `fernet`), **nunca invoca al LLM cuando la BD está vacía (`0` hechos)** y reporta honestamente `0` coincidencias si ningún registro cumple un filtro, usa memoria acotada de 3 turnos, posee respaldo determinista local y muestra siempre el SQL exacto, el origen (tabla/vista y fórmula), la tabla real y descarga en CSV.
6. **¿Por qué Talcahuano marca 60,8% de concentración cuando corre solo `dag_02` (Exportaciones) y baja a 22,84% cuando corren ambos DAGs?**  
   *Respuesta:* Porque `KPI 03` divide las toneladas de cada aduana física (`codigo_aduana <> 0`) entre el **total nacional completo (Exportaciones DUS + Importaciones DIN)**. Cuando solo hay exportaciones DUS (que sí informan puerto), Talcahuano es el `60,8%` de la carga exportada. Al cargar importaciones DIN (que no publican código de aduana y van a `codigo_aduana = 0`), el denominador nacional sube a `1.183.524,45` toneladas; mantenemos ese total en el denominador para no inflar artificialmente los puertos reales (`270.352 / 1.183.524 = 22,84%`) y ocultamos el nodo `0` del gráfico físico transparentándolo en Analysis (`A2`).
