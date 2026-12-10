# GUION DE DEFENSA – EVALUACIÓN 3 (BI DAR + DEMO EN VIVO)
**Asignatura:** INF-522 Gestión Informática II | Universidad Católica del Maule  
**Integrantes:** Leonel Ayala · Luis Barrios · Leonardo Mellado · Alan Troncoso · Héctor Valenzuela  
**Duración objetivo:** **9 minutos** (rango pauta: `8–10 min` + preguntas individuales)  
**Ponderación:** **Presentación grupal (25%) + Preguntas individuales (35%) = 60% en vivo** (+1,0 pt Agente Conversacional).

---

## 1. Antes de Entrar a la Sala (Checklist Rápido)

La pauta exige empezar con **todas las vistas del BI vacías**. Hacer esto antes de proyectar:

1. Confirmar los 5 contenedores arriba (`docker ps`): PostgreSQL (`5433`), Airflow (`8080`), Metabase (`3000`) y Agente BI (`8501`).
2. Vaciar la base de datos:
   ```powershell
   python scripts/preparar_demo_vacia.py --incluir-auditoria
   ```
3. Dejar abiertas **3 pestañas** en el navegador (más el PowerPoint `E3_Presentacion_Defensa_DAR.pptx`):
   - **Pestaña 1:** Metabase Dashboard D (`http://localhost:3000/dashboard/5`) — vacío, sin errores.
   - **Pestaña 2:** Airflow (`http://localhost:8080`) — listo para correr `dag_01` y `dag_02`.
   - **Pestaña 3:** Agente BI (`http://localhost:8501`) — mostrando `0 hechos cargados`.

---

## 2. Reparto de Láminas y Tiempos

| Slide | Tema | Quién habla | Tiempo | Qué muestra en pantalla |
| :---: | :--- | :--- | :---: | :--- |
| **1–2** | Portada y paso de E2 a E3 | **Leonel Ayala** | 0:55 | Por qué pasamos del Data Warehouse a un BI en Metabase (sin Power BI). |
| **3** | 3 tipos de usuarios | **Luis Barrios** | 0:50 | Ejecutivo (D), Analista/Power User (A + Agente), Operativo (R). |
| **4–5** | Cómo se conectan los datos y los 5 KPIs | **Héctor Valenzuela** | 1:20 | Flujo desde la API hasta Metabase, usuario solo lectura y los 5 KPIs. |
| **6** | **DEMO 1:** BI vacío → Carga en vivo | **Leonel Ayala** | 1:15 | Metabase en 0 → Correr Airflow → Refrescar Metabase con 5.000 datos. |
| **7** | **DEMO 2A:** Dashboard (D) → Analysis (A) | **Alan Troncoso** | 1:15 | Tarjetas macro, semáforo, tendencia 2026, clic hacia Analysis y filtros. |
| **8–9** | **DEMO 2B:** Reporting (R) + Hallazgos | **Leonardo Mellado** | 1:50 | Fichas vivas, descarga Excel/CSV, auditoría ETL y 3 hallazgos reales. |
| **10** | **DEMO 3:** Agente Conversacional (+1 pt) | **Leonel Ayala** | 0:55 | 2 preguntas seguidas en vivo (con memoria), SQL visible y CSV. |
| **11–12** | Conclusiones y cierre | **Luis Barrios** | 0:40 | Impacto real del proyecto y cierre para preguntas. |

---

## 3. Guion Directo por Lámina (Fácil de Explicar y Memorizar)

### SLIDES 1 y 2 — Portada y de la E2 a la E3
- **Habla:** **Leonel Ayala** (`0:55`)
- **En pantalla:** Slide 1 (Portada) → pasa a Slide 2.
- **Qué decir:**
  > *"Buenos días profesores. Somos Luis Barrios, Leonardo Mellado, Alan Troncoso, Héctor Valenzuela y quien les habla, Leonel Ayala. Hoy presentamos nuestra solución de Business Intelligence para el comercio exterior de Aduanas de Chile.*
  >
  > *(Pasa a Slide 2)*
  >
  > *En la Evaluación 2 construimos la parte de ingeniería: un proceso automático en Airflow que trae datos reales de importaciones y exportaciones desde datos.gob.cl y los guarda ordenados en PostgreSQL. Pero guardar datos no sirve de mucho si para tomar una decisión alguien tiene que abrir SQL o armar un Excel a mano.*
  >
  > *Por eso en esta Evaluación 3 construimos una plataforma de BI conectada en vivo a nuestra base de datos, usando Metabase —tal como sugiere la pauta, sin Power BI—, ordenada en tres niveles: Dashboard, Analysis y Reporting, sin claves expuestas en el código. Ahora Luis les explica para quiénes diseñamos esta solución."*

