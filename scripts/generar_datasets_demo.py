"""Genera los datasets de DEMOSTRACIÓN (simulados) del sistema ADEPCOCA Analytics.

Este script es reproducible (semilla fija) y documenta todos los supuestos.

1. ``coca_adepcoca_2010_2026.csv``
   Se construye a partir de la estructura del dataset sintético de café
   (fechas, cantidades y calidad de 60.000 transacciones), reemplazando:

   * las regionales por las 17 regionales de ADEPCOCA (Nor Yungas, Sud Yungas e
     Inquisivi), con pesos de participación definidos como supuesto de simulación;
   * el precio por un modelo multiplicativo de precio por libra (Bs/lb):
     tendencia de largo plazo x estacionalidad mensual x calidad x regional x
     choque de mercado AR(1) x ruido de transacción, acotado a 20 - 80 Bs/lb;
   * se agregan los campos Provincia, Mercado, Monto total, Tipo de registro y Fuente.

   Para que el módulo ETL pueda demostrarse, se incorporan de forma INTENCIONAL y
   DOCUMENTADA: valores faltantes, duplicados exactos, fechas vacías, nombres con
   formato inconsistente y precios atípicos. Todas las filas son "Simulado".

2. ``clima_yungas_2010_2026.csv``
   Serie mensual simulada de seis estaciones de referencia con patrones
   estacionales típicos de los Yungas (época lluviosa noviembre - marzo).
   NO son registros del SENAMHI; reemplácelos por datos oficiales para un estudio real.

Uso:
    python scripts/generar_datasets_demo.py
"""
from __future__ import annotations

import sys
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from utils.config import (  # noqa: E402
    DEMO_CAFE_FILE,
    DEMO_CLIMA_FILE,
    DEMO_COCA_FILE,
    MERCADO_REFERENCIA,
    PROVINCIA_POR_REGIONAL,
    REGIONAL_NOMBRES,
)

SEMILLA = 20261130

# --- Supuestos de simulación (NO son parámetros reales de mercado) -----------
PESO_REGIONAL = {
    "Coroico": 8, "Coripata": 9, "Arapata": 6, "Milluhuaya": 5, "Trinidad Pampa": 6,
    "Suapi Quilo Quilo": 4, "Cruz Loma Nueva Esperanza": 4,
    "San Juan Santiago Tocoroni – Conchitas": 4, "Chulumani": 8, "Huancané": 5,
    "Irupana": 7, "Chicaloma": 5, "Yanacachi": 5, "Chamaca": 4, "La Asunta": 9,
    "Llojeta": 4, "Inquisivi": 5,
}
FACTOR_REGIONAL = {
    "Coroico": 1.04, "Coripata": 1.05, "Arapata": 1.01, "Milluhuaya": 0.99,
    "Trinidad Pampa": 1.00, "Suapi Quilo Quilo": 0.98, "Cruz Loma Nueva Esperanza": 0.97,
    "San Juan Santiago Tocoroni – Conchitas": 0.96, "Chulumani": 1.03, "Huancané": 0.99,
    "Irupana": 1.02, "Chicaloma": 1.00, "Yanacachi": 0.98, "Chamaca": 0.97,
    "La Asunta": 0.95, "Llojeta": 0.96, "Inquisivi": 0.93,
}
MAPA_CALIDAD = {"Premium": "Especial", "Primera": "Primera", "Segunda": "Segunda", "Tercera": "Tercera"}
FACTOR_CALIDAD = {"Especial": 1.16, "Primera": 1.05, "Segunda": 0.96, "Tercera": 0.87}
# Estacionalidad mensual supuesta: mayor precio en época lluviosa, menor en seca.
FACTOR_MES = {1: 1.055, 2: 1.075, 3: 1.030, 4: 0.985, 5: 0.955, 6: 0.935,
              7: 0.945, 8: 0.960, 9: 0.990, 10: 1.005, 11: 1.020, 12: 1.045}
PRECIO_MIN, PRECIO_MAX = 20.0, 80.0


def _sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _reflejar(valores: np.ndarray, minimo: float, maximo: float) -> np.ndarray:
    """Refleja los valores fuera de rango para evitar acumulaciones artificiales en los límites."""
    v = valores.copy()
    v = np.where(v < minimo, minimo + (minimo - v) * 0.5, v)
    v = np.where(v > maximo, maximo - (v - maximo) * 0.5, v)
    return np.clip(v, minimo, maximo)


