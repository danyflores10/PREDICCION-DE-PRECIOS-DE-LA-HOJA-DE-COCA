"""Módulo 7 · Laboratorio educativo de Machine Learning.

Por defecto usa el dataset SINTÉTICO de café de los Yungas, independiente de los
registros de ADEPCOCA. Sus resultados son una demostración académica.
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.kpi import KPI, tarjetas_kpi
from components.layout import banner, encabezado_pagina, interpretacion, seccion, sin_datos
from components.tables import tabla_formateada
from services import reports, state
from services.ml_lab import (
    DESCRIPCION_VARIABLES,
    MEDIDAS_PREVENCION_FUGA,
    MODELOS,
    OBJETIVOS,
    PARAMETROS_DEFECTO,
    construir_caracteristicas,
    entrenar_y_evaluar,
    etiqueta_variable,
    guardar_modelo,
    preparar_panel,
    tabla_comparativa,
)
from utils.config import COLOR_AZUL_KPI, SERIES
from utils.formatters import fmt_int, fmt_num

FUENTES = {
    "cafe": "Café de los Yungas — dataset de práctica (recomendado)",
    "coca": "Hoja de coca — dataset activo del sistema",
}


@st.cache_data(show_spinner=False, max_entries=4)
def _panel_cafe(df: pd.DataFrame) -> pd.DataFrame:
    return preparar_panel(df, "Fecha", "Precio (Bs/lb)", "Regional", "Cantidad (lb)")


def _datos_fuente(fuente: str) -> tuple[pd.DataFrame | None, pd.DataFrame | None]:
    """Devuelve (registros, panel mensual por regional) de la fuente elegida."""
    if fuente == "cafe":
        cafe = state.cargar_cafe()
        if cafe is None:
            return None, None
        return cafe, _panel_cafe(cafe)
    estado = state.coca()
    if not estado:
        return None, None
    validos = estado["proc"].loc[estado["proc"]["es_valido"] & estado["proc"]["granularidad"].isin(["Diaria", "Mensual"])]
    return validos, preparar_panel(validos, "fecha", "precio_bs_lb", "regional", "cantidad_lb")


def _resumen_fuente(fuente: str, registros: pd.DataFrame, panel: pd.DataFrame) -> None:
    col_fecha, col_precio, col_grupo = (("Fecha", "Precio (Bs/lb)", "Regional") if fuente == "cafe"
                                        else ("fecha", "precio_bs_lb", "regional"))
    fechas = pd.to_datetime(registros[col_fecha], errors="coerce")
    tarjetas_kpi([
        KPI("Registros", fmt_int(len(registros)), "Transacciones originales", "database", COLOR_AZUL_KPI),
        KPI("Periodo", f"{fechas.min():%Y} – {fechas.max():%Y}", f"{fmt_int(panel['periodo'].nunique())} meses", "calendar",
            SERIES[4]),
        KPI("Grupos (regionales)", fmt_int(registros[col_grupo].nunique()), "Panel mensual por regional", "map_pin",
            SERIES[3]),
        KPI("Precio medio", fmt_num(registros[col_precio].mean(), 2), f"Rango {fmt_num(registros[col_precio].min(), 2)} – "
            f"{fmt_num(registros[col_precio].max(), 2)}", "coins", SERIES[0], "Bs/lb"),
    ])
    general = panel.groupby("periodo")["y"].mean().reset_index().rename(columns={"y": "valor"})
    general["n_obs"] = panel.groupby("periodo")["n_obs"].sum().to_numpy()
    with st.container(border=True):
        nombre = "café sintético" if fuente == "cafe" else "hoja de coca"
        charts.mostrar(charts.serie_temporal(general, f"Serie mensual del precio — {nombre}", altura=360,
                                             subtitulo="Promedio de las regionales"), f"ml_serie_{fuente}")


def _formulario() -> dict | None:
    with st.form("form_ml"):
        seccion("Configuración del experimento", None, "sliders")
        c1, c2, c3 = st.columns([1.5, 1, 1])
        objetivo = c1.radio("Variable objetivo", list(OBJETIVOS), format_func=OBJETIVOS.get, key="ml_obj")
        prop = c2.slider("Proporción de prueba", 0.10, 0.40, 0.20, 0.05, key="ml_prop",
                         help="Últimos meses reservados para la evaluación final (división cronológica).")
        n_splits = c3.slider("Pliegues de validación temporal", 3, 8, 5, key="ml_splits")
        modelos = st.multiselect("Modelos", list(MODELOS), default=list(MODELOS), format_func=MODELOS.get, key="ml_modelos")
        volumen = st.toggle("Incluir el volumen del mes anterior como variable", value=True, key="ml_vol")
        with st.expander("Hiperparámetros", icon=":material/tune:"):
            h1, h2, h3 = st.columns(3)
            alpha = h1.number_input("Ridge · alpha", 0.001, 1000.0, float(PARAMETROS_DEFECTO["ridge_alpha"]), format="%.3f")
            rf_n = h2.slider("Random Forest · árboles", 50, 600, int(PARAMETROS_DEFECTO["rf_n_estimators"]), 50)
            rf_depth = h2.slider("Random Forest · profundidad máxima", 2, 20, int(PARAMETROS_DEFECTO["rf_max_depth"]))
            rf_leaf = h2.slider("Random Forest · mínimo por hoja", 1, 20, int(PARAMETROS_DEFECTO["rf_min_samples_leaf"]))
            gb_n = h3.slider("Gradient Boosting · etapas", 50, 600, int(PARAMETROS_DEFECTO["gb_n_estimators"]), 50)
            gb_lr = h3.select_slider("Gradient Boosting · tasa de aprendizaje", [0.01, 0.02, 0.05, 0.1, 0.2],
                                     value=PARAMETROS_DEFECTO["gb_learning_rate"])
            gb_depth = h3.slider("Gradient Boosting · profundidad", 1, 8, int(PARAMETROS_DEFECTO["gb_max_depth"]))
        enviado = st.form_submit_button("Entrenar y evaluar modelos", type="primary", icon=":material/play_arrow:")
    if not enviado:
        return None
    if not modelos:
        st.error("Seleccione al menos un modelo.", icon=":material/error:")
        return None
    return {"objetivo": objetivo, "prop": prop, "n_splits": n_splits, "modelos": modelos, "volumen": volumen,
            "params": {"ridge_alpha": alpha, "rf_n_estimators": rf_n, "rf_max_depth": rf_depth,
                       "rf_min_samples_leaf": rf_leaf, "gb_n_estimators": gb_n, "gb_learning_rate": gb_lr,
                       "gb_max_depth": gb_depth}}


def _resultados(res: dict, cfg: dict, fuente: str) -> None:
    comp = tabla_comparativa(res)
    mejor = res["mejor"]
    fila_mejor = comp.set_index("modelo").loc[mejor]
    referencia = comp.set_index("modelo")["RMSE"].get("ultimo_valor")
    mejora = (1 - fila_mejor["RMSE"] / referencia) * 100 if referencia else None
    seccion("Resultados", f"Corte cronológico: {res['corte']:%m/%Y} · entrenamiento {res['meses_entrenamiento']} meses · "
            f"prueba {res['meses_prueba']} meses", "award")
    tarjetas_kpi([
        KPI("Mejor modelo (validación)", MODELOS[mejor].replace("Referencia: ", ""), "Menor RMSE medio en la validación "
            "cruzada temporal", "award", COLOR_AZUL_KPI),
        KPI("RMSE en prueba", fmt_num(fila_mejor["RMSE"], 3), f"MAE {fmt_num(fila_mejor['MAE'], 3)}", "target", SERIES[2],
            "Bs/lb"),
        KPI("R² en prueba", fmt_num(fila_mejor["R²"], 3), fila_mejor["Diagnóstico"], "gauge", SERIES[0]),
        KPI("Mejora vs referencia", f"{fmt_num(mejora, 1)} %" if mejora is not None else "—",
            "Reducción del RMSE frente al último valor observado", "trending_down", SERIES[3]),
    ])
    seccion("Comparación de modelos", "Métricas del conjunto de prueba; selección por validación cruzada", "table")
    tabla_formateada(comp.drop(columns="modelo"), {c: "%.4f" for c in ["MAE", "MSE", "RMSE", "R²", "RMSE entrenamiento",
                                                                         "RMSE CV"]}, clave="ml_tabla_comp")
    nombres = {m: MODELOS[m] for m in comp["modelo"]}
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        orden = comp.assign(Modelo=comp["modelo"].map(nombres))
        fig = charts.barras_agrupadas(orden, "Modelo", ["MAE", "RMSE"], ["MAE", "RMSE"],
                                      "Comparación de errores en el conjunto de prueba", "Modelo", "Error (Bs/lb)",
                                      subtitulo="Menor es mejor", altura=400)
        charts.mostrar(fig, "ml_errores", f"{MODELOS[mejor]} obtiene el menor error de validación. Si un modelo complejo "
                       "no supera claramente a la referencia del último valor, su complejidad no está justificada.")
    with c2, st.container(border=True):
        charts.mostrar(charts.pliegues_cv(res["cv"]), "ml_cv", "Errores estables entre pliegues indican un desempeño "
                       "consistente en distintos periodos; saltos grandes revelan sensibilidad a cambios de régimen.")
    pred = res["predicciones"]
    with st.container(border=True):
        charts.mostrar(charts.observado_vs_estimado(pred, nombres, "Valores observados frente a estimados (promedio de "
                                                    "regionales)"), "ml_obs_est",
                       "La línea gris es el precio observado en el periodo de prueba. Las estimaciones que siguen sus "
                       "giros sin retraso reflejan mejor la dinámica; las que solo repiten el mes anterior se desplazan "
                       "un mes a la derecha.")
    c1, c2 = st.columns(2)
    modelo_sel = c1.selectbox("Modelo para el detalle", list(nombres), format_func=nombres.get,
                              index=list(nombres).index(mejor), key="ml_modelo_det")
    with c1, st.container(border=True):
        charts.mostrar(charts.real_vs_estimado(pred, modelo_sel, nombres[modelo_sel]), f"ml_disp_{modelo_sel}")
    with c2, st.container(border=True):
        charts.mostrar(charts.residuos_caja(pred, nombres), "ml_residuos",
                       "Residuos centrados en cero indican ausencia de sesgo; cajas estrechas indican errores pequeños y "
                       "estables.")
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        charts.mostrar(charts.histograma_residuos((pred["y"] - pred[modelo_sel]).to_numpy(), nombres[modelo_sel]),
                       f"ml_hist_res_{modelo_sel}")
    with c2, st.container(border=True):
        imp = res["importancias"].get(modelo_sel)
        if imp is not None:
            imp = imp.assign(variable=imp["variable"].map(etiqueta_variable))
            charts.mostrar(charts.importancias(imp, nombres[modelo_sel]), f"ml_imp_{modelo_sel}",
                           "Para árboles: reducción media de impureza; para modelos lineales: magnitud del coeficiente "
                           "estandarizado. La importancia indica utilidad predictiva, no causalidad.")
        else:
            st.info("El modelo de referencia no estima parámetros: repite el último valor observado.",
                    icon=":material/info:")
    seccion("Evaluación del sobreajuste", "Comparación entre entrenamiento y prueba", "scale")
    sobre = res["metricas"]
    pivot = sobre.pivot_table(index="Modelo", columns="Conjunto", values=["RMSE", "R²"]).round(4)
    pivot.columns = [f"{m} · {c}" for m, c in pivot.columns]
    diag = sobre[sobre["Conjunto"] == "Prueba"].set_index("Modelo")[["Diagnóstico", "Detalle"]]
    st.dataframe(pivot.join(diag).reset_index(), hide_index=True, width="stretch")
    with st.expander("Prevención de fuga de datos y variables utilizadas", icon=":material/shield:"):
        st.markdown("\n".join(f"- {m}" for m in MEDIDAS_PREVENCION_FUGA))
        variables = pd.DataFrame([{"Variable": v, "Descripción": DESCRIPCION_VARIABLES.get(v, v)} for v in res["variables"]])
        st.dataframe(variables, hide_index=True, width="stretch")
    contexto = {"Fuente": FUENTES[fuente], "Objetivo": OBJETIVOS[cfg["objetivo"]], "Proporción de prueba": cfg["prop"],
                "Pliegues": res["n_splits"], "Corte": f"{res['corte']:%m/%Y}", **cfg["params"]}
    c1, c2 = st.columns(2)
    c1.download_button("Descargar resultados del laboratorio (Excel)", data=lambda: reports.resultados_ml_excel(res, contexto),
                       file_name=f"laboratorio_ml_{fuente}.xlsx", icon=":material/download:", on_click="ignore",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    if c2.button("Guardar el mejor modelo (joblib)", icon=":material/save:", width="stretch"):
        try:
            ruta = guardar_modelo(res["pipelines"][mejor], f"lab_{fuente}_{mejor}", {**contexto, "variables": res["variables"]})
            st.success(f"Modelo guardado en models/{ruta.name}", icon=":material/check_circle:")
        except OSError as exc:
            st.error(f"No se pudo guardar el modelo: {exc}", icon=":material/error:")


def render() -> None:
    encabezado_pagina("Laboratorio de Machine Learning", "Demostración académica de regresión supervisada con "
                      "validación temporal, pipelines y prevención de fuga de datos.", "flask")
    fuente = st.segmented_control("Dataset del laboratorio", list(FUENTES), format_func=FUENTES.get, default="cafe",
                                  key="ml_fuente") or "cafe"
    if fuente == "cafe":
        banner("Este laboratorio usa el dataset de práctica de precios de café de los Yungas, independiente de los "
               "registros de ADEPCOCA. Sus resultados ilustran técnicas de Machine Learning y no deben presentarse "
               "como estimaciones del precio de la hoja de coca.", "edu", "Laboratorio con el dataset de café")
    else:
        banner("Se usa el dataset activo de hoja de coca. Para pronósticos con intervalos de confianza utilice el "
               "módulo «Predicción de precios».", "edu", "Laboratorio con el dataset de hoja de coca")
    registros, panel = _datos_fuente(fuente)
    if registros is None or panel is None or panel.empty:
        sin_datos("No se encontró el dataset seleccionado.")
        return
    _resumen_fuente(fuente, registros, panel)
    cfg = _formulario()
    if cfg is not None:
        feat = construir_caracteristicas(panel)
        if feat["periodo"].nunique() < 30:
            st.warning("Se requieren al menos 30 meses con variables completas para el experimento.",
                       icon=":material/warning:")
            return
        with st.spinner("Entrenando y validando modelos…"):
            try:
                res = entrenar_y_evaluar(feat, cfg["modelos"], cfg["params"], cfg["prop"], cfg["n_splits"],
                                         cfg["objetivo"], cfg["volumen"])
            except ValueError as exc:
                st.error(str(exc), icon=":material/error:")
                return
        st.session_state["ml"] = {"resultado": res, "cfg": cfg, "fuente": fuente}
    guardado = st.session_state.get("ml")
    if not guardado or guardado.get("fuente") != fuente:
        interpretacion("Configure el experimento y presione «Entrenar y evaluar modelos». Se comparan cinco modelos con "
                       "división cronológica, validación cruzada temporal y métricas MAE, MSE, RMSE y R².",
                       "Cómo usar el laboratorio")
        return
    _resultados(guardado["resultado"], guardado["cfg"], fuente)


render()