---

### SLIDE 3 — Los 3 Perfiles de Usuarios
- **Habla:** **Luis Barrios** (`0:50`)
- **En pantalla:** Slide 3.
- **Qué decir:**
  > *"Gracias Leonel. Como no todos en una institución necesitan ver lo mismo, diseñamos la herramienta para tres usuarios concretos:*
  >
  > *Primero, el **Ejecutivo** —como el Director de Aduanas o Hacienda—, que entra una vez al mes al **Dashboard (Nivel D)** para ver en pocos segundos si el país tuvo superávit o déficit y cómo va el año, para decidir presupuestos e inversión portuaria.*
  >
  > *Segundo, el **Analista o Power User** —en ProChile o SUBREI—, que usa **Analysis (Nivel A)** y nuestro **Agente Conversacional** para cruzar filtros y entender por qué vendemos más barato por tonelada a China que a Estados Unidos o Japón, y así enfocar mejor nuestras exportaciones.*
  >
  > *Y tercero, el **Usuario Operativo** —como un jefe de puerto o CAMPORT—, que necesita el detalle de **Reporting (Nivel R)** para revisar si algún puerto se está saturando, controlar costos de flete y descargar las tablas en Excel o CSV. Ahora Héctor les muestra cómo se conectan los datos y cuáles son nuestros cinco indicadores."*

---

### SLIDES 4 y 5 — Conexión de Datos y los 5 KPIs
- **Habla:** **Héctor Valenzuela** (`1:20`)
- **En pantalla:** Slide 4 (diagrama) → pasa a Slide 5 (tabla de KPIs).
- **Qué decir:**
  > *"Gracias Luis. Todo corre en Docker en una misma red local: Airflow trae los datos desde datos.gob.cl, los limpia y los deja en PostgreSQL. Sobre esa base creamos seis vistas listas para Metabase, donde separamos claramente las exportaciones de las importaciones para que nunca se mezclen ni se cuenten dos veces.*
  >
  > *Por seguridad, ni Metabase ni el Agente entran como administrador a la base de datos: ambos usan un usuario especial llamado `bi_reader` que solo puede leer datos, y todas las contraseñas están guardadas fuera del repositorio, en un archivo local `.env`. Además, ordenamos la ejecución en Airflow para que si importaciones y exportaciones terminan al mismo tiempo, los KPIs se calculen uno tras otro sin chocar.*
  >
  > *(Pasa a Slide 5)*
  >
  > *Con eso medimos cinco indicadores clave: **KPI 01**, balanza comercial y cobertura por aduana (meta 100% o más); **KPI 02**, peso del flete y seguro sobre las importaciones (meta bajo 10% en vía marítima); **KPI 03**, concentración de carga física por puerto (alerta sobre 40%); **KPI 04**, valor exportado por tonelada (meta 1.200 dólares o más); y **KPI 05**, dependencia por país socio (alerta sobre 35%). Ahora Leonel hace la primera demostración en vivo."*

---

### SLIDE 6 — DEMO 1: Base Vacía → Carga en Vivo con Airflow
- **Habla:** **Leonel Ayala** (`1:15`)
- **En pantalla:**
  1. Mostrar **Metabase (`/dashboard/5`)** vacío (`No results`, sin errores).
  2. Pasar a **Airflow (`localhost:8080`)** y disparar `dag_01_etl_importaciones` y `dag_02_etl_exportaciones`.
  3. Esperar que terminen en verde (incluyendo `dag_03_indicadores_mart`), volver a **Metabase** y presionar **Refrescar**.