def generar_coca(rng: np.random.Generator) -> pd.DataFrame:
    """Transforma la estructura del dataset de café en registros simulados de hoja de coca."""
    cafe = pd.read_csv(DEMO_CAFE_FILE, encoding="utf-8-sig")
    fechas = pd.to_datetime(cafe["Fecha"])
    n = len(cafe)

    # Regional y provincia
    nombres = list(PESO_REGIONAL.keys())
    pesos = np.array([PESO_REGIONAL[r] for r in nombres], dtype=float)
    regional = rng.choice(nombres, size=n, p=pesos / pesos.sum())
    provincia = np.array([PROVINCIA_POR_REGIONAL[r] for r in regional])
    calidad = cafe["Calidad"].map(MAPA_CALIDAD).to_numpy()
    cantidad = cafe["Cantidad (lb)"].to_numpy(dtype=float)

    # Tendencia de largo plazo (Bs/lb) con un ciclo plurianual suave
    t = ((fechas - pd.Timestamp("2010-01-01")).dt.days / 365.25).to_numpy()
    tendencia = 26.8 + 1.22 * t + 1.6 * np.sin(2 * np.pi * t / 5.5)

    # Choque de mercado mensual AR(1) común a todas las regionales
    periodos = fechas.dt.to_period("M")
    meses_unicos = np.sort(periodos.unique())
    choque = np.zeros(len(meses_unicos))
    for i in range(1, len(meses_unicos)):
        choque[i] = 0.72 * choque[i - 1] + rng.normal(0, 0.022)
    choque_mes = pd.Series(choque, index=meses_unicos)
    choque_fila = choque_mes.reindex(periodos).to_numpy()

    # Variación regional-mensual pequeña
    clave_rm = pd.Series(regional).astype(str) + "|" + periodos.astype(str).to_numpy()
    unicos_rm = clave_rm.unique()
    ruido_rm = pd.Series(rng.normal(0, 0.012, len(unicos_rm)), index=unicos_rm)
    ruido_rm_fila = ruido_rm.reindex(clave_rm).to_numpy()

    estacional = fechas.dt.month.map(FACTOR_MES).to_numpy()
    f_calidad = np.array([FACTOR_CALIDAD[c] for c in calidad])
    f_regional = np.array([FACTOR_REGIONAL[r] for r in regional])
    f_cantidad = 1.0 - 0.00015 * (cantidad - 100.0)  # lotes grandes, precio levemente menor
    ruido = rng.normal(0, 0.055, n)

    precio = (tendencia * estacional * f_calidad * f_regional * f_cantidad
              * np.exp(choque_fila + ruido_rm_fila + ruido))

    # Valores atípicos intencionales (variaciones extremas plausibles)
    idx_alto = rng.choice(n, size=int(n * 0.0025), replace=False)
    precio[idx_alto] *= rng.uniform(1.30, 1.55, len(idx_alto))
    idx_bajo = rng.choice(np.setdiff1d(np.arange(n), idx_alto), size=int(n * 0.001), replace=False)
    precio[idx_bajo] *= rng.uniform(0.66, 0.78, len(idx_bajo))
    precio = np.round(_reflejar(precio, PRECIO_MIN, PRECIO_MAX), 2)

    df = pd.DataFrame({
        "ID registro": [f"ADP-{i + 1:06d}" for i in range(n)],
        "Fecha": fechas.dt.strftime("%Y-%m-%d"),
        "Regional": regional,
        "Provincia": provincia,
        "Mercado": MERCADO_REFERENCIA,
        "Calidad": calidad,
        "Cantidad (lb)": cantidad,
        "Precio (Bs/lb)": precio,
    })
    df["Monto total (Bs)"] = np.round(df["Cantidad (lb)"] * df["Precio (Bs/lb)"], 2)
    df["Tipo de registro"] = "Simulado"
    df["Fuente"] = "Simulación académica (estructura de registros de mercado)"

    # ---- Problemas de calidad INTENCIONALES para demostrar el ETL ----------
    idx = rng.permutation(n)
    pos = 0

    def tomar(k: int) -> np.ndarray:
        nonlocal pos
        sel = idx[pos:pos + k]
        pos += k
        return sel

    df.loc[tomar(int(n * 0.0035)), ["Precio (Bs/lb)", "Monto total (Bs)"]] = np.nan
    df.loc[tomar(int(n * 0.0015)), ["Cantidad (lb)", "Monto total (Bs)"]] = np.nan
    df.loc[tomar(int(n * 0.0005)), "Calidad"] = np.nan
    df.loc[tomar(6), "Fecha"] = np.nan
    sel = tomar(int(n * 0.004))
    df.loc[sel, "Regional"] = df.loc[sel, "Regional"].str.upper()
    sel = tomar(int(n * 0.003))
    df.loc[sel, "Regional"] = "  " + df.loc[sel, "Regional"] + " "
    sel = tomar(int(n * 0.002))
    df.loc[sel, "Regional"] = df.loc[sel, "Regional"].map(lambda s: _sin_acentos(s).lower())
    sel = tomar(int(n * 0.001))
    df.loc[sel, "Regional"] = df.loc[sel, "Regional"].str.replace("–", "-", regex=False)
    sel = tomar(int(n * 0.001))
    df.loc[sel, "Calidad"] = df.loc[sel, "Calidad"].str.lower()

    duplicados = df.sample(n=45, random_state=SEMILLA)
    df = pd.concat([df, duplicados], ignore_index=True)
    df["_orden"] = pd.to_datetime(df["Fecha"], errors="coerce")
    df = df.sort_values(["_orden", "ID registro"], na_position="last", kind="stable")
    return df.drop(columns="_orden").reset_index(drop=True)


