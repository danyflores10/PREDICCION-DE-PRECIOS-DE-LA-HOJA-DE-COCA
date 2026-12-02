"""ADEPCOCA Analytics — punto de entrada de la aplicación.

Ejecución:
    python -m streamlit run app.py

Este archivo solo configura la página, el estado, la navegación y el marco
visual común. La lógica de cada módulo está en ``views/`` y los cálculos en ``services/``.
"""
from __future__ import annotations

import streamlit as st

from utils.config import APP_DISCLAIMER, APP_NAME, APP_VERSION, LOGO_ICON_FILE, LOGO_PARTES_FILE

st.set_page_config(
    page_title=APP_NAME,
    page_icon=str(LOGO_ICON_FILE),
    layout="wide",
    initial_sidebar_state="auto",
    menu_items={
        "About": f"**{APP_NAME} v{APP_VERSION}**\n\nSistema de análisis histórico y estacional de precios de la "
                 f"hoja de coca.\n\n{APP_DISCLAIMER}",
    },
)

from components.layout import (  # noqa: E402
    barra_lateral,
    cargar_estilos,
    encabezado_app,
    pie_pagina,
    registrar_navegacion,
)
from services import state  # noqa: E402

cargar_estilos()
state.inicializar()
# Logotipo oficial: el emblema y la franja vienen de la imagen; el texto lo colorea el CSS según el tema
# (utils/marca.py), para que se lea bien en modo claro y oscuro.
st.logo(str(LOGO_PARTES_FILE), icon_image=str(LOGO_ICON_FILE), size="large")

PAGINAS = {
    "Panel principal": [
        st.Page("views/dashboard.py", title="Dashboard general", icon=":material/space_dashboard:",
                url_path="dashboard", default=True),
    ],
    "Gestión de datos": [
        st.Page("views/dataset.py", title="Gestión del dataset", icon=":material/database:", url_path="dataset"),
        st.Page("views/preparacion.py", title="Preparación y limpieza", icon=":material/cleaning_services:",
                url_path="preparacion"),
    ],
    "Análisis": [
        st.Page("views/eda.py", title="Análisis exploratorio", icon=":material/query_stats:", url_path="eda"),
        st.Page("views/temporal.py", title="Análisis temporal", icon=":material/calendar_month:",
                url_path="temporal"),
        st.Page("views/clima.py", title="Análisis climático", icon=":material/thermostat:", url_path="clima"),
    ],
    "Modelado": [
        st.Page("views/prediccion.py", title="Predicción de precios", icon=":material/trending_up:",
                url_path="prediccion"),
        st.Page("views/laboratorio_ml.py", title="Laboratorio de ML", icon=":material/science:",
                url_path="laboratorio_ml"),
    ],
    "Documentación": [
        st.Page("views/reportes.py", title="Reportes", icon=":material/download:", url_path="reportes"),
        st.Page("views/crisp_dm.py", title="Metodología CRISP-DM", icon=":material/account_tree:",
                url_path="crisp_dm"),
        st.Page("views/informacion.py", title="Información del sistema", icon=":material/info:",
                url_path="informacion"),
    ],
}

pagina = st.navigation(PAGINAS, position="sidebar", expanded=True)
seccion_actual = next((nombre for nombre, paginas in PAGINAS.items() for p in paginas if p.title == pagina.title), "")
registrar_navegacion(seccion_actual, pagina.title)
estado = state.coca()
datos = estado["proc"] if estado else None
barra_lateral(estado["meta"] if estado else None, datos)
encabezado_app(estado["meta"] if estado else None, datos)
pagina.run()
pie_pagina()