- **Qué decir:**
  > *"Tal como pide la pauta, partimos con el BI completamente vacío. Si miran Metabase, ninguna tarjeta falla ni muestra errores: todas responden limpio en cero porque nuestras vistas están preparadas para no dividirse por cero cuando no hay datos.*
  >
  > *(Cambia a Airflow y dispara los dos DAGs)*
  >
  > *Ahora ejecutamos en vivo los procesos de importaciones y exportaciones en Airflow. Cada uno trae 2.500 declaraciones reales desde la API del Gobierno —5.000 en total— y al terminar disparan automáticamente el cálculo de los cinco KPIs.*
  >
  > *(Cuando terminan en verde, vuelve a Metabase y refresca)*
  >
  > *Refrescamos Metabase y al instante aparecen los datos reales: 688 millones en exportaciones, 752 millones en importaciones, un saldo de -64 millones y las 5.000 declaraciones cargadas. Ahora Alan les muestra cómo se navega desde el Dashboard hasta Analysis."*

---

### SLIDE 7 — DEMO 2A: Dashboard Ejecutivo (D) → Analysis (A)
- **Habla:** **Alan Troncoso** (`1:15`)
- **En pantalla:**
  1. En **Metabase `/dashboard/5`**, señalar las 6 tarjetas de arriba, el **Semáforo**, la **Tendencia 2026** y los 5 gráficos KPI.
  2. Hacer **clic en un gráfico** (ej. `KPI 04`) para saltar automático a **Analysis (`/dashboard/6`)**.
  3. Aplicar 1 filtro (ej. `País Socio = CHINA` o `Aduana = TALCAHUANO`) y mostrar cómo cambian los gráficos.
- **Qué decir:**
  > *"Gracias Leonel. Este es el **Nivel D, el Dashboard Ejecutivo**. Está pensado para que una jefatura entienda todo de un vistazo: arriba los seis números globales, al centro el semáforo que avisa en rojo dónde hay déficit, en amarillo dónde hay resultados mixtos y en verde lo que cumple la meta.*
  >
  > *Cuidamos las buenas prácticas visuales: todos los gráficos parten desde cero para no exagerar diferencias, usamos barras en vez de tortas para comparar mejor, y cada indicador tiene su línea punteada de meta o alerta.*
  >
  > *(Hace clic sobre un gráfico para saltar a `/dashboard/6`)*
  >
  > *Si el ejecutivo quiere investigar una alerta, hace clic en el gráfico y pasa directo a **Analysis (Nivel A)**. Aquí el analista tiene seis filtros arriba —mes, aduana, país, flujo, vía de transporte y registros atípicos—. Por ejemplo, si filtramos por China o por Talcahuano, se actualizan al tiro la evolución del año, la tabla por zona y las barras por vía de transporte. Ahora Leonardo muestra Reporting y los hallazgos principales."*

---

### SLIDES 8 y 9 — DEMO 2B: Reporting (R) + Hallazgos Reales
- **Habla:** **Leonardo Mellado** (`1:50`)
- **En pantalla:**
  1. En Metabase, clic en la barra superior hacia **`R: Reporting y Descarga`** (`/dashboard/7`).
  2. Mostrar `R1` (fichas de los 5 KPIs), `R2` (detalle descargable en **CSV / Excel**) y `R3` (bitácora de la carga recién hecha en Airflow).
  3. Volver al PowerPoint en **Slide 9**.
