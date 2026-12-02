"""Análisis temporal y estacional de los precios.

Regla metodológica: los registros anuales NO se mezclan con los diarios o
mensuales. Las series mensuales usan solo registros con granularidad diaria o
mensual; los registros anuales se reportan por separado.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from statsmodels.tsa.seasonal import STL, seasonal_decompose

from utils.config import ESTACIONES, MESES, MESES_CORTOS
from utils.formatters import fmt_num, fmt_periodo

MIN_MESES_DESCOMPOSICION = 24


def datos_subanuales(df: pd.DataFrame) -> pd.DataFrame:
    """Registros con frecuencia diaria o mensual (aptos para análisis mensual)."""
    return df.loc[df["granularidad"].isin(["Diaria", "Mensual"]) & df["periodo"].notna()]


def datos_anuales(df: pd.DataFrame) -> pd.DataFrame:
    """Registros originalmente anuales (solo se analizan a escala anual)."""
    return df.loc[df["granularidad"].eq("Anual")]


def resumen_granularidad(df: pd.DataFrame) -> dict:
    """Conteo de registros por granularidad y advertencia si hay frecuencias mezcladas."""
    conteo = df["granularidad"].value_counts().to_dict()
    mezcla = sum(1 for k in ("Diaria", "Mensual", "Anual") if conteo.get(k, 0) > 0) > 1
    mensaje = ""
    if conteo.get("Anual", 0) and (conteo.get("Diaria", 0) or conteo.get("Mensual", 0)):
        mensaje = ("El dataset contiene registros anuales y registros diarios/mensuales. Para no mezclarlos, "
                   "las series mensuales usan solo los registros diarios/mensuales y los anuales se muestran aparte.")
    return {"conteo": conteo, "mezcla": mezcla, "mensaje": mensaje}


def serie_mensual(df: pd.DataFrame, valor: str = "precio_bs_lb", agg: str = "mean") -> pd.DataFrame:
    """Serie mensual agregada con todos los meses del rango (los meses sin datos quedan vacíos)."""
    sub = datos_subanuales(df).dropna(subset=[valor])
    if sub.empty:
        return pd.DataFrame(columns=["periodo", "valor", "n_obs"])
    g = sub.groupby("periodo")[valor]
    agregada = pd.DataFrame({"valor": g.agg(agg), "n_obs": g.size()})
    rango = pd.date_range(agregada.index.min(), agregada.index.max(), freq="MS")
    agregada = agregada.reindex(rango)
    agregada["n_obs"] = agregada["n_obs"].fillna(0).astype(int)
    agregada.index.name = "periodo"
    return agregada.reset_index()


def serie_anual(df: pd.DataFrame, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Estadísticos anuales a partir de registros diarios/mensuales, con meses cubiertos por año."""
    sub = datos_subanuales(df).dropna(subset=[valor, "anio"])
    if sub.empty:
        return pd.DataFrame()
    g = sub.groupby("anio")
    tabla = pd.DataFrame({
        "registros": g.size(),
        "meses_con_datos": g["mes"].nunique(),
        "media": g[valor].mean(),
        "mediana": g[valor].median(),
        "desviacion": g[valor].std(),
        "minimo": g[valor].min(),
        "maximo": g[valor].max(),
    }).reset_index()
    tabla["anio"] = tabla["anio"].astype(int)
    tabla["var_pct"] = tabla["media"].pct_change() * 100
    tabla["completo"] = tabla["meses_con_datos"].eq(12)
    return tabla


