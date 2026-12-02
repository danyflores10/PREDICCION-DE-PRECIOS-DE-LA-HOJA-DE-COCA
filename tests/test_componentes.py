"""Pruebas de los componentes visuales del tema violeta (funciones puras, sin interfaz)."""
from __future__ import annotations

import pandas as pd

from components import charts
from components.kpi import KPI, insignia_delta, sparkline_svg, tarjeta_kpi_html
from components.widgets import iniciales
from utils.config import COLOR_CALIDAD, GRADIENTES, SERIES


def test_iniciales_de_regionales():
    assert iniciales("Trinidad Pampa") == "TP"
    assert iniciales("Coroico") == "CO"
    assert iniciales("San Juan Santiago Tocoroni – Conchitas") == "SJ"
    assert iniciales("") == "—"


def test_color_de_etiquetas_dentro_de_rellenos():
    # Rellenos oscuros llevan texto blanco; los claros, texto casi negro.
    assert charts.color_texto(COLOR_CALIDAD["Especial"]) == "#FFFFFF"
    assert charts.color_texto(COLOR_CALIDAD["Tercera"]) == "#1E1B2E"
    assert charts.color_texto(SERIES[0]) == "#FFFFFF"


def test_degradados_definidos_para_toda_la_paleta():
    assert all(color in GRADIENTES for color in SERIES)


def test_insignia_de_variacion():
    assert insignia_delta(None) == ""
    neutra = insignia_delta(2.5)
    assert "neutro" in neutra and "+2,5 %" in neutra
    assert "baja" in insignia_delta(-1.2, "sube_bueno")
    assert "sube" in insignia_delta(3.0, "sube_bueno")
    assert "baja" in insignia_delta(3.0, "sube_malo")


def test_sparkline():
    svg = sparkline_svg([30.0, 31.5, 29.8, 33.2])
    assert svg.startswith("<svg") and "polyline" in svg
    assert sparkline_svg([1.0]) == ""
    assert sparkline_svg(None) == ""


def test_tarjeta_kpi_escapa_el_texto():
    html = tarjeta_kpi_html(KPI("<script>x</script>", "1", estilo="cabecera"))
    assert "<script>" not in html and "&lt;script&gt;" in html
    largo = tarjeta_kpi_html(KPI("Modelo", "Gradient Boosting"))
    assert "ac-kpi-value largo" in largo


def test_barras_con_pista_y_progreso():
    df = pd.DataFrame({"anio": ["2024", "2025"], "A": [40.0, 42.0], "B": [38.0, 39.5]})
    fig = charts.barras_pista(df, "anio", ["A", "B"], ["A", "B"], SERIES[:2])
    assert len(fig.data) == 4  # una pista y una serie por columna
    assert fig.layout.yaxis.range[0] == 0
    fig = charts.barras_progreso(pd.DataFrame({"r": ["x", "y"], "v": [3.0, 5.0], "g": ["P", "Q"]}), "r", "v", grupo="g")
    assert list(fig.layout.yaxis.categoryarray) == ["y", "x"]


def test_intervalos_requieren_bandas():
    fc = pd.DataFrame({"periodo": pd.date_range("2027-01-01", periods=3, freq="MS"), "estimacion": [40.0, 41.0, 42.0]})
    assert charts.intervalos_pronostico(fc) is None
    fc = fc.assign(li_80=fc["estimacion"] - 1, ls_80=fc["estimacion"] + 1, li_95=fc["estimacion"] - 2,
                   ls_95=fc["estimacion"] + 2)
    fig = charts.intervalos_pronostico(fc)
    assert fig is not None and len(fig.data) == 3