- **Qué decir:**
  > *"Gracias Alan. Desde la misma barra superior pasamos a **Reporting (Nivel R)**, que es el respaldo para auditoría y trabajo en terreno. Aquí vemos tres cosas: primero, las fichas vivas de los cinco KPIs con su fórmula, fuente, responsable y decisión; segundo, el detalle de operaciones listo para filtrar y descargar en Excel o CSV con un clic; y tercero, el registro de auditoría de Airflow, donde ya aparece la carga que acabamos de ejecutar en vivo con cero por ciento de nulos.*
  >
  > *(Vuelve a Slide 9)*
  >
  > *¿Qué descubrimos realmente con estos datos? Tres hallazgos concretos:*
  >
  > *Primero, **Talcahuano** es el puerto físico líder con 311 millones exportados y el **22,84%** de la carga nacional, bien por debajo de la alerta del 40%, o sea hoy no hay cuello de botella. Aquí es importante transparentar una limitación del origen: la API pública de importaciones no trae el puerto de entrada ni separa flete y seguro; en vez de inventar puertos, esas importaciones quedan en el Nodo `0` (Sin Información) con la estimación estándar CEPAL del 9%, y ese volumen se mantiene en el total nacional para que el porcentaje de cada puerto físico sea real.*
  >
  > *Segundo, en valor por tonelada, **China** es nuestro mayor comprador en monto, pero el único del Top 10 bajo la meta con **943 dólares por tonelada**, muy lejos de **Japón** (3.071) o **Estados Unidos** (2.108). Esto muestra una oportunidad clara para que ProChile impulse productos con más valor agregado hacia Asia.*
  >
  > *Y tercero, nuestra canasta comercial está bien diversificada: ningún país supera el 35% de dependencia; China lidera con **16,98%**. Ahora Leonel cierra las demos con el Agente Conversacional."*

---

### SLIDE 10 — DEMO 3: Agente Conversacional BI (+1 Punto)
- **Habla:** **Leonel Ayala** (`0:55`)
- **En pantalla:**
  1. Pasar a **Pestaña 3 (`http://localhost:8501`)** y refrescar (`5000 hechos cargados`).
  2. Pregunta 1: `¿En qué meses de 2026 Chile tuvo superávit comercial y de cuánto fue el saldo?`
  3. Mostrar los 4 bloques: respuesta, origen del dato, consulta SQL y tabla con botón **Descargar CSV**.
  4. Pregunta 2 (seguimiento con memoria): `¿Y qué aduana explica principalmente ese superávit en abril?`
- **Qué decir:**
  > *"Para el desafío opcional conectamos un **Agente Conversacional** directo a nuestra base de datos, usando el mismo usuario de solo lectura. Así un directivo puede preguntar en español normal sin saber SQL.*
  >
  > *(Ejecuta Pregunta 1)*
  >
  > *Le preguntamos en qué meses de 2026 hubo superávit. El agente genera la consulta SQL, la ejecuta en vivo en PostgreSQL y responde con datos reales —destacando abril con +90 millones—. Además siempre muestra de qué tabla sacó el dato, qué consulta corrió y deja descargar la evidencia en CSV.*
  >
  > *(Ejecuta Pregunta 2 de seguimiento)*
  >
  > *Y como guarda memoria de las últimas tres preguntas, puedo preguntarle al tiro qué aduana explica abril sin repetir todo el contexto. Además está protegido: si la base está vacía no inventa nada, bloquea cualquier intento de pedir contraseñas y tiene un modo local de respaldo si fallara internet. Le doy el pase a Luis para las conclusiones."*

---

### SLIDES 11 y 12 — Conclusiones y Cierre
- **Habla:** **Luis Barrios** (`0:40`)
- **En pantalla:** Slide 11 → pasa a Slide 12 (`GRACIAS`).
- **Qué decir:**
  > *"Para cerrar, lo más valioso de este proyecto es que logramos unir todo el camino desde el dato crudo hasta la decisión real, sin pasos manuales y con total transparencia.*
  >
  > *A nivel de negocio, los datos dejan tres recomendaciones concretas: priorizar inversión portuaria en la zona de Talcahuano por su peso exportador, enfocar a ProChile en vender productos con mayor valor agregado hacia Asia para cerrar la brecha con China, y pedir a Aduanas que publique el puerto y el costo de flete en su API de importaciones para tener visibilidad completa del país.*
  >
  > *Y a nivel técnico, acabamos de demostrar en vivo que la solución parte estable desde cero, se actualiza sola desde Airflow, respeta las buenas prácticas visuales en los tres niveles DAR, protege la base con solo lectura y responde preguntas auditables en lenguaje natural.*
  >
  > *(Pasa a Slide 12)*
  >
  > *Muchas gracias por su atención. Quedamos atentos a sus preguntas y al KPI que quieran revisar en vivo."*

---

## 4. Guía Rápida para el KPI al Azar (Punto 2 de la Demo)

Si los profesores eligen cualquier KPI del 1 al 5, seguir siempre estos **4 pasos**:

