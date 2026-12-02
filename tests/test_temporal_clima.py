"""Pruebas del análisis temporal (frecuencias, huecos, descomposición) y del análisis climático."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from services import climate, temporal
from services.column_mapper import CAMPOS_CLIMA, detectar_mapeo
from services.data_loader import leer_ruta
from services.etl import ejecutar_etl
from utils.config import DEMO_CLIMA_FILE


def _proc(filas):
    df = pd.DataFrame(filas, columns=["Fecha", "Regional", "Precio"])
    return ejecutar_etl(df, {"fecha": "Fecha", "regional": "Regional", "precio": "Precio"}, {})[0]


def test_serie_mensual_conserva_huecos_sin_rellenar():
    proc = _proc([["2024-01-10", "Coroico", 30], ["2024-03-10", "Coroico", 34]])
    serie = temporal.serie_mensual(proc)
    assert len(serie) == 3
    assert np.isnan(serie.loc[1, "valor"]) and serie.loc[1, "n_obs"] == 0


def test_registros_anuales_no_se_mezclan_con_mensuales():
    proc = _proc([["2024-01-10", "Coroico", 30], ["2024-02-10", "Coroico", 31], ["2023", "Coroico", 25]])
    assert temporal.resumen_granularidad(proc)["mensaje"]
    assert temporal.serie_mensual(proc)["periodo"].min() == pd.Timestamp("2024-01-01")
    anuales = temporal.serie_anual_registros_anuales(proc)
    assert anuales["anio"].tolist() == [2023]


def test_suficiencia_para_descomposicion():
    proc = _proc([[f"2024-{m:02d}-01", "Coroico", 30 + m] for m in range(1, 13)])
    serie = temporal.serie_mensual(proc)
    assert not temporal.evaluar_suficiencia(serie)["suficiente"]
    assert not temporal.descomponer(serie)["ok"]


def test_medias_moviles_solo_con_ventanas_completas():
    serie = pd.DataFrame({"periodo": pd.date_range("2024-01-01", periods=5, freq="MS"), "valor": [1, 2, 3, 4, 5]})
    mm = temporal.medias_moviles(serie, (3,))
    assert mm["mm_3"].isna().sum() == 2 and mm["mm_3"].iloc[-1] == pytest.approx(4.0)


def test_descomposicion_del_dataset_demo(demo_proc):
    proc, _ = demo_proc
    serie = temporal.serie_mensual(proc[proc["es_valido"]])
    resultado = temporal.descomponer(serie, "multiplicativo", "stl")
    assert resultado["ok"]
    assert 0 <= resultado["fuerza_estacional"] <= 1
    assert len(resultado["indices"]) == 12
    assert temporal.interpretar_estacionalidad(resultado["indices"], True)


@pytest.fixture(scope="module")
def clima_mensual():
    df, _ = leer_ruta(DEMO_CLIMA_FILE)
    return climate.preparar_clima(df, detectar_mapeo(list(df.columns), CAMPOS_CLIMA))


def test_preparar_clima(clima_mensual):
    mensual, reporte = clima_mensual
    assert reporte["frecuencia_detectada"] == "Mensual"
    assert len(reporte["estaciones"]) == 6
    assert mensual["provincia"].notna().all()


def test_clima_diario_se_agrega_a_mensual():
    fechas = pd.date_range("2024-01-01", "2024-02-29", freq="D")
    df = pd.DataFrame({"Fecha": fechas, "Estación": "Coroico", "Precipitación (mm)": 1.0,
                       "Temperatura promedio (°C)": 20.0})
    mensual, reporte = climate.preparar_clima(df, detectar_mapeo(list(df.columns), CAMPOS_CLIMA))
    assert reporte["frecuencia_detectada"] == "Diaria"
    assert mensual["precipitacion"].tolist() == [31.0, 29.0]


@pytest.mark.parametrize("nivel", ["regional", "provincia", "general"])
def test_union_y_correlaciones(demo_proc, clima_mensual, nivel):
    proc, _ = demo_proc
    unido, info = climate.unir_precio_clima(proc[proc["es_valido"]], clima_mensual[0], nivel)
    assert info["meses"] > 100
    crudas = climate.tabla_correlaciones(unido, info["variables"], info["grupo"])
    anom = climate.tabla_correlaciones(unido, info["variables"], info["grupo"], usar_anomalias=True)
    assert {"Pearson r", "Spearman ρ", "p (Spearman)"} <= set(crudas.columns)
    assert crudas["Pearson r"].between(-1, 1).all() and anom["Spearman ρ"].between(-1, 1).all()
    assert climate.evaluar_hipotesis_frio(crudas, anom)["aplica"]


def test_anomalias_eliminan_estacionalidad(demo_proc, clima_mensual):
    proc, _ = demo_proc
    unido, info = climate.unir_precio_clima(proc[proc["es_valido"]], clima_mensual[0], "general")
    anom = climate.anomalias(unido, ["precio_medio"], None)
    medias_mes = anom.groupby("mes")["precio_medio"].mean()
    assert medias_mes.abs().max() < 1e-9
