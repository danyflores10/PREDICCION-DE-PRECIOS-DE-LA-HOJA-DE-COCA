"""Pronóstico académico del precio mensual de la hoja de coca.

Procedimiento:

1. Serie mensual del precio medio (Bs/lb) del dataset activo, con filtros opcionales.
2. Variables explicativas sin fuga de datos (rezagos, medias móviles desplazadas, mes).
3. Backtesting con origen móvil: el modelo se reentrena con la historia disponible
   y se evalúa un paso adelante en los últimos meses observados.
4. El modelo elegido se reentrena con toda la serie y proyecta de forma recursiva.
5. Intervalos aproximados: error del backtesting × √h (supuesto de errores
   independientes y de varianza constante). No son intervalos exactos.

Los resultados son estimaciones académicas: no constituyen cotizaciones oficiales.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.base import clone

from services.ml_lab import (
    MODELOS,
    construir_caracteristicas,
    crear_pipeline,
    metricas,
    preparar_panel,
)
from utils.formatters import fmt_num, fmt_periodo

MODELOS_PRONOSTICO = {**MODELOS, "estacional_ingenuo": "Referencia: mismo mes del año anterior"}
MIN_MESES_PRONOSTICO = 36
Z_80, Z_95 = 1.2816, 1.96


def serie_objetivo(df: pd.DataFrame) -> pd.DataFrame:
    """Serie mensual del precio medio de los registros válidos (excluye registros anuales)."""
    sub = df.loc[df["es_valido"] & df["granularidad"].isin(["Diaria", "Mensual"])]
    return preparar_panel(sub, "fecha", "precio_bs_lb", None, "cantidad_lb")


def _columnas(feat: pd.DataFrame) -> list[str]:
    # El volumen futuro no se conoce: se excluye para permitir la proyección recursiva.
    return [c for c in ["lag_1", "lag_2", "lag_3", "lag_12", "media_movil_3", "desv_movil_3",
                        "mes_sin", "mes_cos", "t"] if c in feat.columns]


def evaluar_suficiencia(panel: pd.DataFrame) -> dict:
    """Comprueba que existan suficientes meses continuos para pronosticar."""
    con_datos = int(panel["y"].notna().sum()) if not panel.empty else 0
    huecos = int(panel["y"].isna().sum()) if not panel.empty else 0
    ok = con_datos >= MIN_MESES_PRONOSTICO
    mensaje = "" if ok else (f"Se requieren al menos {MIN_MESES_PRONOSTICO} meses con datos para entrenar y validar "
                             f"un pronóstico; la selección actual tiene {con_datos}.")
    return {"ok": ok, "meses": con_datos, "huecos": huecos, "mensaje": mensaje}


def backtesting(feat: pd.DataFrame, modelos: list[str], params: dict | None = None, objetivo: str = "diferencia",
                n_prueba: int = 24, paso: int = 6) -> tuple[pd.DataFrame, dict[str, np.ndarray], pd.DataFrame]:
    """Evaluación con origen móvil: reentrena cada ``paso`` meses y predice un paso adelante.

    Devuelve la tabla de métricas, los residuos por modelo y las predicciones del backtesting.
    """
    columnas = _columnas(feat)
    n = len(feat)
    n_prueba = int(min(n_prueba, max(6, n // 4)))
    inicio = n - n_prueba
    filas, residuos = [], {}
    preds = feat.iloc[inicio:][["periodo", "y"]].copy().reset_index(drop=True)
    for nombre in modelos:
        base = crear_pipeline(nombre, columnas, [], params, objetivo)
        pred = np.empty(n_prueba)
        for origen in range(inicio, n, paso):
            fin = min(origen + paso, n)
            entrenamiento = feat.iloc[:origen]
            y_aj = entrenamiento["y"] - entrenamiento["lag_1"] if objetivo == "diferencia" else entrenamiento["y"]
            modelo = clone(base).fit(entrenamiento[columnas], y_aj)
            X = feat.iloc[origen:fin][columnas]
            p = modelo.predict(X)
            if objetivo == "diferencia":
                p = X["lag_1"].to_numpy() + p
            pred[origen - inicio:fin - inicio] = p
        real = feat["y"].iloc[inicio:].to_numpy()
        residuos[nombre] = real - pred
        preds[nombre] = pred
        filas.append({"modelo": nombre, "Modelo": MODELOS_PRONOSTICO[nombre], **metricas(real, pred)})
    tabla = pd.DataFrame(filas).sort_values("RMSE").reset_index(drop=True)
    return tabla, residuos, preds


def _fila_siguiente(historia: pd.DataFrame, periodo: pd.Timestamp, inicio: pd.Timestamp) -> pd.DataFrame:
    """Construye las variables explicativas del mes ``periodo`` a partir de la historia (real + estimada)."""
    y = historia["y"].to_numpy()
    ultimos3 = y[-3:]
    fila = {
        "lag_1": y[-1], "lag_2": y[-2], "lag_3": y[-3], "lag_12": y[-12],
        "media_movil_3": float(np.mean(ultimos3)),
        "desv_movil_3": float(np.std(ultimos3, ddof=1)),
        "mes_sin": np.sin(2 * np.pi * periodo.month / 12),
        "mes_cos": np.cos(2 * np.pi * periodo.month / 12),
        "t": (periodo.year - inicio.year) * 12 + (periodo.month - inicio.month),
    }
    return pd.DataFrame([fila])


def pronosticar(panel: pd.DataFrame, modelo: str, horizonte: int = 12, params: dict | None = None,
                objetivo: str = "diferencia", sigma: float | None = None) -> pd.DataFrame:
    """Reentrena con toda la serie y proyecta ``horizonte`` meses de forma recursiva."""
    serie = panel.dropna(subset=["y"]).sort_values("periodo")
    # Para la proyección recursiva se requiere continuidad: se usa el tramo final continuo
    periodos = serie["periodo"].reset_index(drop=True)
    saltos = periodos.diff().dt.days.fillna(31) > 31
    inicio_tramo = periodos[saltos].iloc[-1] if saltos.any() else periodos.iloc[0]
    serie = serie[serie["periodo"] >= inicio_tramo]
    if len(serie) < 24:
        raise ValueError(f"El tramo continuo final tiene {len(serie)} meses; se requieren al menos 24 para proyectar.")
    feat = construir_caracteristicas(panel[panel["periodo"] >= inicio_tramo])
    columnas = _columnas(feat)
    y_aj = feat["y"] - feat["lag_1"] if objetivo == "diferencia" else feat["y"]
    ajustado = crear_pipeline(modelo, columnas, [], params, objetivo).fit(feat[columnas], y_aj)
    inicio = inicio_tramo
    historia = serie[["periodo", "y"]].copy()
    filas = []
    for h in range(1, horizonte + 1):
        periodo = historia["periodo"].iloc[-1] + pd.DateOffset(months=1)
        X = _fila_siguiente(historia, periodo, inicio)[columnas]
        p = float(ajustado.predict(X)[0])
        estimado = X["lag_1"].iloc[0] + p if objetivo == "diferencia" else p
        filas.append({"periodo": periodo, "h": h, "estimacion": estimado})
        historia = pd.concat([historia, pd.DataFrame({"periodo": [periodo], "y": [estimado]})], ignore_index=True)
    resultado = pd.DataFrame(filas)
    if sigma is not None and np.isfinite(sigma):
        ancho = sigma * np.sqrt(resultado["h"])
        resultado["li_80"] = resultado["estimacion"] - Z_80 * ancho
        resultado["ls_80"] = resultado["estimacion"] + Z_80 * ancho
        resultado["li_95"] = resultado["estimacion"] - Z_95 * ancho
        resultado["ls_95"] = resultado["estimacion"] + Z_95 * ancho
    return resultado


def ejecutar_pronostico(panel: pd.DataFrame, modelos: list[str], horizonte: int = 12, params: dict | None = None,
                        objetivo: str = "diferencia", modelo_elegido: str | None = None,
                        n_prueba: int = 24) -> dict:
    """Flujo completo: backtesting, selección del modelo y proyección con intervalos aproximados."""
    suficiencia = evaluar_suficiencia(panel)
    if not suficiencia["ok"]:
        return {"ok": False, "mensaje": suficiencia["mensaje"]}
    feat = construir_caracteristicas(panel)
    if len(feat) < 30:
        return {"ok": False, "mensaje": "La serie tiene demasiados huecos: quedan menos de 30 meses con rezagos completos."}
    tabla, residuos, preds = backtesting(feat, modelos, params, objetivo, n_prueba)
    elegido = modelo_elegido if modelo_elegido in residuos else tabla.iloc[0]["modelo"]
    sigma = float(np.std(residuos[elegido], ddof=1)) if len(residuos[elegido]) > 1 else np.nan
    try:
        futuro = pronosticar(panel, elegido, horizonte, params, objetivo, sigma)
    except ValueError as exc:
        return {"ok": False, "mensaje": str(exc)}
    referencia = tabla.set_index("modelo").loc["ultimo_valor", "RMSE"] if "ultimo_valor" in residuos else np.nan
    return {"ok": True, "tabla": tabla, "residuos": residuos, "backtest": preds, "pronostico": futuro,
            "modelo": elegido, "sigma": sigma, "rmse_referencia": referencia,
            "historico": panel.dropna(subset=["y"])[["periodo", "y"]], "objetivo": objetivo,
            "huecos": suficiencia["huecos"]}


def interpretar_pronostico(resultado: dict) -> str:
    """Resumen textual del pronóstico y de su comparación con la referencia ingenua."""
    if not resultado.get("ok"):
        return resultado.get("mensaje", "")
    fc = resultado["pronostico"]
    hist = resultado["historico"]
    ultimo = hist.iloc[-1]
    final = fc.iloc[-1]
    cambio = (final["estimacion"] / ultimo["y"] - 1) * 100
    tabla = resultado["tabla"].set_index("modelo")
    rmse = tabla.loc[resultado["modelo"], "RMSE"]
    texto = (f"Con el modelo {MODELOS_PRONOSTICO[resultado['modelo']]} el precio medio estimado para "
             f"{fmt_periodo(final['periodo'])} es {fmt_num(final['estimacion'], 2)} Bs/lb, frente a "
             f"{fmt_num(ultimo['y'], 2)} Bs/lb observados en {fmt_periodo(ultimo['periodo'])} "
             f"({'+' if cambio >= 0 else ''}{fmt_num(cambio, 1)} %). En el backtesting el error típico a un mes fue "
             f"RMSE = {fmt_num(rmse, 2)} Bs/lb")
    ref = resultado.get("rmse_referencia")
    if ref is not None and np.isfinite(ref) and resultado["modelo"] != "ultimo_valor":
        mejora = (1 - rmse / ref) * 100
        texto += (f", {fmt_num(abs(mejora), 1)} % {'menor' if mejora >= 0 else 'mayor'} que la referencia del último "
                  f"valor observado ({fmt_num(ref, 2)} Bs/lb)")
    texto += (". La incertidumbre crece con el horizonte; los intervalos son aproximados y suponen que las "
              "condiciones históricas se mantienen.")
    return texto
