"""Módulo 10 · Información del sistema."""
from __future__ import annotations

import platform
from importlib import metadata

import pandas as pd
import streamlit as st

from components.kpi import KPI, tarjetas_kpi
from components.layout import bloque_html, encabezado_pagina, parrafo, seccion, tarjeta_html
from services import state
from utils.config import (
    APP_DISCLAIMER,
    APP_NAME,
    APP_RELEASE,
    APP_SUBTITLE,
    APP_VERSION,
    COLOR_AZUL_KPI,
    REGIONALES,
    SERIES,
)
from utils.dictionary import diccionario_df
from utils.formatters import fmt_int

TECNOLOGIAS = [
    ("Python", None, "Lenguaje de programación"),
    ("Streamlit", "streamlit", "Interfaz web interactiva y navegación"),
    ("Pandas", "pandas", "Manipulación y limpieza de datos"),
    ("NumPy", "numpy", "Cálculo numérico"),
    ("Plotly", "plotly", "Gráficos interactivos"),
    ("Matplotlib", "matplotlib", "Gráficos estáticos para reportes"),
    ("Seaborn", "seaborn", "Gráficos estadísticos para reportes"),
    ("SciPy", "scipy", "Pruebas estadísticas y correlaciones"),
    ("Scikit-learn", "scikit-learn", "Pipelines y modelos de Machine Learning"),
    ("Statsmodels", "statsmodels", "Descomposición de series temporales (STL)"),
    ("OpenPyXL", "openpyxl", "Lectura y escritura de Excel"),
    ("Joblib", "joblib", "Persistencia de modelos entrenados"),
]
OBJETIVOS_ESPECIFICOS = [
    "Importar, validar y limpiar registros históricos de precios con trazabilidad completa (ETL documentado).",
    "Describir estadísticamente la distribución del precio por libra por regional, provincia y calidad.",
    "Analizar la evolución histórica y los patrones estacionales sin mezclar frecuencias distintas.",
    "Evaluar como hipótesis la relación entre variables climáticas y precios mediante correlaciones.",
    "Demostrar técnicas de Machine Learning con validación temporal y prevención de fuga de datos.",
    "Generar reportes descargables y documentar el proceso con la metodología CRISP-DM.",
]
LIMITACIONES = [
    "El dataset base de hoja de coca se generó para el proyecto con scripts/generar_datasets_demo.py: reproduce la "
    "estructura de los registros de mercado (17 regionales, precios de 20 a 80 Bs/lb) y no contiene precios "
    "oficiales de ADEPCOCA.",
    "Los factores regionales, de calidad y estacionales del dataset base son supuestos documentados en el mismo "
    "script; para resultados oficiales deben importarse registros verificables del mercado autorizado.",
    "El dataset climático de referencia se generó con el mismo script; para conclusiones definitivas deben usarse "
    "registros oficiales (por ejemplo, del SENAMHI) y verificar la representatividad de cada estación.",
    "Las correlaciones describen asociación y no causalidad; la estacionalidad común puede generar relaciones espurias.",
    "Los pronósticos son estimaciones académicas basadas en patrones históricos; no anticipan cambios estructurales.",
    "Las equivalencias de unidades tradicionales (taque, arroba) y el tipo de cambio son configurables y deben "
    "verificarse con la fuente oficial.",
    "El laboratorio de Machine Learning usa el dataset de práctica de café de los Yungas, independiente de ADEPCOCA.",
]
FUENTES = [
    ("Registros de precios", "Dataset base del proyecto (data/demo/coca_adepcoca_2010_2026.csv), generado con "
     "scripts/generar_datasets_demo.py. Para resultados oficiales, impórtense registros verificables del mercado autorizado."),
    ("Catálogo de regionales", "17 regionales de las provincias Nor Yungas, Sud Yungas e Inquisivi, "
     "proporcionado para este proyecto."),
    ("Datos climáticos", "Dataset climático de referencia (data/demo/clima_yungas_2010_2026.csv) con "
     "patrones estacionales de referencia. Fuente sugerida para datos reales: SENAMHI Bolivia."),
    ("Laboratorio de ML", "Dataset de práctica de café de los Yungas (data/demo/dataset_cafe_sintetico_2010_2026.csv), "
     "independiente de los registros de ADEPCOCA."),
]


def _version(paquete: str | None) -> str:
    if paquete is None:
        return platform.python_version()
    try:
        return metadata.version(paquete)
    except metadata.PackageNotFoundError:
        return "no instalado"


def render() -> None:
    encabezado_pagina("Información del sistema", APP_SUBTITLE, "info")
    estado = state.coca()
    tarjetas_kpi([
        KPI("Sistema", APP_NAME, f"Versión {APP_VERSION} · {APP_RELEASE}", "leaf", SERIES[0]),
        KPI("Módulos", "11", "Dashboard, datos, ETL, EDA, temporal, clima, predicción, ML, reportes, CRISP-DM, info",
            "layers", COLOR_AZUL_KPI),
        KPI("Regionales", fmt_int(len(REGIONALES)), "Nor Yungas · Sud Yungas · Inquisivi", "map_pin", SERIES[2]),
        KPI("Registros activos", fmt_int(len(estado["proc"])) if estado else "—",
            estado["meta"]["nombre"] if estado else "Sin dataset", "database", SERIES[3]),
    ])
    c1, c2 = st.columns(2)
    with c1:
        seccion("Objetivo general", None, "target")
        st.markdown("Desarrollar una plataforma de Ciencia de Datos que permita importar, limpiar, procesar, analizar y "
                    "visualizar los registros históricos de precios de la hoja de coca de los mercados autorizados de "
                    "ADEPCOCA, estudiando tendencias, estacionalidad y relaciones con variables climáticas y económicas "
                    "mediante la metodología CRISP-DM, con información verificable y diferenciando registros reales, "
                    "simulados, imputados y faltantes.")
        seccion("Objetivos específicos", None, "check_circle")
        st.markdown("\n".join(f"{i}. {o}" for i, o in enumerate(OBJETIVOS_ESPECIFICOS, start=1)))
    with c2:
        seccion("Tecnologías utilizadas", f"Python {platform.python_version()}", "code")
        st.dataframe(pd.DataFrame([{"Tecnología": n, "Versión": _version(p), "Uso": u} for n, p, u in TECNOLOGIAS]),
                     hide_index=True, width="stretch", height=460)
    seccion("Fuentes de información", None, "book")
    bloque_html('<div class="ac-grid-2">' + "".join(tarjeta_html(t, parrafo(d), nombre_icono="file_text")
                                                    for t, d in FUENTES) + "</div>")
    c1, c2 = st.columns([1, 1.2])
    with c1:
        seccion("Catálogo de regionales", None, "map_pin")
        st.dataframe(pd.DataFrame(REGIONALES).rename(columns={"n": "N.º", "regional": "Regional", "provincia": "Provincia"}),
                     hide_index=True, width="stretch", height=430)
    with c2:
        seccion("Descripción del dataset procesado", None, "table")
        st.dataframe(diccionario_df("precios")[["Variable", "Tipo", "Unidad", "Descripción"]], hide_index=True,
                     width="stretch", height=430)
    seccion("Limitaciones metodológicas", None, "alert")
    st.markdown("\n".join(f"- {t}" for t in LIMITACIONES))
    seccion("Versión y aviso", None, "shield_check")
    st.markdown(f"**{APP_NAME} v{APP_VERSION}** ({APP_RELEASE}). {APP_DISCLAIMER}")


render()
