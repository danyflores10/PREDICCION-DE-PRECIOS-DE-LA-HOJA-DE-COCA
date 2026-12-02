"""Análisis de la relación histórica entre variables climáticas y precios.

La relación se evalúa como HIPÓTESIS científica mediante correlaciones de
Pearson y Spearman. Para controlar el efecto de la estacionalidad común (ambas
series dependen del mes del año) también se calculan correlaciones entre
ANOMALÍAS (desviaciones respecto al promedio de cada mes). La correlación no
implica causalidad.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from services.etl import a_numerico, convertir_fechas, homologar_provincia, limpiar_texto
from services.stats_service import correlacion, fuerza_correlacion, texto_p
from services.temporal import datos_subanuales
from utils.config import ESTACION_POR_REGIONAL, PROVINCIA_POR_REGIONAL, PROVINCIAS
from utils.formatters import fmt_int, fmt_num, normalizar_texto

VARIABLES_CLIMA = {
    "temp_prom": "Temperatura promedio (°C)",
    "temp_min": "Temperatura mínima (°C)",
    "temp_max": "Temperatura máxima (°C)",
    "precipitacion": "Precipitación (mm)",
    "humedad": "Humedad relativa (%)",
}
NIVELES_UNION = {
    "regional": "Regional ↔ estación asignada (tabla de equivalencias)",
    "provincia": "Provincia (promedio de estaciones de la provincia)",
    "general": "General (promedio de todas las estaciones)",
}


class ErrorClima(Exception):
    """Error controlado del procesamiento climático."""


def preparar_clima(df_raw: pd.DataFrame, mapeo: dict[str, str | None]) -> tuple[pd.DataFrame, dict]:
    """Normaliza el dataset meteorológico y lo agrega a frecuencia mensual por estación.

    Temperaturas y humedad: promedio mensual. Precipitación: suma mensual (si los
    datos son diarios) o valor mensual (si ya son mensuales).
    """
    mapeo = {k: v for k, v in mapeo.items() if v and v in df_raw.columns}
    if "fecha" not in mapeo and "anio" not in mapeo:
        raise ErrorClima("El dataset climático necesita una columna de fecha o de año y mes.")
    variables = [v for v in VARIABLES_CLIMA if v in mapeo]
    if not variables:
        raise ErrorClima("No se asignó ninguna variable meteorológica.")
    fecha, granularidad, invalidas = convertir_fechas(
        df_raw[mapeo["fecha"]] if "fecha" in mapeo else None,
        df_raw[mapeo["anio"]] if "anio" in mapeo else None,
        df_raw[mapeo["mes"]] if "mes" in mapeo else None)
    datos = pd.DataFrame({"fecha": fecha})
    datos["estacion_met"] = (limpiar_texto(df_raw[mapeo["estacion_met"]]).fillna("Sin nombre")
                             if "estacion_met" in mapeo else "General")
    if "provincia" in mapeo:
        datos["provincia"] = homologar_provincia(df_raw[mapeo["provincia"]])
    for v in variables:
        datos[v] = a_numerico(df_raw[mapeo[v]])
    anuales = int(granularidad.eq("Anual").sum())
    datos = datos.loc[datos["fecha"].notna() & granularidad.ne("Anual")]
    if datos.empty:
        raise ErrorClima("No hay registros climáticos con fecha mensual o diaria válida.")
    datos["periodo"] = datos["fecha"].dt.to_period("M").dt.to_timestamp()
    por_mes = datos.groupby(["estacion_met", "periodo"]).size()
    es_diario = bool((por_mes > 1).mean() > 0.5)
    agregaciones = {v: ("sum" if v == "precipitacion" and es_diario else "mean") for v in variables}
    if "provincia" in datos:
        # Una provincia por estación (la más frecuente) para no duplicar periodos
        prov_estacion = datos.dropna(subset=["provincia"]).groupby("estacion_met")["provincia"].agg(
            lambda s: s.mode().iloc[0])
    else:
        prov_estacion = pd.Series(dtype=object)
    claves = ["estacion_met", "periodo"]
    mensual = datos.groupby(claves).agg(agregaciones)
    mensual["n_registros"] = datos.groupby(claves).size()
    mensual = mensual.reset_index()
    mensual["provincia"] = mensual["estacion_met"].map(prov_estacion)
    mensual["provincia"] = mensual["provincia"].fillna(mensual["estacion_met"].map(_provincia_de_estacion))
    mensual["anio"] = mensual["periodo"].dt.year
    mensual["mes"] = mensual["periodo"].dt.month
    reporte = {
        "registros_originales": int(len(df_raw)),
        "fechas_invalidas": int(invalidas),
        "registros_anuales_excluidos": anuales,
        "frecuencia_detectada": "Diaria" if es_diario else "Mensual",
        "estaciones": sorted(mensual["estacion_met"].dropna().unique().tolist()),
        "variables": variables,
        "periodo_inicio": mensual["periodo"].min(),
        "periodo_fin": mensual["periodo"].max(),
        "faltantes": {VARIABLES_CLIMA[v]: int(mensual[v].isna().sum()) for v in variables},
    }
    return mensual, reporte


def _provincia_de_estacion(nombre: str) -> str | None:
    """Deduce la provincia de una estación cuyo nombre coincide con una regional del catálogo."""
    norm = normalizar_texto(nombre)
    for regional, provincia in PROVINCIA_POR_REGIONAL.items():
        if normalizar_texto(regional) == norm:
            return provincia
    for provincia in PROVINCIAS:
        if normalizar_texto(provincia) in norm:
            return provincia
    return None


def tabla_equivalencias(clima_m: pd.DataFrame) -> pd.DataFrame:
    """Asigna a cada regional una estación del dataset climático (tabla de equivalencias)."""
    estaciones = {normalizar_texto(e): e for e in clima_m["estacion_met"].dropna().unique()}
    filas = []
    for regional, provincia in PROVINCIA_POR_REGIONAL.items():
        preferida = ESTACION_POR_REGIONAL.get(regional)
        asignada, criterio = None, "Sin estación compatible"
        for candidata, motivo in ((preferida, "Tabla de equivalencias"), (regional, "Mismo nombre")):
            if candidata and normalizar_texto(candidata) in estaciones:
                asignada, criterio = estaciones[normalizar_texto(candidata)], motivo
                break
        filas.append({"Regional": regional, "Provincia": provincia, "Estación asignada": asignada or "—",
                      "Criterio": criterio})
    return pd.DataFrame(filas)


def unir_precio_clima(df_precios: pd.DataFrame, clima_m: pd.DataFrame, nivel: str = "provincia") -> tuple[pd.DataFrame, dict]:
    """Une el precio medio mensual con el clima mensual según el nivel de ubicación elegido."""
    sub = datos_subanuales(df_precios).dropna(subset=["precio_bs_lb"])
    if sub.empty:
        raise ErrorClima("No hay registros de precios diarios o mensuales para unir con el clima.")
    variables = [v for v in VARIABLES_CLIMA if v in clima_m.columns]
    info: dict = {"nivel": nivel}
    if nivel == "regional":
        equiv = tabla_equivalencias(clima_m)
        mapa = {r["Regional"]: r["Estación asignada"] for _, r in equiv.iterrows() if r["Estación asignada"] != "—"}
        precios = (sub.assign(estacion_met=sub["regional"].map(mapa)).dropna(subset=["estacion_met"])
                   .groupby(["regional", "estacion_met", "periodo"])["precio_bs_lb"]
                   .agg(precio_medio="mean", n_precios="size").reset_index())
        unido = precios.merge(clima_m[["estacion_met", "periodo"] + variables], on=["estacion_met", "periodo"],
                              how="inner")
        grupo = "regional"
        info["equivalencias"] = equiv
    elif nivel == "provincia":
        clima_p = clima_m.dropna(subset=["provincia"]).groupby(["provincia", "periodo"])[variables].mean().reset_index()
        precios = (sub.dropna(subset=["provincia"]).groupby(["provincia", "periodo"])["precio_bs_lb"]
                   .agg(precio_medio="mean", n_precios="size").reset_index())
        unido = precios.merge(clima_p, on=["provincia", "periodo"], how="inner")
        grupo = "provincia"
    else:
        clima_g = clima_m.groupby("periodo")[variables].mean().reset_index()
        precios = sub.groupby("periodo")["precio_bs_lb"].agg(precio_medio="mean", n_precios="size").reset_index()
        unido = precios.merge(clima_g, on="periodo", how="inner")
        grupo = None
    unido["mes"] = unido["periodo"].dt.month
    unido["anio"] = unido["periodo"].dt.year
    info.update({"grupo": grupo, "filas": int(len(unido)), "meses": int(unido["periodo"].nunique()),
                 "variables": variables})
    if unido.empty:
        raise ErrorClima("No hay periodos y ubicaciones compatibles entre ambos datasets. Revise las fechas y "
                         "los nombres de las estaciones.")
    return unido, info


def anomalias(unido: pd.DataFrame, columnas: list[str], grupo: str | None) -> pd.DataFrame:
    """Elimina la tendencia (nivel de cada año) y la estacionalidad (promedio de cada mes).

    Calcula el residuo de un modelo de efectos fijos de año y mes (por grupo) mediante
    centrado alternado hasta la convergencia, que es exacto también con años incompletos
    (paneles no balanceados). Así, dos series que solo comparten tendencia o ciclo anual
    no aparecen correlacionadas.
    """
    base = [grupo] if grupo else []
    claves_anio = [unido[g] for g in base + ["anio"]]
    claves_mes = [unido[g] for g in base + ["mes"]]
    salida = unido.copy()
    for c in columnas:
        residuo = unido[c].astype(float)
        for _ in range(200):
            previo = residuo
            residuo = residuo - residuo.groupby(claves_anio).transform("mean")
            residuo = residuo - residuo.groupby(claves_mes).transform("mean")
            if np.nanmax(np.abs((residuo - previo).to_numpy())) < 1e-10:
                break
        salida[c] = residuo
    return salida


def tabla_correlaciones(unido: pd.DataFrame, variables: list[str], grupo: str | None = None,
                        usar_anomalias: bool = False) -> pd.DataFrame:
    """Correlaciones de Pearson y Spearman del precio medio con cada variable climática."""
    datos = anomalias(unido, ["precio_medio"] + variables, grupo) if usar_anomalias else unido
    filas = []
    for v in variables:
        pe = correlacion(datos[v], datos["precio_medio"], "pearson")
        sp = correlacion(datos[v], datos["precio_medio"], "spearman")
        filas.append({
            "Variable": VARIABLES_CLIMA[v], "variable": v, "n": pe["n"],
            "Pearson r": pe["r"], "p (Pearson)": pe["p"],
            "Spearman ρ": sp["r"], "p (Spearman)": sp["p"],
            "Magnitud": fuerza_correlacion(sp["r"]) if not np.isnan(sp["r"]) else "—",
            "Significativa (α = 0,05)": ("Sí" if sp["p"] < 0.05 else "No") if not np.isnan(sp["p"]) else "—",
        })
    return pd.DataFrame(filas)


def correlacion_rezagos(unido: pd.DataFrame, variable: str, grupo: str | None, max_rezago: int = 3,
                        metodo: str = "spearman") -> pd.DataFrame:
    """Correlación entre el precio del mes t y la variable climática de los meses t-k."""
    datos = unido.sort_values(([grupo] if grupo else []) + ["periodo"]).copy()
    filas = []
    for k in range(0, max_rezago + 1):
        if grupo:
            rezagada = datos.groupby(grupo)[variable].shift(k)
            consecutivo = datos.groupby(grupo)["periodo"].shift(k)
        else:
            rezagada = datos[variable].shift(k)
            consecutivo = datos["periodo"].shift(k)
        # Solo se aceptan rezagos de meses realmente consecutivos
        valido = (datos["periodo"] - pd.DateOffset(months=k)).eq(consecutivo)
        res = correlacion(rezagada[valido], datos.loc[valido, "precio_medio"], metodo)
        filas.append({"Rezago (meses)": k, "Coeficiente": res["r"], "p": res["p"], "n": res["n"]})
    return pd.DataFrame(filas)


def evaluar_hipotesis_frio(tabla_cruda: pd.DataFrame, tabla_anom: pd.DataFrame) -> dict:
    """Evalúa la hipótesis «las temperaturas bajas se asocian a precios más altos».

    Se apoya en el coeficiente de Spearman de la temperatura mínima (o promedio) con
    el precio, en datos originales y en anomalías sin estacionalidad.
    """
    var = "temp_min" if "temp_min" in tabla_cruda["variable"].tolist() else (
        "temp_prom" if "temp_prom" in tabla_cruda["variable"].tolist() else None)
    if var is None:
        return {"aplica": False, "texto": "El dataset climático no contiene temperatura mínima ni promedio."}
    cruda = tabla_cruda.set_index("variable").loc[var]
    anom = tabla_anom.set_index("variable").loc[var]
    etiqueta = VARIABLES_CLIMA[var].split(" (")[0].lower()

    def veredicto(r: float, p: float) -> str:
        if np.isnan(r):
            return "no evaluable"
        if p >= 0.05:
            return "sin evidencia de asociación (no significativa)"
        if abs(r) < 0.10:
            return ("asociación estadísticamente significativa pero de magnitud despreciable (|ρ| < 0,10): "
                    "sin relevancia práctica")
        if r < 0:
            return f"compatible con la hipótesis (asociación negativa {fuerza_correlacion(r)})"
        return f"contraria a la hipótesis (asociación positiva {fuerza_correlacion(r)})"

    texto = (
        f"**H₀:** no existe asociación monotónica entre la {etiqueta} y el precio. "
        f"**H₁:** temperaturas más bajas se asocian con precios más altos (ρ < 0).\n\n"
        f"- Datos originales: ρ = {fmt_num(cruda['Spearman ρ'], 3)}, {texto_p(cruda['p (Spearman)'])}, "
        f"n = {fmt_int(cruda['n'])} → {veredicto(cruda['Spearman ρ'], cruda['p (Spearman)'])}.\n"
        f"- Anomalías (sin tendencia ni estacionalidad): ρ = {fmt_num(anom['Spearman ρ'], 3)}, "
        f"{texto_p(anom['p (Spearman)'])} → {veredicto(anom['Spearman ρ'], anom['p (Spearman)'])}.\n\n"
        "Si la asociación desaparece al eliminar la tendencia y la estacionalidad, la relación observada "
        "probablemente se explica por el ciclo anual o la tendencia comunes (variables de confusión) y no por un "
        "efecto directo del clima sobre el precio."
    )
    return {"aplica": True, "texto": texto, "variable": var}


LIMITACIONES_CORRELACION = [
    "La correlación mide asociación lineal (Pearson) o monotónica (Spearman); no demuestra causalidad.",
    "Precio y clima comparten un ciclo estacional: sin controlar el mes del año pueden aparecer "
    "correlaciones espurias (variable de confusión).",
    "Otros factores no observados (oferta, transporte, bloqueos, demanda, políticas) pueden influir en el precio.",
    "La unión por periodo y ubicación supone que la estación asignada representa el clima de la regional.",
    "Las observaciones mensuales consecutivas están autocorrelacionadas: los valores p pueden ser optimistas.",
    "Varias regionales comparten una misma estación meteorológica: sus observaciones no son independientes "
    "(pseudorreplicación) y con muestras grandes efectos mínimos resultan «significativos».",
    "Si los datos climáticos no provienen de registros oficiales, los resultados reflejan los supuestos con que se construyeron.",
]
