# ADEPCOCA Analytics

**Sistema de análisis histórico y estacional de precios de la hoja de coca**

Plataforma web de Ciencia de Datos desarrollada en Python y Streamlit para importar, limpiar, analizar, visualizar y
estimar el precio por libra (Bs/lb) de la hoja de coca en las 17 regionales de ADEPCOCA (Nor Yungas, Sud Yungas e
Inquisivi), siguiendo la metodología **CRISP-DM**.

> **Aviso académico.** Es un proyecto universitario y **no** es un sistema oficial de ADEPCOCA. Los datasets incluidos
> son **simulados** y sirven para demostrar el funcionamiento del sistema. Para obtener conclusiones reales se deben
> importar registros verificables. El sistema identifica cada registro como *Real*, *Simulado*, *Imputado* o *Faltante*.

---

## Contenido

1. [Módulos](#1-módulos)
2. [Datasets incluidos](#2-datasets-incluidos)
3. [Arquitectura del proyecto](#3-arquitectura-del-proyecto)
4. [Instalación y ejecución](#4-instalación-y-ejecución)
5. [Uso con datos reales](#5-uso-con-datos-reales)
6. [Decisiones metodológicas](#6-decisiones-metodológicas)
7. [Pruebas](#7-pruebas)
8. [Diseño de la interfaz](#8-diseño-de-la-interfaz)
9. [Limitaciones y aspectos no verificados](#9-limitaciones-y-aspectos-no-verificados)

---

## 1. Módulos

| N.º | Módulo | Qué hace |
|---|---|---|
| 1 | **Dashboard general** | 8 indicadores clave, evolución histórica, registros por año, estadísticas anuales, calidad del dataset, precio por regional y por calidad, últimos registros y filtros dinámicos. |
| 2 | **Gestión del dataset** | Importa CSV/TXT/Excel con detección de codificación y delimitador, reconoce nombres de columnas distintos y permite asignarlos a mano. Búsqueda, filtros, ordenamiento, duplicados, nulos, tipos de datos, estadísticas, diccionario y descargas. |
| 3 | **Preparación y limpieza** | ETL configurable con bitácora: normalización de encabezados, fechas, tipos, homologación de regionales y calidades, unidades (lb, kg, arroba, taque, quintal; Bs o USD), duplicados, faltantes, atípicos por IQR, consistencia e imputación opcional. Reporte antes/después. |
| 4 | **Análisis exploratorio (EDA)** | Media, mediana, moda, varianza, desviación, cuartiles, percentiles, asimetría, curtosis, normalidad, histogramas, cajas, dispersión, matrices de correlación (Pearson y Spearman), frecuencias (Sturges) y Kruskal-Wallis. |
| 5 | **Análisis temporal y estacional** | Evolución anual, observaciones por mes, estaciones del año, variaciones mensuales e interanuales, medias móviles, mapa de calor año × mes y descomposición STL o clásica. |
| 6 | **Análisis climático** | Importa un dataset meteorológico, lo agrega a nivel mensual, lo une por periodo y ubicación (regional, provincia o general) y evalúa la hipótesis «frío ↔ precio alto» con Pearson, Spearman, anomalías y rezagos. |
| 7 | **Predicción de precios** | Pronóstico académico del precio medio mensual de la hoja de coca con backtesting de origen móvil, comparación de seis modelos e intervalos aproximados al 80 % y 95 %. |
| 8 | **Laboratorio de ML** | Demostración educativa con el dataset **sintético de café de los Yungas**: regresión lineal, Ridge, Random Forest, Gradient Boosting y referencia del último valor; división cronológica, validación cruzada temporal, pipelines, sobreajuste, residuos e importancia de variables. |
| 9 | **Reportes** | CSV procesado, reporte estadístico en Excel, informe HTML interactivo, 10 gráficos PNG (Matplotlib/Seaborn), reporte de calidad, diccionario de variables y resultados de ML y pronóstico. |
| 10 | **Metodología CRISP-DM** | Diagrama del ciclo y las seis fases con propósito, actividades y resultados actualizados con el estado del sistema. |
| 11 | **Información del sistema** | Objetivos, tecnologías con sus versiones, fuentes, descripción del dataset, limitaciones y versión. |

## 2. Datasets incluidos

| Archivo (`data/demo/`) | Registros | Naturaleza | Uso |
|---|---|---|---|
| `coca_adepcoca_2010_2026.csv` | 60.045 | **Simulado** | Dataset de demostración que se carga al iniciar. |
| `clima_yungas_2010_2026.csv` | 1.218 (mensual) | **Simulado** | Demostración del análisis climático (6 estaciones de referencia). |
| `dataset_cafe_sintetico_2010_2026.csv` | 60.000 | **Sintético** (proporcionado) | Exclusivo del laboratorio educativo de ML. |

**Dataset de hoja de coca (demostración).** Se generó con `scripts/generar_datasets_demo.py` a partir de la
estructura del dataset de café (fechas, cantidades y calidades de 60.000 transacciones), con:

- las **17 regionales** del catálogo y su provincia;
- **precio por libra entre 20 y 80 Bs/lb** (media 37,49; mediana 36,86; el 90 % entre 26 y 51 Bs/lb), con tendencia
  de largo plazo, estacionalidad mensual, diferencias por calidad y regional, y choques de mercado;
- campos agregados: `ID registro`, `Provincia`, `Mercado`, `Monto total (Bs)`, `Tipo de registro` y `Fuente`;
- problemas de calidad **intencionales y documentados** para demostrar el ETL: 211 precios y 90 cantidades
  faltantes, 30 calidades vacías, 6 fechas vacías, 45 duplicados exactos, 35 variantes de escritura de regionales
  (mayúsculas, espacios, sin tildes, guion en lugar de raya) y precios extremos.

Los factores regionales, de calidad y estacionales son **supuestos de simulación**, no estimaciones del mercado real.
Para regenerar los archivos: `python scripts/generar_datasets_demo.py` (semilla fija, resultado reproducible).

## 3. Arquitectura del proyecto

```
├── app.py                    # Punto de entrada: configuración, estado, navegación y marco visual
├── views/                    # Una página por módulo (interfaz)
├── components/               # Componentes visuales: gráficos Plotly, KPI, widgets de panel, filtros, tablas, iconos, layout
├── services/                 # Lógica de negocio sin interfaz (probada con pytest)
│   ├── data_loader.py        #   Lectura de CSV/Excel (codificaciones y delimitadores)
│   ├── column_mapper.py      #   Reconocimiento y validación de columnas
│   ├── etl.py                #   Proceso ETL con bitácora
│   ├── quality.py            #   Dimensiones de calidad de datos
│   ├── stats_service.py      #   Estadística descriptiva, pruebas e interpretaciones
│   ├── temporal.py           #   Series mensuales/anuales y descomposición
│   ├── climate.py            #   Unión precio–clima y correlaciones
│   ├── ml_lab.py             #   Pipelines, validación temporal y métricas
│   ├── forecast.py           #   Backtesting y pronóstico
│   ├── reports.py            #   Excel, CSV, PNG e informe HTML
│   └── state.py              #   st.session_state y st.cache_data
├── utils/                    # Configuración, catálogos, formatos y diccionario de datos
├── data/raw | processed | demo
├── models/                   # Modelos guardados con joblib
├── assets/                   # Hoja de estilos y logotipo oficial de ADEPCOCA (PNG)
├── scripts/                  # Generador reproducible de los datasets de demostración
├── tests/                    # 90 pruebas unitarias y de integración
├── .streamlit/config.toml    # Temas claro y oscuro, límites de carga
├── requirements.txt          # Dependencias con versiones verificadas
├── Dockerfile                # Imagen para despliegue en contenedor (opcional)
└── INSTALACION.md            # Manual de instalación y despliegue
```

La interfaz (`views/`, `components/`) nunca hace cálculos estadísticos: llama a `services/`, que son funciones puras
reutilizables y probadas. Todas las rutas se construyen de forma relativa al proyecto (`utils/config.py`).

## 4. Instalación y ejecución

Requisitos: **Python 3.12** y un navegador moderno.

```bash
python -m venv .venv
# Windows:  .venv\Scripts\activate      macOS/Linux:  source .venv/bin/activate
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

La aplicación se abre en `http://localhost:8501` con el dataset de demostración cargado. El manual completo
(Windows, macOS, Linux, problemas frecuentes y despliegue en la nube, servidor propio o Docker) está en
[INSTALACION.md](INSTALACION.md).

## 5. Uso con datos reales

1. Abra **Gestión del dataset → Importar** y cargue un CSV o Excel.
2. Revise la asignación automática de columnas. Como mínimo se requieren **fecha** (o año) y **precio**; regional,
   calidad, cantidad y monto son opcionales. Se reconocen variantes como `Precio (Bs/lb)`, `precio_libra`, `Gestión`,
   `Región` o `peso_kg`.
3. Declare el **origen** de los registros (*Real* solo si provienen de una fuente verificable) y las unidades
   (por defecto se detectan del encabezado). Todo se estandariza a **Bs/lb** y **libras**.
4. Presione **Procesar y activar dataset**. Todos los módulos pasan a usar el nuevo dataset; se guarda una copia en
   `data/raw/` y el resultado procesado en `data/processed/`.

Los registros reales y simulados nunca se combinan automáticamente. Si un archivo contiene ambos (columna
«Tipo de registro»), el sistema lo advierte y permite analizarlos por separado con el filtro correspondiente.

## 6. Decisiones metodológicas

- **Atípicos:** se identifican con el criterio IQR de Tukey (k configurable, cuartiles **por año** para no confundir
  tendencia con anomalía) y **no se eliminan**.
- **Faltantes:** no se inventan. La imputación (mediana del mismo mes, regional y calidad, o interpolación temporal)
  es opcional y cada valor imputado queda marcado.
- **Frecuencias:** los registros anuales no se mezclan con los diarios o mensuales; las series mensuales conservan
  los meses sin datos como vacíos y las medias móviles solo usan ventanas completas.
- **Clima:** la correlación se evalúa en datos originales y en **anomalías** (residuos de efectos fijos de año y mes,
  calculados por centrado alternado), para separar la asociación real de la tendencia y el ciclo anual compartidos.
  Se informa magnitud, significancia y limitaciones (causalidad, autocorrelación, pseudorreplicación).
- **Machine Learning:** variables solo con información pasada (rezagos t−1, t−2, t−3, t−12 y medias desplazadas),
  división cronológica, validación cruzada de ventana expansiva, preprocesamiento dentro de `Pipeline`, selección
  por validación (no por prueba) y comparación con la referencia del último valor observado.
- **Pronóstico:** backtesting de origen móvil, proyección recursiva e intervalos aproximados (σ del backtesting × √h).

Resultados de referencia con los datos de demostración: en el laboratorio de café, Ridge obtiene RMSE = 0,383 Bs/lb y
R² = 0,875 en prueba (43,6 % menos error que la referencia); en el pronóstico de coca, el mejor modelo del backtesting
reduce el RMSE en torno a un 40 % frente a la referencia. Estas cifras describen datos simulados.

## 7. Pruebas

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

90 pruebas (≈ 1 min) cubren lectura de archivos con distintas codificaciones y delimitadores, reconocimiento de
columnas, ETL (no elimina ni inventa datos, homologación, unidades, imputación marcada), estadística, series
temporales, clima, ausencia de fuga de datos en ML, pronóstico, reportes, componentes visuales (escape de HTML,
contraste de etiquetas, gráficos nuevos) y la ejecución de **las 11 páginas** de la interfaz con `streamlit.testing`,
incluidos el pronóstico automático al abrir la página y los formularios de pronóstico, laboratorio y ETL.

## 8. Diseño de la interfaz

- **Tema violeta profesional** al estilo de los dashboards modernos: barra superior con la marca, migas de pan,
  navegación lateral con la página activa en píldora degradada y tarjeta del dataset activo con barra de registros
  válidos.
- **Dashboard centrado en la predicción:** héroe con ilustración vectorial propia, tarjeta de resumen del pronóstico
  (degradado fucsia-violeta), KPI con cabecera de color y KPI suaves con minigráfico, medidor circular de precisión,
  intervalos de confianza mensuales, barras por provincia, ranking regional, tabla con avatares y lista de variaciones.
- **Gráficos dinámicos:** controles segmentados para el horizonte (6, 12 o 24 meses), la historia visible y la
  agrupación anual o trimestral; la página de predicción calcula un pronóstico con la configuración por defecto al
  abrirse (resultado en caché) y se recalcula con «Generar pronóstico».
- **Tema claro y oscuro**: se alterna desde el menú ⋮ › *Settings* › *App theme*. Los colores usan la función CSS
  `light-dark()`, por lo que todo el diseño cambia al instante con el tema.
- Paleta de gráficos **validada** (banda de luminosidad, croma, separación para protanopía y deuteranopía, piso de
  visión normal y contraste ≥ 3:1) en ambos temas, en orden fijo: violeta, turquesa, naranja, rosa, azul y verde. Los
  colores siguen a cada entidad (calidad, provincia, modelo) y no a su posición; un solo eje Y por gráfico.
- Iconos SVG propios (sin emojis), animaciones sutiles (que se desactivan si el sistema pide reducir movimiento) y
  una interpretación estadística generada a partir de los valores calculados.
- Diseño adaptable a móviles (tarjetas y columnas se reorganizan).

## 9. Limitaciones y aspectos no verificados

- Los datos de demostración (coca y clima) son simulados; sus resultados reflejan los supuestos de la simulación.
- Las equivalencias de *taque* (50 lb) y *arroba* (25 lb) y el tipo de cambio (6,96 Bs/USD) son configurables en
  `utils/config.py` y deben verificarse con la fuente oficial. La asignación regional → estación meteorológica es
  aproximada y también configurable.
- Algunos textos del componente de carga de archivos de Streamlit («Upload», «200MB per file») aparecen en inglés
  porque la librería no permite traducirlos.
- **Verificado en este entorno (Windows 11, Python 3.12.10):** instalación de dependencias, 81 pruebas, ejecución de las
  11 páginas, formularios de ETL, pronóstico y laboratorio, generación de reportes, revisión visual en tema claro,
  tema oscuro y ancho móvil, y carga de un archivo desde el navegador (CSV en Latin-1 con punto y coma, coma decimal,
  fechas dd/mm/aaaa y precios en Bs/kg, convertidos correctamente a Bs/lb).
- **No verificado:** el despliegue en Streamlit Community Cloud y la imagen Docker (no se ejecutaron en este equipo).

---

**Versión 1.0.0 · Noviembre 2026** · Python · Streamlit · Pandas · Plotly · Scikit-learn · Statsmodels
