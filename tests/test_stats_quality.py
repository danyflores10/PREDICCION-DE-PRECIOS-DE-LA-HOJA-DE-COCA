"""Pruebas de estadística descriptiva, frecuencias, correlaciones y calidad de datos."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from services import quality, stats_service


def test_estadistica_descriptiva_valores_conocidos():
    datos = pd.Series([2, 4, 4, 4, 5, 5, 7, 9])
    d = stats_service.estadistica_descriptiva(datos)
    assert d["n"] == 8
    assert d["media"] == pytest.approx(5.0)
    assert d["mediana"] == pytest.approx(4.5)
    assert d["moda"] == 4 and d["frecuencia_moda"] == 3
    assert d["varianza"] == pytest.approx(np.var(datos, ddof=1))
    assert d["q1"] == pytest.approx(4.0) and d["q3"] == pytest.approx(5.5)
    assert d["iqr"] == pytest.approx(1.5)


def test_descriptiva_de_serie_vacia():
    assert stats_service.estadistica_descriptiva(pd.Series([], dtype=float)) == {"n": 0}


def test_tabla_de_frecuencias_suma_n():
    x = pd.Series(np.random.default_rng(0).normal(40, 5, 500))
    tabla = stats_service.tabla_frecuencias(x)
    assert tabla["fi"].sum() == 500
    assert tabla["Hi (%)"].iloc[-1] == pytest.approx(100.0)
    assert len(tabla) == stats_service.numero_clases_sturges(500)


def test_correlacion_perfecta_y_texto():
    x = pd.Series(range(10))
    res = stats_service.correlacion(x, x * 2 + 1)
    assert res["r"] == pytest.approx(1.0)
    texto = stats_service.interpretar_correlacion(res["r"], res["p"], res["n"], "X", "Y")
    assert "positiva" in texto and "causalidad" in texto
    assert stats_service.correlacion(pd.Series([1, 1, 1]), pd.Series([1, 2, 3]))["n"] == 3


def test_fuerza_de_la_correlacion():
    assert stats_service.fuerza_correlacion(0.05) == "despreciable"
    assert stats_service.fuerza_correlacion(-0.4) == "moderada"
    assert stats_service.fuerza_correlacion(0.85) == "muy fuerte"


def test_texto_valor_p():
    assert stats_service.texto_p(0.0001) == "p < 0,001"
    assert stats_service.texto_p(0.0456) == "p = 0,046"


def test_kruskal_detecta_diferencias():
    df = pd.DataFrame({"g": ["a"] * 30 + ["b"] * 30, "v": list(range(30)) + list(range(100, 130))})
    assert stats_service.prueba_kruskal(df, "g", "v")["p"] < 0.05


def test_resumen_de_calidad(demo_proc):
    proc, rep = demo_proc
    res = quality.resumen_calidad(proc)
    assert res["duplicados"] == rep["duplicados"]
    assert 0 < res["completitud"] <= 100
    assert res["validos"] == rep["validos"]
    assert quality.nivel_calidad(99)[0] == "Excelente"
    tipos = quality.conteo_tipo_registro(proc)
    assert tipos["registros"].sum() == len(proc)
    assert quality.faltantes_por_campo(proc)["faltantes"].ge(0).all()
