"""Estadística descriptiva, distribución de frecuencias, correlación e interpretación.

Las interpretaciones se generan a partir de los valores calculados; no se
afirman relaciones causales ni se completan resultados ausentes.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
from scipy import stats

from utils.formatters import fmt_int, fmt_num

ETIQUETAS_VARIABLES = {
    "precio_bs_lb": "Precio (Bs/lb)",
    "cantidad_lb": "Cantidad (lb)",
    "monto_bs": "Monto (Bs)",
    "anio": "Año",
    "mes": "Mes",
}


def estadistica_descriptiva(serie: pd.Series) -> dict:
    """Calcula las medidas de tendencia central, dispersión, posición y forma."""
    x = pd.to_numeric(serie, errors="coerce").dropna().astype(float)
    n = len(x)
    if n == 0:
        return {"n": 0}
    modas = x.mode()
    frec_moda = int((x == modas.iloc[0]).sum()) if len(modas) else 0
    q1, q2, q3 = x.quantile([0.25, 0.5, 0.75])
    media = x.mean()
    desv = x.std(ddof=1) if n > 1 else 0.0
    return {
        "n": n,
        "media": media,
        "mediana": q2,
        "moda": modas.iloc[0] if len(modas) else np.nan,
        "frecuencia_moda": frec_moda,
        "n_modas": int(len(modas)),
        "varianza": x.var(ddof=1) if n > 1 else 0.0,
        "desviacion": desv,
        "cv": desv / media * 100 if media else np.nan,
        "error_estandar": desv / math.sqrt(n) if n > 1 else np.nan,
        "minimo": x.min(),
        "q1": q1,
        "q3": q3,
        "maximo": x.max(),
        "rango": x.max() - x.min(),
        "iqr": q3 - q1,
        "p5": x.quantile(0.05),
        "p10": x.quantile(0.10),
        "p90": x.quantile(0.90),
        "p95": x.quantile(0.95),
        "asimetria": float(stats.skew(x, bias=False)) if n > 2 else np.nan,
        "curtosis": float(stats.kurtosis(x, bias=False)) if n > 3 else np.nan,
    }


ETIQUETAS_MEDIDAS = [
    ("n", "Número de observaciones (n)", 0),
    ("media", "Media aritmética", 2),
    ("mediana", "Mediana", 2),
    ("moda", "Moda (valor más frecuente)", 2),
    ("frecuencia_moda", "Frecuencia de la moda", 0),
    ("varianza", "Varianza muestral", 2),
    ("desviacion", "Desviación estándar", 2),
    ("cv", "Coeficiente de variación (%)", 2),
    ("error_estandar", "Error estándar de la media", 3),
    ("minimo", "Mínimo", 2),
    ("p5", "Percentil 5", 2),
    ("p10", "Percentil 10", 2),
    ("q1", "Cuartil 1 (P25)", 2),
    ("mediana", "Cuartil 2 (P50)", 2),
    ("q3", "Cuartil 3 (P75)", 2),
    ("p90", "Percentil 90", 2),
    ("p95", "Percentil 95", 2),
    ("maximo", "Máximo", 2),
    ("rango", "Rango", 2),
    ("iqr", "Rango intercuartílico (IQR)", 2),
    ("asimetria", "Coeficiente de asimetría", 3),
    ("curtosis", "Curtosis (exceso)", 3),
]


def tabla_descriptiva(df: pd.DataFrame, columnas: list[str]) -> pd.DataFrame:
    """Tabla de estadística descriptiva (medidas en filas, variables en columnas)."""
    columnas = [c for c in columnas if c in df.columns and pd.to_numeric(df[c], errors="coerce").notna().any()]
    resultados = {ETIQUETAS_VARIABLES.get(c, c): estadistica_descriptiva(df[c]) for c in columnas}
    filas = []
    for clave, etiqueta, dec in ETIQUETAS_MEDIDAS:
        fila = {"Medida": etiqueta}
        for var, res in resultados.items():
            valor = res.get(clave, np.nan)
            fila[var] = fmt_int(valor) if dec == 0 else fmt_num(valor, dec)
        filas.append(fila)
    return pd.DataFrame(filas)


def percentiles(serie: pd.Series, lista: list[int] | None = None) -> pd.DataFrame:
    """Tabla de percentiles seleccionados."""
    lista = lista or [1, 5, 10, 25, 50, 75, 90, 95, 99]
    x = pd.to_numeric(serie, errors="coerce").dropna()
    if x.empty:
        return pd.DataFrame(columns=["Percentil", "Valor"])
    return pd.DataFrame({"Percentil": [f"P{p}" for p in lista],
                         "Valor": [x.quantile(p / 100) for p in lista]})


def numero_clases_sturges(n: int) -> int:
    """Número de clases según la regla de Sturges: k = 1 + 3,322·log10(n)."""
    return max(1, int(math.ceil(1 + 3.322 * math.log10(max(n, 1)))))


def tabla_frecuencias(serie: pd.Series, k: int | None = None) -> pd.DataFrame:
    """Distribución de frecuencias por intervalos (regla de Sturges por defecto)."""
    x = pd.to_numeric(serie, errors="coerce").dropna()
    if x.empty:
        return pd.DataFrame()
    k = k or numero_clases_sturges(len(x))
    minimo, maximo = float(x.min()), float(x.max())
    if minimo == maximo:
        bordes = np.array([minimo - 0.5, maximo + 0.5])
    else:
        bordes = np.linspace(minimo, maximo, k + 1)
    categorias = pd.cut(x, bins=bordes, include_lowest=True, right=True)
    fi = categorias.value_counts(sort=False)
    tabla = pd.DataFrame({
        "Intervalo": [f"[{fmt_num(iv.left, 2)} ; {fmt_num(iv.right, 2)}]" for iv in fi.index],
        "Marca de clase": [(iv.left + iv.right) / 2 for iv in fi.index],
        "fi": fi.to_numpy(),
    })
    tabla["hi (%)"] = tabla["fi"] / tabla["fi"].sum() * 100
    tabla["Fi"] = tabla["fi"].cumsum()
    tabla["Hi (%)"] = tabla["hi (%)"].cumsum()
    return tabla


def estadisticas_por_grupo(df: pd.DataFrame, grupo: str, valor: str = "precio_bs_lb") -> pd.DataFrame:
    """Estadísticos del valor agrupados por una variable categórica o temporal."""
    if grupo not in df.columns or df[grupo].isna().all():
        return pd.DataFrame()
    g = df.dropna(subset=[grupo, valor]).groupby(grupo, observed=True)[valor]
    tabla = pd.DataFrame({
        "registros": g.size(),
        "media": g.mean(),
        "mediana": g.median(),
        "desviacion": g.std(),
        "minimo": g.min(),
        "q1": g.quantile(0.25),
        "q3": g.quantile(0.75),
        "maximo": g.max(),
    })
    tabla["cv"] = tabla["desviacion"] / tabla["media"] * 100
    return tabla.reset_index()


def prueba_normalidad(serie: pd.Series) -> dict:
    """Prueba de normalidad D'Agostino-Pearson (n ≥ 20) con nota sobre muestras grandes."""
    x = pd.to_numeric(serie, errors="coerce").dropna()
    if len(x) < 20:
        return {"aplica": False, "mensaje": "Se requieren al menos 20 observaciones para la prueba de normalidad."}
    estadistico, p = stats.normaltest(x)
    normal = p >= 0.05
    nota = ""
    if len(x) > 5000:
        nota = (" Con muestras grandes la prueba detecta desviaciones muy pequeñas; "
                "conviene complementarla con el histograma y el diagrama de caja.")
    mensaje = (f"Prueba D'Agostino-Pearson: K² = {fmt_num(estadistico, 2)}, {texto_p(p)}. "
               + ("No se rechaza la normalidad al 5 %." if normal else "Se rechaza la normalidad al 5 %.") + nota)
    return {"aplica": True, "estadistico": float(estadistico), "p": float(p), "normal": bool(normal), "mensaje": mensaje}


