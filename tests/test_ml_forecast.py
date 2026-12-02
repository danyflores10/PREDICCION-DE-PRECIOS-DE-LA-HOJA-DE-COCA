"""Pruebas del laboratorio de ML (sin fuga de datos) y del pronóstico."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from services import forecast, ml_lab


@pytest.fixture()
def caracteristicas(serie_panel):
    panel = ml_lab.preparar_panel(serie_panel, "fecha", "precio", "grupo", "cantidad")
    return panel, ml_lab.construir_caracteristicas(panel)


def test_rezagos_usan_solo_meses_anteriores(caracteristicas):
    panel, feat = caracteristicas
    grupo = panel[panel["grupo"] == "A"].set_index("periodo")["y"]
    fila = feat[feat["grupo"] == "A"].iloc[5]
    anterior = fila["periodo"] - pd.DateOffset(months=1)
    assert fila["lag_1"] == pytest.approx(grupo.loc[anterior])
    assert fila["lag_12"] == pytest.approx(grupo.loc[fila["periodo"] - pd.DateOffset(months=12)])
    ultimos3 = grupo.loc[fila["periodo"] - pd.DateOffset(months=3):anterior]
    assert fila["media_movil_3"] == pytest.approx(ultimos3.mean())


def test_division_cronologica_sin_solapamiento(caracteristicas):
    _, feat = caracteristicas
    entrenamiento, prueba, corte = ml_lab.division_cronologica(feat, 0.2)
    assert feat.loc[entrenamiento, "periodo"].max() < corte <= feat.loc[prueba, "periodo"].min()
    assert not (entrenamiento & prueba).any()


def test_validacion_cruzada_temporal(caracteristicas):
    _, feat = caracteristicas
    for idx_a, idx_v in ml_lab.particiones_temporales(feat["periodo"], 4):
        assert feat["periodo"].iloc[idx_a].max() < feat["periodo"].iloc[idx_v].min()


def test_metricas_conocidas():
    m = ml_lab.metricas([1, 2, 3], [1, 2, 4])
    assert m["MAE"] == pytest.approx(1 / 3)
    assert m["MSE"] == pytest.approx(1 / 3)
    assert m["RMSE"] == pytest.approx(np.sqrt(1 / 3))


def test_modelo_de_referencia():
    X = pd.DataFrame({"lag_1": [10.0, 12.0], "lag_12": [9.0, 11.0]})
    assert ml_lab.ReferenciaRegressor("lag_1").fit(X).predict(X).tolist() == [10.0, 12.0]
    assert ml_lab.ReferenciaRegressor("lag_1", "diferencia").predict(X).tolist() == [0.0, 0.0]
    assert ml_lab.ReferenciaRegressor("lag_12", "diferencia").predict(X).tolist() == [-1.0, -1.0]


@pytest.mark.parametrize("objetivo", ["diferencia", "nivel"])
def test_entrenar_y_evaluar(caracteristicas, objetivo):
    _, feat = caracteristicas
    params = {"rf_n_estimators": 40, "gb_n_estimators": 40}
    res = ml_lab.entrenar_y_evaluar(feat, list(ml_lab.MODELOS), params, 0.2, 3, objetivo)
    tabla = ml_lab.tabla_comparativa(res)
    assert set(tabla["modelo"]) == set(ml_lab.MODELOS)
    assert res["mejor"] == res["resumen_cv"].iloc[0]["modelo"]
    assert {"MAE", "MSE", "RMSE", "R²"} <= set(tabla.columns)
    assert len(res["predicciones"]) == res["n_prueba"]
    assert "random_forest" in res["importancias"]


def test_guardar_y_cargar_modelo(caracteristicas, tmp_path):
    _, feat = caracteristicas
    res = ml_lab.entrenar_y_evaluar(feat, ["ridge"], None, 0.2, 3)
    ruta = ml_lab.guardar_modelo(res["pipelines"]["ridge"], "prueba", {"origen": "test"}, tmp_path)
    cargado = ml_lab.cargar_modelo(ruta)
    assert cargado["metadatos"]["origen"] == "test"
    X = feat[res["variables"]].head(3)
    np.testing.assert_allclose(cargado["modelo"].predict(X), res["pipelines"]["ridge"].predict(X))


def test_pronostico_con_intervalos(demo_proc):
    proc, _ = demo_proc
    panel = forecast.serie_objetivo(proc)
    res = forecast.ejecutar_pronostico(panel, ["ultimo_valor", "ridge"], horizonte=6)
    assert res["ok"]
    fc = res["pronostico"]
    assert len(fc) == 6
    ancho = fc["ls_95"] - fc["li_95"]
    assert (ancho.diff().dropna() > 0).all()             # la incertidumbre crece con el horizonte
    assert (fc["li_80"] > fc["li_95"]).all()
    assert forecast.interpretar_pronostico(res)


def test_pronostico_con_datos_insuficientes(serie_panel):
    corta = serie_panel[serie_panel["fecha"] < "2016-01-01"]
    panel = ml_lab.preparar_panel(corta, "fecha", "precio", None, None)
    res = forecast.ejecutar_pronostico(panel, ["ridge"], horizonte=3)
    assert not res["ok"] and "meses" in res["mensaje"]
