"""Laboratorio de Machine Learning: regresión supervisada sobre series mensuales.

Buenas prácticas aplicadas:

* División cronológica: el conjunto de prueba siempre es posterior al de entrenamiento.
* Validación cruzada temporal de ventana expansiva sobre periodos completos.
* Prevención de fuga de datos: las variables explicativas usan solo información
  de meses anteriores (rezagos y medias móviles desplazadas); el preprocesamiento
  (imputación, escalado, codificación) se ajusta dentro de un ``Pipeline`` solo
  con los datos de entrenamiento de cada partición.
* Selección del mejor modelo con la validación cruzada del entrenamiento (no con
  el conjunto de prueba, que se reserva para la evaluación final).
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, RegressorMixin, clone
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LinearRegression, Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import TimeSeriesSplit
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from utils.config import MODELS_DIR, SEMILLA
from utils.formatters import fmt_num

MODELOS: dict[str, str] = {
    "ultimo_valor": "Referencia: último valor observado",
    "lineal": "Regresión lineal",
    "ridge": "Ridge Regression",
    "random_forest": "Random Forest Regressor",
    "gradient_boosting": "Gradient Boosting Regressor",
}
OBJETIVOS = {
    "diferencia": "Variación respecto al mes anterior (recomendado para series con tendencia)",
    "nivel": "Nivel del precio",
}
REZAGOS = (1, 2, 3, 12)
COLUMNAS_NUMERICAS = ["lag_1", "lag_2", "lag_3", "lag_12", "media_movil_3", "desv_movil_3",
                      "vol_lag_1", "mes_sin", "mes_cos", "t"]
DESCRIPCION_VARIABLES = {
    "lag_1": "Precio medio del mes anterior (t−1)",
    "lag_2": "Precio medio de hace 2 meses (t−2)",
    "lag_3": "Precio medio de hace 3 meses (t−3)",
    "lag_12": "Precio medio del mismo mes del año anterior (t−12)",
    "media_movil_3": "Media de los 3 meses anteriores (t−1 a t−3)",
    "desv_movil_3": "Desviación estándar de los 3 meses anteriores",
    "vol_lag_1": "Volumen comercializado del mes anterior (lb)",
    "mes_sin": "Componente seno del mes (estacionalidad cíclica)",
    "mes_cos": "Componente coseno del mes (estacionalidad cíclica)",
    "t": "Índice temporal (meses desde el inicio)",
    "grupo": "Grupo (regional) codificado one-hot",
}
ETIQUETAS_CORTAS = {
    "lag_1": "Precio t−1", "lag_2": "Precio t−2", "lag_3": "Precio t−3", "lag_12": "Precio t−12",
    "media_movil_3": "Media de 3 meses previos", "desv_movil_3": "Desv. de 3 meses previos",
    "vol_lag_1": "Volumen t−1", "mes_sin": "Mes (seno)", "mes_cos": "Mes (coseno)", "t": "Tendencia (índice temporal)",
}


def etiqueta_variable(nombre: str) -> str:
    """Nombre legible de una variable explicativa (incluye las columnas one-hot de grupo)."""
    if nombre.startswith("grupo_"):
        return f"Regional: {nombre[len('grupo_'):]}"
    return ETIQUETAS_CORTAS.get(nombre, nombre)


PARAMETROS_DEFECTO = {
    "ridge_alpha": 1.0,
    "rf_n_estimators": 300,
    "rf_max_depth": 8,
    "rf_min_samples_leaf": 3,
    "gb_n_estimators": 300,
    "gb_learning_rate": 0.05,
    "gb_max_depth": 3,
}
MEDIDAS_PREVENCION_FUGA = [
    "Las variables explicativas usan solo meses anteriores al mes que se estima (rezagos t−1, t−2, t−3, t−12).",
    "Las medias móviles se calculan sobre valores desplazados (no incluyen el mes objetivo).",
    "El volumen se incorpora con un mes de rezago, porque el volumen del mes objetivo no se conoce de antemano.",
    "La división entrenamiento/prueba es cronológica por periodos completos: no hay meses compartidos.",
    "La validación cruzada usa ventanas expansivas: cada pliegue valida en meses posteriores a su entrenamiento.",
    "La imputación, el escalado y la codificación se ajustan dentro del Pipeline solo con datos de entrenamiento.",
    "El mejor modelo se elige con la validación cruzada; el conjunto de prueba se usa una sola vez al final.",
]


class ReferenciaRegressor(BaseEstimator, RegressorMixin):
    """Modelo de referencia ingenuo: repite un valor pasado (por defecto, el último observado)."""

    def __init__(self, columna: str = "lag_1", modo: str = "nivel"):
        self.columna = columna
        self.modo = modo

    def fit(self, X, y=None):  # noqa: N803 - convención de scikit-learn
        self.ajustado_ = True
        return self

    def predict(self, X):  # noqa: N803
        valores = np.asarray(X[self.columna], dtype=float)
        if self.modo == "diferencia":
            return valores - np.asarray(X["lag_1"], dtype=float)
        return valores


# ---------------------------------------------------------------------------
# Preparación de datos
# ---------------------------------------------------------------------------
def preparar_panel(df: pd.DataFrame, col_fecha: str, col_valor: str, col_grupo: str | None = None,
                   col_cantidad: str | None = None) -> pd.DataFrame:
    """Agrega los registros a precio medio mensual por grupo, con todos los meses del rango."""
    datos = df[[c for c in [col_fecha, col_valor, col_grupo, col_cantidad] if c]].copy()
    datos[col_fecha] = pd.to_datetime(datos[col_fecha], errors="coerce")
    datos = datos.dropna(subset=[col_fecha, col_valor])
    if datos.empty:
        return pd.DataFrame(columns=["periodo", "grupo", "y", "volumen", "n_obs"])
    datos["periodo"] = datos[col_fecha].dt.to_period("M").dt.to_timestamp()
    datos["grupo"] = datos[col_grupo].astype(str) if col_grupo else "Serie general"
    agg = {"y": (col_valor, "mean"), "n_obs": (col_valor, "size")}
    if col_cantidad:
        agg["volumen"] = (col_cantidad, "sum")
    panel = datos.groupby(["grupo", "periodo"]).agg(**agg).reset_index()
    if "volumen" not in panel:
        panel["volumen"] = np.nan
    rango = pd.date_range(panel["periodo"].min(), panel["periodo"].max(), freq="MS")
    completo = pd.MultiIndex.from_product([sorted(panel["grupo"].unique()), rango], names=["grupo", "periodo"])
    panel = panel.set_index(["grupo", "periodo"]).reindex(completo).reset_index()
    panel["n_obs"] = panel["n_obs"].fillna(0).astype(int)
    return panel


def construir_caracteristicas(panel: pd.DataFrame) -> pd.DataFrame:
    """Crea variables explicativas sin fuga de datos (solo información de meses anteriores)."""
    p = panel.sort_values(["grupo", "periodo"]).copy()
    g = p.groupby("grupo", sort=False)
    for k in REZAGOS:
        p[f"lag_{k}"] = g["y"].shift(k)
    desplazada = g["y"].shift(1)
    p["media_movil_3"] = desplazada.groupby(p["grupo"]).transform(lambda s: s.rolling(3, min_periods=3).mean())
    p["desv_movil_3"] = desplazada.groupby(p["grupo"]).transform(lambda s: s.rolling(3, min_periods=3).std())
    p["vol_lag_1"] = g["volumen"].shift(1)
    mes = p["periodo"].dt.month
    p["mes_sin"] = np.sin(2 * np.pi * mes / 12)
    p["mes_cos"] = np.cos(2 * np.pi * mes / 12)
    inicio = p["periodo"].min()
    p["t"] = (p["periodo"].dt.year - inicio.year) * 12 + (p["periodo"].dt.month - inicio.month)
    requeridas = ["y"] + [f"lag_{k}" for k in REZAGOS] + ["media_movil_3"]
    return p.dropna(subset=requeridas).reset_index(drop=True)


def columnas_modelo(feat: pd.DataFrame, incluir_volumen: bool = True) -> tuple[list[str], list[str]]:
    """Columnas numéricas y categóricas disponibles para el modelo."""
    numericas = [c for c in COLUMNAS_NUMERICAS if c in feat.columns and feat[c].notna().any()]
    if not incluir_volumen and "vol_lag_1" in numericas:
        numericas.remove("vol_lag_1")
    categoricas = ["grupo"] if feat["grupo"].nunique() > 1 else []
    return numericas, categoricas


def crear_pipeline(nombre: str, numericas: list[str], categoricas: list[str], params: dict | None = None,
                   objetivo: str = "diferencia") -> Pipeline:
    """Construye el Pipeline de preprocesamiento + estimador para un modelo."""
    p = {**PARAMETROS_DEFECTO, **(params or {})}
    if nombre == "ultimo_valor":
        return Pipeline([("modelo", ReferenciaRegressor("lag_1", objetivo))])
    if nombre == "estacional_ingenuo":
        return Pipeline([("modelo", ReferenciaRegressor("lag_12", objetivo))])
    transformadores = [("num", Pipeline([("imputar", SimpleImputer(strategy="median")),
                                         ("escalar", StandardScaler())]), numericas)]
    if categoricas:
        transformadores.append(("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), categoricas))
    pre = ColumnTransformer(transformadores, remainder="drop", verbose_feature_names_out=False)
    estimadores = {
        "lineal": LinearRegression(),
        "ridge": Ridge(alpha=p["ridge_alpha"]),
        "random_forest": RandomForestRegressor(n_estimators=int(p["rf_n_estimators"]),
                                               max_depth=int(p["rf_max_depth"]) if p["rf_max_depth"] else None,
                                               min_samples_leaf=int(p["rf_min_samples_leaf"]),
                                               random_state=SEMILLA, n_jobs=-1),
        "gradient_boosting": GradientBoostingRegressor(n_estimators=int(p["gb_n_estimators"]),
                                                       learning_rate=float(p["gb_learning_rate"]),
                                                       max_depth=int(p["gb_max_depth"]), random_state=SEMILLA),
    }
    if nombre not in estimadores:
        raise ValueError(f"Modelo desconocido: {nombre}")
    return Pipeline([("preprocesamiento", pre), ("modelo", estimadores[nombre])])


def division_cronologica(feat: pd.DataFrame, prop_prueba: float = 0.2) -> tuple[pd.Series, pd.Series, pd.Timestamp]:
    """Divide por periodos: los últimos ``prop_prueba`` meses forman el conjunto de prueba."""
    periodos = np.sort(feat["periodo"].unique())
    if len(periodos) < 10:
        raise ValueError("Se requieren al menos 10 meses con variables completas para dividir los datos.")
    idx = int(round(len(periodos) * (1 - prop_prueba)))
    idx = min(max(idx, 1), len(periodos) - 1)
    corte = pd.Timestamp(periodos[idx])
    entrenamiento = feat["periodo"] < corte
    prueba = feat["periodo"] >= corte
    return entrenamiento, prueba, corte


def particiones_temporales(periodos: pd.Series, n_splits: int = 5) -> list[tuple[np.ndarray, np.ndarray]]:
    """Ventanas expansivas sobre periodos completos (equivalente a TimeSeriesSplit por meses)."""
    unicos = np.sort(periodos.unique())
    n_splits = max(2, min(n_splits, len(unicos) - 1))
    tss = TimeSeriesSplit(n_splits=n_splits)
    valores = periodos.to_numpy()
    particiones = []
    for idx_tr, idx_va in tss.split(unicos):
        tr = np.flatnonzero(np.isin(valores, unicos[idx_tr]))
        va = np.flatnonzero(np.isin(valores, unicos[idx_va]))
        particiones.append((tr, va))
    return particiones


def metricas(y_real, y_pred) -> dict:
    """MAE, MSE, RMSE, R² y MAPE."""
    y_real = np.asarray(y_real, dtype=float)
    y_pred = np.asarray(y_pred, dtype=float)
    mse = mean_squared_error(y_real, y_pred)
    con_valor = y_real != 0
    mape = float(np.mean(np.abs((y_real[con_valor] - y_pred[con_valor]) / y_real[con_valor])) * 100) \
        if con_valor.any() else np.nan
    return {"MAE": mean_absolute_error(y_real, y_pred), "MSE": mse, "RMSE": float(np.sqrt(mse)),
            "R²": r2_score(y_real, y_pred) if len(y_real) > 1 else np.nan, "MAPE (%)": mape}


def _predecir_nivel(pipeline: Pipeline, X: pd.DataFrame, objetivo: str) -> np.ndarray:
    pred = pipeline.predict(X)
    return X["lag_1"].to_numpy(dtype=float) + pred if objetivo == "diferencia" else pred


def diagnostico_sobreajuste(m_train: dict, m_test: dict) -> tuple[str, str]:
    """Clasifica el ajuste del modelo comparando entrenamiento y prueba."""
    if not m_train or not m_test:
        return "Sin datos", "No se pudo evaluar el ajuste."
    ratio = m_test["RMSE"] / m_train["RMSE"] if m_train["RMSE"] > 0 else np.inf
    brecha_r2 = m_train["R²"] - m_test["R²"]
    if ratio > 1.6 and brecha_r2 > 0.10:
        return "Sobreajuste probable", (f"El RMSE de prueba es {fmt_num(ratio, 2)} veces el de entrenamiento y el R² cae "
                                        f"{fmt_num(brecha_r2, 2)} puntos: el modelo memoriza el entrenamiento.")
    if ratio > 1.25:
        return "Sobreajuste leve", f"El error de prueba es {fmt_num(ratio, 2)} veces el de entrenamiento."
    if m_test["R²"] < 0:
        return "Desempeño insuficiente", "El R² de prueba es negativo: el modelo es peor que predecir la media."
    return "Generalización adecuada", (f"El error de prueba es similar al de entrenamiento "
                                       f"(razón {fmt_num(ratio, 2)}).")


def entrenar_y_evaluar(feat: pd.DataFrame, modelos: list[str], params: dict | None = None,
                       prop_prueba: float = 0.2, n_splits: int = 5, objetivo: str = "diferencia",
                       incluir_volumen: bool = True) -> dict:
    """Entrena, valida y compara los modelos seleccionados.

    Devuelve un diccionario con métricas, resultados de validación cruzada,
    predicciones de prueba, importancias de variables y pipelines ajustados.
    """
    numericas, categoricas = columnas_modelo(feat, incluir_volumen)
    columnas = numericas + categoricas
    entrenamiento, prueba, corte = division_cronologica(feat, prop_prueba)
    tr = feat.loc[entrenamiento].reset_index(drop=True)
    te = feat.loc[prueba].reset_index(drop=True)
    X_tr, X_te = tr[columnas], te[columnas]
    y_tr, y_te = tr["y"].to_numpy(), te["y"].to_numpy()
    y_tr_ajuste = y_tr - tr["lag_1"].to_numpy() if objetivo == "diferencia" else y_tr
    particiones = particiones_temporales(tr["periodo"], n_splits)

    filas_metricas, filas_cv, importancias, pipelines = [], [], {}, {}
    predicciones = te[["periodo", "grupo", "y"]].copy()
    pred_entrenamiento = tr[["periodo", "grupo", "y"]].copy()
    for nombre in modelos:
        base = crear_pipeline(nombre, numericas, categoricas, params, objetivo)
        for i, (idx_a, idx_v) in enumerate(particiones, start=1):
            modelo_cv = clone(base).fit(X_tr.iloc[idx_a], y_tr_ajuste[idx_a])
            pred_v = _predecir_nivel(modelo_cv, X_tr.iloc[idx_v], objetivo)
            m = metricas(y_tr[idx_v], pred_v)
            filas_cv.append({"modelo": nombre, "Modelo": MODELOS.get(nombre, nombre), "Pliegue": i,
                             "Meses de entrenamiento": int(tr["periodo"].iloc[idx_a].nunique()),
                             "Meses de validación": int(tr["periodo"].iloc[idx_v].nunique()),
                             "RMSE": m["RMSE"], "MAE": m["MAE"]})
        final = clone(base).fit(X_tr, y_tr_ajuste)
        pipelines[nombre] = final
        p_tr = _predecir_nivel(final, X_tr, objetivo)
        p_te = _predecir_nivel(final, X_te, objetivo)
        predicciones[nombre] = p_te
        pred_entrenamiento[nombre] = p_tr
        m_tr, m_te = metricas(y_tr, p_tr), metricas(y_te, p_te)
        etiqueta, detalle = diagnostico_sobreajuste(m_tr, m_te)
        for conjunto, m in (("Entrenamiento", m_tr), ("Prueba", m_te)):
            filas_metricas.append({"modelo": nombre, "Modelo": MODELOS.get(nombre, nombre), "Conjunto": conjunto, **m})
        filas_metricas[-1]["Diagnóstico"] = etiqueta
        filas_metricas[-1]["Detalle"] = detalle
        estimador = final.named_steps["modelo"]
        if hasattr(estimador, "feature_importances_"):
            nombres = final.named_steps["preprocesamiento"].get_feature_names_out()
            importancias[nombre] = (pd.DataFrame({"variable": nombres, "importancia": estimador.feature_importances_})
                                    .sort_values("importancia", ascending=False).reset_index(drop=True))
        elif hasattr(estimador, "coef_"):
            nombres = final.named_steps["preprocesamiento"].get_feature_names_out()
            importancias[nombre] = (pd.DataFrame({"variable": nombres, "importancia": np.abs(estimador.coef_)})
                                    .sort_values("importancia", ascending=False).reset_index(drop=True))

    tabla_metricas = pd.DataFrame(filas_metricas)
    tabla_cv = pd.DataFrame(filas_cv)
    resumen_cv = (tabla_cv.groupby(["modelo", "Modelo"])["RMSE"].agg(["mean", "std"]).reset_index()
                  .rename(columns={"mean": "RMSE CV (media)", "std": "RMSE CV (desv.)"})
                  .sort_values("RMSE CV (media)").reset_index(drop=True))
    mejor = resumen_cv.iloc[0]["modelo"] if not resumen_cv.empty else None
    return {
        "metricas": tabla_metricas,
        "cv": tabla_cv,
        "resumen_cv": resumen_cv,
        "predicciones": predicciones,
        "pred_entrenamiento": pred_entrenamiento,
        "importancias": importancias,
        "pipelines": pipelines,
        "mejor": mejor,
        "corte": corte,
        "n_entrenamiento": int(len(tr)),
        "n_prueba": int(len(te)),
        "meses_entrenamiento": int(tr["periodo"].nunique()),
        "meses_prueba": int(te["periodo"].nunique()),
        "variables": columnas,
        "objetivo": objetivo,
        "n_splits": len(particiones),
    }


def tabla_comparativa(resultados: dict) -> pd.DataFrame:
    """Tabla resumen: métricas de prueba, RMSE de entrenamiento y validación cruzada por modelo."""
    m = resultados["metricas"]
    prueba = m[m["Conjunto"] == "Prueba"].set_index("modelo")
    entrenamiento = m[m["Conjunto"] == "Entrenamiento"].set_index("modelo")
    cv = resultados["resumen_cv"].set_index("modelo")
    filas = []
    for modelo in prueba.index:
        filas.append({
            "modelo": modelo,
            "Modelo": MODELOS.get(modelo, modelo),
            "MAE": prueba.loc[modelo, "MAE"],
            "MSE": prueba.loc[modelo, "MSE"],
            "RMSE": prueba.loc[modelo, "RMSE"],
            "R²": prueba.loc[modelo, "R²"],
            "RMSE entrenamiento": entrenamiento.loc[modelo, "RMSE"],
            "RMSE CV": cv.loc[modelo, "RMSE CV (media)"] if modelo in cv.index else np.nan,
            "Diagnóstico": prueba.loc[modelo, "Diagnóstico"],
        })
    return pd.DataFrame(filas).sort_values("RMSE CV").reset_index(drop=True)


def guardar_modelo(pipeline: Pipeline, nombre: str, metadatos: dict, directorio: Path | None = None) -> Path:
    """Guarda el pipeline entrenado con joblib junto con sus metadatos."""
    directorio = Path(directorio or MODELS_DIR)
    directorio.mkdir(parents=True, exist_ok=True)
    marca = datetime.now().strftime("%Y%m%d_%H%M%S")
    ruta = directorio / f"{nombre}_{marca}.joblib"
    joblib.dump({"modelo": pipeline, "metadatos": {**metadatos, "guardado": marca}}, ruta, compress=3)
    return ruta


def cargar_modelo(ruta: Path) -> dict:
    """Carga un modelo guardado con :func:`guardar_modelo`."""
    return joblib.load(ruta)
