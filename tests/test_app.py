"""Pruebas de integración de la interfaz: cada página se ejecuta sin excepciones (streamlit.testing)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

APP = Path(__file__).resolve().parent.parent / "app.py"
PAGINAS = {
    "views/dashboard.py": "Dashboard general",
    "views/dataset.py": "Gestión del dataset",
    "views/preparacion.py": "Preparación y limpieza de datos",
    "views/eda.py": "Análisis exploratorio de datos",
    "views/temporal.py": "Análisis temporal y estacional",
    "views/clima.py": "Análisis climático",
    "views/prediccion.py": "Predicción de precios de la hoja de coca",
    "views/laboratorio_ml.py": "Laboratorio de Machine Learning",
    "views/reportes.py": "Reportes",
    "views/crisp_dm.py": "Metodología CRISP-DM",
    "views/informacion.py": "Información del sistema",
}


def _titulo(at: AppTest) -> str | None:
    for md in at.markdown:
        coincidencia = re.search(r'class="ac-page-h">(.*?)</div>', md.value)
        if coincidencia:
            return coincidencia.group(1)
    return None


def _boton(at: AppTest, texto: str):
    for boton in at.button:
        if boton.label == texto:
            return boton
    raise AssertionError(f"No se encontró el botón «{texto}»")


@pytest.fixture(scope="module")
def app() -> AppTest:
    at = AppTest.from_file(str(APP), default_timeout=300)
    at.run()
    assert not at.exception
    return at


@pytest.mark.parametrize("pagina, titulo", PAGINAS.items())
def test_paginas_sin_errores(app, pagina, titulo):
    app.switch_page(pagina)
    app.run()
    assert not app.exception, [e.value for e in app.exception]
    assert not app.error, [e.value for e in app.error]
    assert _titulo(app) == titulo


def test_pronostico_automatico_al_abrir_la_pagina(app):
    app.session_state["pronostico"] = None
    app.switch_page("views/prediccion.py")
    app.run()
    assert not app.exception
    assert app.session_state["pronostico"] is not None
    assert len(app.get("plotly_chart")) >= 3


def test_pronostico_desde_la_interfaz(app):
    app.switch_page("views/prediccion.py")
    app.run()
    _boton(app, "Generar pronóstico").click()
    app.run()
    assert not app.exception
    assert len(app.get("plotly_chart")) >= 3


def test_laboratorio_desde_la_interfaz(app):
    app.switch_page("views/laboratorio_ml.py")
    app.run()
    _boton(app, "Entrenar y evaluar modelos").click()
    app.run()
    assert not app.exception
    assert app.session_state["ml"]["fuente"] == "cafe"


def test_reproceso_etl_desde_la_interfaz(app):
    app.switch_page("views/preparacion.py")
    app.run()
    app.radio[0].set_value("mediana_regional_mensual")
    _boton(app, "Ejecutar proceso ETL").click()
    app.run()
    assert not app.exception
    assert app.session_state["coca"]["reporte"]["imputados"] > 0