ESTACIONES_CLIMA = {
    # estación: (provincia, temp media anual °C, amplitud térmica estacional, lluvia anual mm, humedad base %)
    "Coroico": ("Nor Yungas", 19.6, 2.1, 1450, 82),
    "Coripata": ("Nor Yungas", 20.4, 2.0, 1320, 80),
    "Chulumani": ("Sud Yungas", 19.8, 2.1, 1380, 81),
    "Irupana": ("Sud Yungas", 19.0, 2.3, 1180, 78),
    "La Asunta": ("Sud Yungas", 22.8, 1.8, 1720, 84),
    "Inquisivi": ("Inquisivi", 16.4, 2.8, 920, 71),
}
PERFIL_TEMP = {1: 0.7, 2: 0.6, 3: 0.5, 4: 0.1, 5: -0.5, 6: -1.0, 7: -1.0,
               8: -0.6, 9: 0.0, 10: 0.6, 11: 0.9, 12: 0.8}
PARTE_LLUVIA = {1: 0.17, 2: 0.15, 3: 0.13, 4: 0.06, 5: 0.03, 6: 0.02, 7: 0.02,
                8: 0.03, 9: 0.05, 10: 0.07, 11: 0.10, 12: 0.17}


def generar_clima(rng: np.random.Generator) -> pd.DataFrame:
    """Genera una serie climática mensual simulada por estación de referencia."""
    meses = pd.date_range("2010-01-01", "2026-11-01", freq="MS")
    filas = []
    for estacion, (prov, t_media, amp, lluvia_anual, hum_base) in ESTACIONES_CLIMA.items():
        anomalia = 0.0
        for fecha in meses:
            m = fecha.month
            anomalia = 0.55 * anomalia + rng.normal(0, 0.45)
            calentamiento = 0.018 * (fecha.year - 2010)
            t_prom = t_media + amp * PERFIL_TEMP[m] + calentamiento + anomalia
            seco = 1.0 if m in (5, 6, 7, 8) else 0.0
            rango = 8.5 + 2.5 * seco + rng.normal(0, 0.6)
            t_min = t_prom - rango / 2 + rng.normal(0, 0.3)
            t_max = t_prom + rango / 2 + rng.normal(0, 0.3)
            lluvia = lluvia_anual * PARTE_LLUVIA[m] * rng.gamma(6.0, 1 / 6.0)
            humedad = hum_base + 55 * (PARTE_LLUVIA[m] - 1 / 12) + rng.normal(0, 2.0)
            filas.append({
                "Fecha": fecha.strftime("%Y-%m-%d"),
                "Estación meteorológica": estacion,
                "Provincia": prov,
                "Temperatura promedio (°C)": round(t_prom, 1),
                "Temperatura mínima (°C)": round(t_min, 1),
                "Temperatura máxima (°C)": round(t_max, 1),
                "Precipitación (mm)": round(max(lluvia, 0.0), 1),
                "Humedad relativa (%)": round(float(np.clip(humedad, 50, 98)), 1),
            })
    clima = pd.DataFrame(filas)
    # Faltantes intencionales (aprox. 1 % por variable)
    for col in ["Temperatura promedio (°C)", "Precipitación (mm)", "Humedad relativa (%)"]:
        sel = rng.choice(len(clima), size=int(len(clima) * 0.01), replace=False)
        clima.loc[sel, col] = np.nan
    clima["Tipo de registro"] = "Simulado"
    clima["Fuente"] = "Simulación académica (patrones climáticos de referencia de los Yungas)"
    return clima


def main() -> None:
    rng = np.random.default_rng(SEMILLA)
    coca = generar_coca(rng)
    coca.to_csv(DEMO_COCA_FILE, index=False, encoding="utf-8-sig")
    clima = generar_clima(rng)
    clima.to_csv(DEMO_CLIMA_FILE, index=False, encoding="utf-8-sig")
    precios = coca["Precio (Bs/lb)"]
    print(f"Coca: {len(coca):,} filas -> {DEMO_COCA_FILE.name}")
    print(f"  Precio Bs/lb: min {precios.min():.2f} | p1 {precios.quantile(.01):.2f} | "
          f"media {precios.mean():.2f} | p99 {precios.quantile(.99):.2f} | max {precios.max():.2f}")
    print(f"  Regionales distintas (texto crudo): {coca['Regional'].nunique()} | catálogo: {len(REGIONAL_NOMBRES)}")
    print(f"Clima: {len(clima):,} filas -> {DEMO_CLIMA_FILE.name}")


if __name__ == "__main__":
    main()
