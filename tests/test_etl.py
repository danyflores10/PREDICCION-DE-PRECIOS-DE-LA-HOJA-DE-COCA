"""Pruebas del proceso ETL: tipos, fechas, homologación, duplicados, atípicos e imputación."""
from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from services.column_mapper import detectar_mapeo
from services.etl import ErrorETL, a_numerico, convertir_fechas, ejecutar_etl, homologar_regional
from utils.config import REGIONAL_NOMBRES


def _etl(df, **opciones):
    return ejecutar_etl(df, detectar_mapeo(list(df.columns)), opciones)


def test_conversion_numerica_con_formatos_locales():
    serie = pd.Series(["1.234,56", "45,5", "Bs 30", "1,234.5", "", None, "abc", 12])
    resultado = a_numerico(serie)
    esperado = [1234.56, 45.5, 30.0, 1234.5, np.nan, np.nan, np.nan, 12.0]
    np.testing.assert_allclose(resultado.to_numpy(), esperado, equal_nan=True)


def test_conversion_de_fechas_y_granularidad():
    fechas = pd.Series(["2024-03-15", "15/03/2024", "2024-05", "2023", "", "texto"])
    convertidas, granularidad, invalidas = convertir_fechas(fechas)
    assert convertidas.iloc[0] == pd.Timestamp("2024-03-15")
    assert convertidas.iloc[1] == pd.Timestamp("2024-03-15")
    assert convertidas.iloc[2] == pd.Timestamp("2024-05-01") and granularidad.iloc[2] == "Mensual"
    assert granularidad.iloc[3] == "Anual"
    assert invalidas == 2


def test_fecha_desde_anio_y_mes():
    fechas, granularidad, _ = convertir_fechas(None, pd.Series([2020, 2021]), pd.Series([3, None]))
    assert fechas.iloc[0] == pd.Timestamp("2020-03-01") and granularidad.iloc[0] == "Mensual"
    assert granularidad.iloc[1] == "Anual"


def test_homologacion_de_regionales():
    serie = pd.Series([" coroico", "CORIPATA", "huancane", "San Juan Santiago Tocoroni - Conchitas", "Otra zona"])
    homologada, correcciones, no_reconocidas = homologar_regional(serie)
    assert homologada.tolist()[:4] == ["Coroico", "Coripata", "Huancané", "San Juan Santiago Tocoroni – Conchitas"]
    assert no_reconocidas == ["Otra zona"]
    assert len(correcciones) == 4


def test_etl_no_elimina_ni_inventa(df_pequeno):
    proc, rep = _etl(df_pequeno)
    assert len(proc) == len(df_pequeno)                      # no se eliminan filas
    assert rep["duplicados"] == 1 and proc["es_duplicado"].sum() == 1
    assert rep["faltantes_precio"] == 1                      # el faltante se conserva
    assert proc["precio_bs_lb"].isna().sum() == 1
    assert rep["imputados"] == 0
    assert set(proc["regional"].dropna()) <= set(REGIONAL_NOMBRES)
    assert set(proc["calidad"].dropna()) <= {"Especial", "Primera", "Segunda", "Tercera"}
    assert rep["fechas_invalidas"] == 1
    assert not proc.loc[proc["fecha"].isna(), "es_valido"].any()
    assert (proc["tipo_registro"] == "Faltante").sum() == 1


def test_etl_marca_precio_fuera_de_rango(df_pequeno):
    proc, rep = _etl(df_pequeno)
    fila = proc[proc["precio_bs_lb"] == 300]
    assert len(fila) == 1 and bool(fila["fuera_rango_ref"].iloc[0])
    assert rep["fuera_rango_ref"] == 1


def test_eliminar_duplicados_es_opcional(df_pequeno):
    proc, rep = _etl(df_pequeno, eliminar_duplicados=True)
    assert len(proc) == len(df_pequeno) - 1
    assert rep["duplicados_eliminados"] == 1


@pytest.mark.parametrize("metodo", ["mediana_regional_mensual", "interpolacion_lineal"])
def test_imputacion_documentada(demo_raw, metodo):
    proc, rep = ejecutar_etl(demo_raw, detectar_mapeo(list(demo_raw.columns)), {"imputacion": metodo})
    imputados = proc[proc["estado_precio"] == "Imputado"]
    assert rep["imputados"] == len(imputados) > 0
    assert imputados["metodo_imputacion"].notna().all()
    assert (imputados["tipo_registro"] == "Imputado").all()
    assert imputados["precio_bs_lb"].between(20, 80).all()


def test_estandarizacion_de_unidades():
    df = pd.DataFrame({"Fecha": ["2024-01-01"], "Precio (USD/kg)": [10.0], "Cantidad (kg)": [10.0]})
    proc, rep = _etl(df)
    assert rep["unidades"] == {"precio": "kg", "cantidad": "kg", "moneda": "USD"}
    assert proc.loc[0, "precio_bs_lb"] == pytest.approx(10 * 6.96 / 2.204623, rel=1e-4)
    assert proc.loc[0, "cantidad_lb"] == pytest.approx(22.04623, rel=1e-4)


def test_error_sin_columna_de_precio():
    with pytest.raises(ErrorETL):
        ejecutar_etl(pd.DataFrame({"Fecha": ["2024-01-01"]}), {"fecha": "Fecha"}, {})


def test_etl_dataset_demo(demo_proc):
    proc, rep = demo_proc
    assert len(proc) == rep["antes"]["filas"]
    assert rep["duplicados"] == 45
    assert proc["regional"].nunique() == 17
    assert proc["provincia"].nunique() == 3
    validos = proc.loc[proc["es_valido"], "precio_bs_lb"]
    assert validos.between(20, 80).all()
    assert rep["atipicos"] > 0 and proc["es_atipico"].sum() == rep["atipicos"]
    assert set(proc["origen_dato"]) == {"Simulado"}
    assert len(rep["pasos"]) >= 10