def serie_anual_registros_anuales(df: pd.DataFrame, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Serie construida solo con registros originalmente anuales."""
    sub = datos_anuales(df).dropna(subset=[valor, "anio"])
    if sub.empty:
        return pd.DataFrame()
    g = sub.groupby("anio")[valor]
    tabla = pd.DataFrame({"registros": g.size(), "media": g.mean(), "minimo": g.min(), "maximo": g.max()}).reset_index()
    tabla["anio"] = tabla["anio"].astype(int)
    return tabla


def conteo_por_mes(df: pd.DataFrame, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Distribución de observaciones y precio medio por mes calendario."""
    sub = datos_subanuales(df).dropna(subset=["mes"])
    base = pd.DataFrame({"mes": range(1, 13), "mes_nombre": MESES, "mes_corto": MESES_CORTOS})
    if sub.empty:
        return base.assign(registros=0, media=np.nan, mediana=np.nan)
    g = sub.groupby("mes")
    tabla = pd.DataFrame({"registros": g.size(), "media": g[valor].mean(), "mediana": g[valor].median()})
    tabla.index = tabla.index.astype(int)
    salida = base.merge(tabla, left_on="mes", right_index=True, how="left")
    salida["registros"] = salida["registros"].fillna(0).astype(int)
    return salida


def comparacion_estaciones(df: pd.DataFrame, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Estadísticos por estación del año (hemisferio sur)."""
    sub = datos_subanuales(df).dropna(subset=["estacion", valor])
    if sub.empty:
        return pd.DataFrame()
    g = sub.groupby("estacion")[valor]
    tabla = pd.DataFrame({"registros": g.size(), "media": g.mean(), "mediana": g.median(),
                          "desviacion": g.std(), "minimo": g.min(), "maximo": g.max()})
    tabla = tabla.reindex([e for e in ESTACIONES if e in tabla.index]).reset_index()
    return tabla


def estaciones_por_anio(df: pd.DataFrame, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Precio medio por año y estación (formato largo)."""
    sub = datos_subanuales(df).dropna(subset=["estacion", valor, "anio"])
    if sub.empty:
        return pd.DataFrame()
    tabla = sub.groupby(["anio", "estacion"])[valor].mean().reset_index()
    tabla["anio"] = tabla["anio"].astype(int)
    return tabla


def pivot_anio_mes(df: pd.DataFrame, valor: str = "precio_bs_lb", agg: str = "mean") -> pd.DataFrame:
    """Tabla año × mes del precio (celdas vacías donde no hay observaciones)."""
    sub = datos_subanuales(df).dropna(subset=[valor, "anio", "mes"])
    if sub.empty:
        return pd.DataFrame()
    tabla = sub.pivot_table(index="anio", columns="mes", values=valor, aggfunc=agg)
    tabla = tabla.reindex(columns=range(1, 13))
    tabla.index = tabla.index.astype(int)
    return tabla


def variaciones(serie: pd.DataFrame) -> pd.DataFrame:
    """Agrega variación mensual (%) e interanual (%) a una serie mensual completa."""
    s = serie.copy()
    s["var_mensual_pct"] = s["valor"].pct_change(fill_method=None) * 100
    s["var_interanual_pct"] = s["valor"].pct_change(periods=12, fill_method=None) * 100
    return s


def medias_moviles(serie: pd.DataFrame, ventanas: tuple[int, ...] = (3, 6, 12)) -> pd.DataFrame:
    """Medias móviles descriptivas (ventanas completas, sin rellenar meses faltantes)."""
    s = serie.copy()
    for v in ventanas:
        s[f"mm_{v}"] = s["valor"].rolling(window=v, min_periods=v).mean()
    return s


def tramos_continuos(serie: pd.DataFrame) -> list[tuple[int, int]]:
    """Índices (inicio, fin) de los tramos de meses consecutivos con datos."""
    tiene = serie["valor"].notna().to_numpy()
    tramos, inicio = [], None
    for i, t in enumerate(tiene):
        if t and inicio is None:
            inicio = i
        elif not t and inicio is not None:
            tramos.append((inicio, i - 1))
            inicio = None
    if inicio is not None:
        tramos.append((inicio, len(tiene) - 1))
    return tramos


def evaluar_suficiencia(serie: pd.DataFrame) -> dict:
    """Evalúa si la serie mensual permite una descomposición estacional confiable."""
    if serie.empty:
        return {"n_meses": 0, "con_datos": 0, "huecos": 0, "tramo_max": 0, "suficiente": False,
                "mensaje": "No hay registros diarios o mensuales para construir la serie mensual."}
    n = len(serie)
    con_datos = int(serie["valor"].notna().sum())
    tramos = tramos_continuos(serie)
    tramo_max = max((f - i + 1 for i, f in tramos), default=0)
    huecos = n - con_datos
    suficiente = con_datos >= MIN_MESES_DESCOMPOSICION
    if not suficiente:
        mensaje = (f"La serie tiene {con_datos} meses con datos. La descomposición estacional requiere al menos "
                   f"{MIN_MESES_DESCOMPOSICION} meses (dos ciclos anuales completos).")
    elif huecos:
        mensaje = (f"La serie tiene {huecos} meses sin observaciones. El tramo continuo más largo es de "
                   f"{tramo_max} meses.")
    else:
        mensaje = f"La serie mensual es continua ({n} meses), apta para descomposición estacional."
    return {"n_meses": n, "con_datos": con_datos, "huecos": huecos, "tramo_max": tramo_max,
            "suficiente": suficiente, "mensaje": mensaje}


def descomponer(serie: pd.DataFrame, modelo: str = "aditivo", metodo: str = "stl",
                interpolar: bool = False) -> dict:
    """Descompone la serie mensual en tendencia, estacionalidad y residuo.

    Si hay meses faltantes y ``interpolar`` es False, se usa el tramo continuo más
    largo (si tiene al menos 24 meses). Si ``interpolar`` es True, los huecos se
    rellenan por interpolación lineal SOLO para este cálculo y se informa cuántos.
    """
    evaluacion = evaluar_suficiencia(serie)
    if not evaluacion["suficiente"]:
        return {"ok": False, "mensaje": evaluacion["mensaje"]}
    s = serie.set_index("periodo")["valor"].astype(float)
    interpolados = 0
    nota = ""
    if s.isna().any():
        if interpolar:
            interpolados = int(s.isna().sum())
            s = s.interpolate(method="linear", limit_area="inside").dropna()
            nota = f"Se interpolaron {interpolados} meses faltantes únicamente para la descomposición."
        else:
            tramos = tramos_continuos(serie)
            i, f = max(tramos, key=lambda t: t[1] - t[0])
            if f - i + 1 < MIN_MESES_DESCOMPOSICION:
                return {"ok": False, "mensaje": (
                    f"El tramo continuo más largo tiene {f - i + 1} meses; se requieren "
                    f"{MIN_MESES_DESCOMPOSICION}. Active la interpolación documentada o cargue más datos.")}
            s = s.iloc[i:f + 1]
            nota = (f"Se utilizó el tramo continuo más largo: {fmt_periodo(s.index[0])} – "
                    f"{fmt_periodo(s.index[-1])} ({len(s)} meses).")
    s = s.asfreq("MS")
    multiplicativo = modelo == "multiplicativo" and (s > 0).all()
    if metodo == "stl":
        if multiplicativo:
            res = STL(np.log(s), period=12, robust=True).fit()
            tendencia, estacional, residuo = np.exp(res.trend), np.exp(res.seasonal), np.exp(res.resid)
        else:
            res = STL(s, period=12, robust=True).fit()
            tendencia, estacional, residuo = res.trend, res.seasonal, res.resid
    else:
        res = seasonal_decompose(s, model="multiplicative" if multiplicativo else "additive", period=12,
                                 extrapolate_trend="freq")
        tendencia, estacional, residuo = res.trend, res.seasonal, res.resid
    componentes = pd.DataFrame({"periodo": s.index, "observado": s.to_numpy(), "tendencia": tendencia.to_numpy(),
                                "estacional": estacional.to_numpy(), "residuo": residuo.to_numpy()})
    # Fuerza de tendencia y estacionalidad (Hyndman & Athanasopoulos)
    if multiplicativo:
        t_, e_, r_ = np.log(tendencia), np.log(estacional), np.log(residuo)
    else:
        t_, e_, r_ = tendencia, estacional, residuo
    var_r = np.nanvar(r_)
    fuerza_t = max(0.0, 1 - var_r / np.nanvar(t_ + r_)) if np.nanvar(t_ + r_) > 0 else np.nan
    fuerza_e = max(0.0, 1 - var_r / np.nanvar(e_ + r_)) if np.nanvar(e_ + r_) > 0 else np.nan
    indices = (componentes.assign(mes=componentes["periodo"].dt.month)
               .groupby("mes")["estacional"].mean().reindex(range(1, 13)))
    tabla_indices = pd.DataFrame({"mes": range(1, 13), "mes_nombre": MESES, "mes_corto": MESES_CORTOS,
                                  "indice": indices.to_numpy()})
    if multiplicativo:
        tabla_indices["indice_pct"] = (tabla_indices["indice"] - 1) * 100
    return {"ok": True, "componentes": componentes, "indices": tabla_indices, "multiplicativo": multiplicativo,
            "fuerza_tendencia": fuerza_t, "fuerza_estacional": fuerza_e, "interpolados": interpolados,
            "nota": nota, "metodo": "STL robusto" if metodo == "stl" else "Clásica (medias móviles)",
            "mensaje": evaluacion["mensaje"]}


def interpretar_tendencia(anual: pd.DataFrame, unidad: str = "Bs/lb") -> str:
    """Interpretación de la evolución anual (crecimiento medio y años extremos)."""
    if anual.empty or len(anual) < 2:
        return "Se requieren al menos dos años con datos para describir la tendencia."
    completos = anual[anual["completo"]] if "completo" in anual and anual["completo"].sum() >= 2 else anual
    ini, fin = completos.iloc[0], completos.iloc[-1]
    anios = fin["anio"] - ini["anio"]
    tcac = ((fin["media"] / ini["media"]) ** (1 / anios) - 1) * 100 if anios > 0 and ini["media"] > 0 else np.nan
    mayor = anual.loc[anual["media"].idxmax()]
    menor = anual.loc[anual["media"].idxmin()]
    incompletos = anual.loc[~anual["completo"], "anio"].tolist() if "completo" in anual else []
    texto = (f"Entre {int(ini['anio'])} y {int(fin['anio'])} el precio medio pasó de {fmt_num(ini['media'], 2)} a "
             f"{fmt_num(fin['media'], 2)} {unidad}, una tasa de crecimiento anual compuesta de {fmt_num(tcac, 2)} %. "
             f"El promedio anual más alto se registró en {int(mayor['anio'])} ({fmt_num(mayor['media'], 2)} {unidad}) "
             f"y el más bajo en {int(menor['anio'])} ({fmt_num(menor['media'], 2)} {unidad}).")
    if incompletos:
        texto += (" Años con menos de 12 meses observados: " + ", ".join(str(int(a)) for a in incompletos)
                  + "; su promedio no es estrictamente comparable con años completos.")
    return texto


def interpretar_estacionalidad(indices: pd.DataFrame, multiplicativo: bool, unidad: str = "Bs/lb") -> str:
    """Describe los meses con mayor y menor componente estacional."""
    if indices is None or indices.empty or indices["indice"].isna().all():
        return "No fue posible estimar índices estacionales."
    alto = indices.loc[indices["indice"].idxmax()]
    bajo = indices.loc[indices["indice"].idxmin()]
    if multiplicativo:
        return (f"El componente estacional es más alto en {alto['mes_nombre']} "
                f"({fmt_num(alto['indice_pct'], 1)} % sobre la tendencia) y más bajo en {bajo['mes_nombre']} "
                f"({fmt_num(bajo['indice_pct'], 1)} %). Se trata de un patrón descriptivo promedio, no de una regla fija.")
    return (f"El componente estacional es más alto en {alto['mes_nombre']} (+{fmt_num(alto['indice'], 2)} {unidad} "
            f"respecto a la tendencia) y más bajo en {bajo['mes_nombre']} ({fmt_num(bajo['indice'], 2)} {unidad}). "
            "Se trata de un patrón descriptivo promedio, no de una regla fija.")