def fmt_p(p: float) -> str:
    """Formatea un valor p."""
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "—"
    return "< 0,001" if p < 0.001 else fmt_num(p, 3)


def texto_p(p: float) -> str:
    """Expresión del valor p para textos: «p < 0,001» o «p = 0,123»."""
    if p is None or (isinstance(p, float) and np.isnan(p)):
        return "p no disponible"
    return "p < 0,001" if p < 0.001 else f"p = {fmt_num(p, 3)}"


def fuerza_correlacion(r: float) -> str:
    """Clasifica la magnitud de un coeficiente de correlación."""
    a = abs(r)
    if a < 0.10:
        return "despreciable"
    if a < 0.30:
        return "débil"
    if a < 0.50:
        return "moderada"
    if a < 0.70:
        return "fuerte"
    return "muy fuerte"


def correlacion(x: pd.Series, y: pd.Series, metodo: str = "pearson") -> dict:
    """Coeficiente de correlación con valor p y tamaño de muestra."""
    datos = pd.concat([pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")], axis=1).dropna()
    n = len(datos)
    if n < 3 or datos.iloc[:, 0].nunique() < 2 or datos.iloc[:, 1].nunique() < 2:
        return {"r": np.nan, "p": np.nan, "n": n}
    if metodo == "spearman":
        r, p = stats.spearmanr(datos.iloc[:, 0], datos.iloc[:, 1])
    else:
        r, p = stats.pearsonr(datos.iloc[:, 0], datos.iloc[:, 1])
    return {"r": float(r), "p": float(p), "n": n}


def matriz_correlacion(df: pd.DataFrame, columnas: list[str], metodo: str = "pearson") -> pd.DataFrame:
    """Matriz de correlación (Pearson o Spearman) entre columnas numéricas."""
    columnas = [c for c in columnas if c in df.columns]
    datos = df[columnas].apply(pd.to_numeric, errors="coerce")
    datos = datos.loc[:, datos.nunique() > 1]
    if datos.shape[1] < 2:
        return pd.DataFrame()
    return datos.corr(method=metodo)


def interpretar_correlacion(r: float, p: float, n: int, var_x: str, var_y: str, metodo: str = "Pearson") -> str:
    """Interpretación textual prudente de un coeficiente de correlación."""
    if r is None or np.isnan(r):
        return f"No hay datos suficientes para calcular la correlación entre {var_x} y {var_y}."
    sentido = "positiva" if r > 0 else "negativa"
    signif = "estadísticamente significativa (p < 0,05)" if p < 0.05 else "no significativa (p ≥ 0,05)"
    return (f"Correlación de {metodo} {sentido} {fuerza_correlacion(r)} (r = {fmt_num(r, 3)}, {texto_p(p)}, "
            f"n = {fmt_int(n)}), {signif}. La correlación describe asociación, no causalidad.")


def interpretar_distribucion(desc: dict, variable: str = "del precio", unidad: str = "Bs/lb") -> str:
    """Interpretación estadística de la forma y dispersión de una distribución."""
    if not desc or desc.get("n", 0) == 0:
        return "No hay datos suficientes para describir la distribución."
    g1 = desc.get("asimetria", np.nan)
    g2 = desc.get("curtosis", np.nan)
    cv = desc.get("cv", np.nan)
    if np.isnan(g1):
        forma = "no puede evaluarse por el tamaño de la muestra"
    elif abs(g1) < 0.5:
        forma = f"aproximadamente simétrica (asimetría = {fmt_num(g1, 2)})"
    elif g1 > 0:
        forma = f"con asimetría positiva (g₁ = {fmt_num(g1, 2)}): predominan valores bajos con una cola hacia precios altos"
    else:
        forma = f"con asimetría negativa (g₁ = {fmt_num(g1, 2)}): la cola se extiende hacia valores bajos"
    if np.isnan(g2):
        apunt = ""
    elif g2 > 0.5:
        apunt = f" La curtosis positiva ({fmt_num(g2, 2)}) indica colas más pesadas que la normal."
    elif g2 < -0.5:
        apunt = f" La curtosis negativa ({fmt_num(g2, 2)}) indica una distribución más aplanada que la normal."
    else:
        apunt = f" La curtosis ({fmt_num(g2, 2)}) es cercana a la de una distribución normal."
    disp = ("baja" if cv < 15 else "moderada" if cv < 30 else "alta") if not np.isnan(cv) else "indeterminada"
    return (f"La distribución {variable} es {forma}. La media ({fmt_num(desc['media'], 2)} {unidad}) "
            f"{'supera' if desc['media'] > desc['mediana'] else 'es inferior o igual'} a la mediana "
            f"({fmt_num(desc['mediana'], 2)} {unidad}).{apunt} La dispersión relativa es {disp} "
            f"(CV = {fmt_num(cv, 1)} %), y el 50 % central de los datos se ubica entre "
            f"{fmt_num(desc['q1'], 2)} y {fmt_num(desc['q3'], 2)} {unidad}.")


def interpretar_grupos(tabla: pd.DataFrame, grupo: str, unidad: str = "Bs/lb") -> str:
    """Compara la media entre grupos e indica el mayor y el menor."""
    if tabla.empty or len(tabla) < 2:
        return "Se requieren al menos dos grupos con datos para comparar."
    mayor = tabla.loc[tabla["media"].idxmax()]
    menor = tabla.loc[tabla["media"].idxmin()]
    brecha = (mayor["media"] / menor["media"] - 1) * 100 if menor["media"] else np.nan
    return (f"El mayor precio medio corresponde a {mayor[grupo]} ({fmt_num(mayor['media'], 2)} {unidad}) y el menor a "
            f"{menor[grupo]} ({fmt_num(menor['media'], 2)} {unidad}); la brecha relativa es de {fmt_num(brecha, 1)} %. "
            "Las diferencias descriptivas deben contrastarse con una prueba estadística antes de generalizarlas.")


def prueba_kruskal(df: pd.DataFrame, grupo: str, valor: str = "precio_bs_lb") -> dict:
    """Prueba de Kruskal-Wallis para comparar distribuciones entre grupos (no paramétrica)."""
    muestras = [g[valor].dropna().to_numpy() for _, g in df.groupby(grupo, observed=True) if g[valor].notna().sum() >= 5]
    if len(muestras) < 2:
        return {"aplica": False, "mensaje": "Se requieren al menos dos grupos con 5 o más observaciones."}
    h, p = stats.kruskal(*muestras)
    texto = (f"Kruskal-Wallis: H = {fmt_num(h, 2)}, {texto_p(p)}. "
             + ("Existen diferencias significativas entre al menos dos grupos (α = 0,05)." if p < 0.05
                else "No se detectan diferencias significativas entre grupos (α = 0,05)."))
    return {"aplica": True, "h": float(h), "p": float(p), "mensaje": texto}


def regresion_simple(x: pd.Series, y: pd.Series) -> dict:
    """Ajuste lineal por mínimos cuadrados para la línea de tendencia de un diagrama de dispersión."""
    datos = pd.concat([pd.to_numeric(x, errors="coerce"), pd.to_numeric(y, errors="coerce")], axis=1).dropna()
    if len(datos) < 3 or datos.iloc[:, 0].nunique() < 2:
        return {}
    res = stats.linregress(datos.iloc[:, 0], datos.iloc[:, 1])
    return {"pendiente": res.slope, "intercepto": res.intercept, "r2": res.rvalue ** 2, "p": res.pvalue,
            "n": len(datos)}
