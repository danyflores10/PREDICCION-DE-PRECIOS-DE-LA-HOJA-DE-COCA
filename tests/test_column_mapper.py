"""Pruebas del reconocimiento automático y la validación del mapeo de columnas."""
from __future__ import annotations

from services.column_mapper import (
    CAMPOS_CLIMA,
    detectar_mapeo,
    inferir_moneda,
    inferir_unidad_peso,
    validar_mapeo,
)


def test_reconoce_columnas_del_dataset_demo(demo_raw):
    mapeo = detectar_mapeo(list(demo_raw.columns))
    assert mapeo["fecha"] == "Fecha"
    assert mapeo["precio"] == "Precio (Bs/lb)"
    assert mapeo["cantidad"] == "Cantidad (lb)"
    assert mapeo["monto"] == "Monto total (Bs)"
    assert mapeo["regional"] == "Regional"
    assert mapeo["tipo_registro"] == "Tipo de registro"


def test_reconoce_sinonimos_y_variantes():
    columnas = ["GESTIÓN", "Región", "precio_libra", "Clase", "peso_kg", "Importe"]
    mapeo = detectar_mapeo(columnas)
    assert mapeo["anio"] == "GESTIÓN"
    assert mapeo["regional"] == "Región"
    assert mapeo["precio"] == "precio_libra"
    assert mapeo["calidad"] == "Clase"
    assert mapeo["cantidad"] == "peso_kg"
    assert mapeo["monto"] == "Importe"


def test_una_columna_no_se_asigna_dos_veces():
    mapeo = detectar_mapeo(["Precio", "Fecha"])
    usadas = [v for v in mapeo.values() if v]
    assert len(usadas) == len(set(usadas))


def test_reconoce_columnas_climaticas():
    columnas = ["Fecha", "Estación meteorológica", "Temperatura mínima (°C)", "Temperatura máxima (°C)",
                "Temperatura promedio (°C)", "Precipitación (mm)", "Humedad relativa (%)"]
    mapeo = detectar_mapeo(columnas, CAMPOS_CLIMA)
    assert mapeo["temp_min"] == "Temperatura mínima (°C)"
    assert mapeo["temp_max"] == "Temperatura máxima (°C)"
    assert mapeo["temp_prom"] == "Temperatura promedio (°C)"
    assert mapeo["precipitacion"] == "Precipitación (mm)"
    assert mapeo["humedad"] == "Humedad relativa (%)"
    assert mapeo["estacion_met"] == "Estación meteorológica"


def test_validacion_del_mapeo():
    assert validar_mapeo({"fecha": "F", "precio": "P"}, ["F", "P"]) == []
    errores = validar_mapeo({"fecha": None, "anio": None, "precio": None}, ["F"])
    assert any("fecha" in e for e in errores) and any("precio" in e for e in errores)
    errores = validar_mapeo({"fecha": "F", "precio": "F"}, ["F"])
    assert any("varios campos" in e for e in errores)


def test_inferencia_de_unidades_y_moneda():
    assert inferir_unidad_peso("Precio (Bs/kg)") == "kg"
    assert inferir_unidad_peso("Cantidad (lb)") == "lb"
    assert inferir_unidad_peso("Taques vendidos") == "taque"
    assert inferir_unidad_peso("Precio") is None
    assert inferir_moneda("Precio USD") == "USD"
    assert inferir_moneda("Precio (Bs/lb)") == "Bs"