1. **En Dashboard (D):** Mostrar el gráfico del KPI y su estado en el Semáforo.
2. **En Analysis (A):** Hacer clic en el gráfico y poner un filtro (`País`, `Aduana` o `Mes`) para ver qué lo explica.
3. **En Reporting (R):** Mostrar en `R1` la ficha completa (**fórmula, fuente, usuario y decisión**) y el botón **Excel/CSV** en `R2`.
4. **Decir el hallazgo + acción en una frase:**
   - **KPI 01:** Cobertura nacional `91,49%` (déficit de `-$64M`), con Talcahuano liderando exportaciones (`$311M`) y las importaciones DIN agrupadas en Nodo `0`. *Acción:* Invertir en terminales del Biobío y pedir a Aduanas el puerto en la API DIN.
   - **KPI 02:** Costo logístico de `9,00%` en marítima y terrestre (cumple metas `<=10%` y `<=15%`) usando el estándar CEPAL (`8%` flete + `1%` seguro). *Acción:* Usarlo como base para revisar sobrecostos en tarifas navieras.
   - **KPI 03:** Talcahuano lidera con `22,84%` de la carga nacional, lejos de la alerta del `40%`. *Acción:* Mantener la dotación actual sin riesgo de saturación inmediata.
   - **KPI 04:** China rinde `$943/t` (bajo la meta de `$1.200/t`) frente a Japón (`$3.071/t`) y EE.UU. (`$2.108/t`). *Acción:* Impulsar desde ProChile productos elaborados (salmón, vino, agroindustria) hacia Asia.
   - **KPI 05:** China (`16,98%`), EE.UU. (`15,80%`) y Brasil (`13,19%`) están lejos del límite del `35%`. *Acción:* Mantener la diversificación de mercados.

---

## 5. Preguntas Individuales Posibles (Respuestas Claras y Cortas)

1. **¿Por qué usaron Metabase y no Power BI?**  
   Power BI estaba prohibido en la pauta. Metabase es gratuito, abierto, corre directo en Docker junto a PostgreSQL y nos permitió armar los tres niveles DAR con filtros y descarga a Excel/CSV.
2. **¿Cómo logran que el BI parta vacío sin caerse?**  
   Todas las vistas SQL usan protección contra nulos y divisiones por cero (`COALESCE`, `NULLIF`). Cuando vaciamos la base antes de presentar, las 21 tarjetas devuelven 0 filas limpiamente hasta que corre Airflow.
3. **¿Cómo cuidan la seguridad y las contraseñas?**  
   Ninguna contraseña está escrita en el código; todo vive en `.env` (que no se sube a Git). Además, Metabase y el Agente se conectan con un usuario `bi_reader` que solo tiene permiso para leer (`SELECT`), nunca para borrar ni modificar.
4. **¿Por qué Japón sale primero en `KPI 04` y no China?**  
   Porque `KPI 04` no mide quién compra más volumen (eso es `KPI 05`), sino quién paga más dólares por cada tonelada exportada. Japón paga `$3.071/t` (productos de alto valor), mientras China compra mucho volumen de materias primas a `$943/t`.
5. **¿Por qué la vía Aérea sale en `Analysis` (`A5`) pero no en `KPI 02`?**  
   Porque `KPI 02` mide solo importaciones (que llegan por mar o tierra desde países vecinos), mientras que la carga aérea (`40.474 t`) corresponde a exportaciones que salen por el Aeropuerto de Santiago (Aduana Metropolitana), por eso solo aparece en `A5` que junta ambos flujos.
6. **¿Cómo evitan mezclar exportaciones con importaciones en `Analysis`?**  
   En nuestra vista principal separamos los montos en columnas distintas (`exportaciones_fob_usd` e `importaciones_cif_usd`), así nunca se suman juntos por error.
7. **¿Cómo aseguran que el Agente Conversacional no invente datos?**  
   Antes de responder revisa la base real en modo solo lectura: si está vacía avisa directo sin usar IA; si un filtro da cero resultados lo dice honestamente; bloquea preguntas de contraseñas y siempre muestra el SQL y la tabla real de PostgreSQL.
