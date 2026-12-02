"""Predicción académica del precio mensual de la hoja de coca (Bs/lb)."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from components import charts
from components.kpi import KPI, tarjetas_kpi
from components.layout import (
    banner,
    bloque_html,
    cabecera_tarjeta,
    e,
    encabezado_pagina,
    interpretacion,
    seccion,
    tarjeta,
)
from components.tables import tabla_formateada
from components.widgets import ItemProgreso, lista_progreso, medidor_circular, tarjeta_resumen
from services import forecast, reports, state
from services.etl import calidades_presentes
from services.ml_lab import OBJETIVOS, guardar_modelo
from utils.config import (
    COLOR_MODELO,
    COLOR_NARANJA,
    COLOR_ROSA,
    COLOR_TURQUESA,
    COLOR_VIOLETA,
    PROVINCIAS,
    REGIONAL_NOMBRES,
    SERIES,
)
from utils.formatters import fmt_num, fmt_pct, fmt_periodo

TODAS = "Todas"
HISTORIA = {"3 años": 36, "6 años": 72, "Todo": 10_000}
NOMBRE_CORTO = {
    "ultimo_valor": "Último valor", "lineal": "Lineal", "ridge": "Ridge", "random_forest": "Random Forest",
    "gradient_boosting": "Gradient Boosting", "estacional_ingenuo": "Estacional ingenuo",
}


def _formulario(df: pd.DataFrame) -> tuple[dict | None, bool]:
    """Formulario de configuración. Devuelve la configuración vigente y si se presionó «Generar pronóstico»."""
    with st.form("form_pronostico"):
        seccion("Serie a pronosticar", "Precio medio mensual de los registros válidos", "filter")
        c1, c2, c3 = st.columns(3)
        provincias = [TODAS] + [p for p in PROVINCIAS if p in df["provincia"].unique()]
        provincia = c1.selectbox("Provincia", provincias, key="fc_prov")
        regionales = [TODAS] + [r for r in REGIONAL_NOMBRES if r in df["regional"].unique()]
        regional = c2.selectbox("Regional", regionales, key="fc_reg",
                                help="Si elige una regional, prevalece sobre la provincia.")
        calidad = c3.selectbox("Calidad", [TODAS] + calidades_presentes(df), key="fc_cal")
        seccion("Configuración del modelo", None, "sliders")
        c1, c2, c3 = st.columns([1, 1.4, 1.2])
        horizonte = c1.select_slider("Horizonte (meses)", options=[3, 6, 9, 12, 18, 24], value=12, key="fc_h")
        objetivo = c2.radio("Variable objetivo", list(OBJETIVOS), format_func=OBJETIVOS.get, key="fc_obj")
        seleccion = c3.radio("Selección del modelo", ["Automática (menor RMSE)", "Manual"], key="fc_sel")
        opciones_modelos = list(forecast.MODELOS_PRONOSTICO)
        modelos = st.multiselect("Modelos a comparar en el backtesting", opciones_modelos, default=opciones_modelos,
                                 format_func=forecast.MODELOS_PRONOSTICO.get, key="fc_modelos")
        manual = st.selectbox("Modelo manual (si la selección es manual)", opciones_modelos,
                              format_func=forecast.MODELOS_PRONOSTICO.get, index=opciones_modelos.index("ridge"),
                              key="fc_manual")
        enviado = st.form_submit_button("Generar pronóstico", type="primary", icon=":material/trending_up:")
    if not modelos:
        if enviado:
            st.error("Seleccione al menos un modelo.", icon=":material/error:")
        return None, enviado
    if seleccion == "Manual" and manual not in modelos:
        modelos = modelos + [manual]
    return ({"provincia": provincia, "regional": regional, "calidad": calidad, "horizonte": horizonte,
             "objetivo": objetivo, "modelos": modelos, "manual": manual if seleccion == "Manual" else None}, enviado)


def _filtrar(df: pd.DataFrame, cfg: dict) -> tuple[pd.DataFrame, str]:
    sub = df
    partes = []
    if cfg["regional"] != TODAS:
        sub = sub[sub["regional"] == cfg["regional"]]
        partes.append(cfg["regional"])
    elif cfg["provincia"] != TODAS:
        sub = sub[sub["provincia"] == cfg["provincia"]]
        partes.append(cfg["provincia"])
    if cfg["calidad"] != TODAS:
        sub = sub[sub["calidad"] == cfg["calidad"]]
        partes.append(f"calidad {cfg['calidad']}")
    return sub, ", ".join(partes) or "Todas las regionales y calidades"


def _nombre(modelo: str) -> str:
    return forecast.MODELOS_PRONOSTICO[modelo].replace("Referencia: ", "")


def _kpis(res: dict, cfg: dict) -> None:
    fc, tabla, modelo = res["pronostico"], res["tabla"], res["modelo"]
    fila = tabla.set_index("modelo").loc[modelo]
    ultimo, primero, final = res["historico"].iloc[-1], fc.iloc[0], fc.iloc[-1]
    cambio_1 = (primero["estimacion"] / ultimo["y"] - 1) * 100
    cambio_h = (final["estimacion"] / ultimo["y"] - 1) * 100
    tarjetas_kpi([
        KPI("Modelo seleccionado", NOMBRE_CORTO.get(modelo, _nombre(modelo)),
            f"{_nombre(modelo)} · " + ("elegido por menor RMSE" if cfg["manual"] is None else "elegido manualmente"),
            "line_chart", COLOR_VIOLETA),
        KPI("Error típico (RMSE)", fmt_num(fila["RMSE"], 2), f"MAE {fmt_num(fila['MAE'], 2)} · MAPE "
            f"{fmt_num(fila['MAPE (%)'], 1)} %", "target", COLOR_TURQUESA, "Bs/lb"),
        KPI("Próximo mes", fmt_num(primero["estimacion"], 2), f"{fmt_periodo(primero['periodo'])} · IC 95 %: "
            f"{fmt_num(primero.get('li_95', np.nan), 1)}–{fmt_num(primero.get('ls_95', np.nan), 1)}", "calendar",
            COLOR_NARANJA, "Bs/lb", delta=cambio_1, delta_texto="vs. último observado"),
        KPI(f"Al mes {cfg['horizonte']}", fmt_num(final["estimacion"], 2), fmt_periodo(final["periodo"]),
            "trending_up" if cambio_h >= 0 else "trending_down", COLOR_ROSA, "Bs/lb", delta=cambio_h,
            delta_texto="vs. último observado"),
    ], estilo="cabecera")


def _grafico_principal(res: dict, descripcion: str) -> None:
    with tarjeta("fc_principal"):
        izq, der = st.columns([1.6, 1], vertical_alignment="center")
        with izq:
            cabecera_tarjeta("Pronóstico del precio medio mensual", f"{descripcion} · modelo {_nombre(res['modelo'])}",
                             "line_chart")
        with der, st.container(horizontal_alignment="right", key="ac_ctrl_fc_historia"):
            vista = st.segmented_control("Historia visible", list(HISTORIA), default="6 años", required=True,
                                         key="fc_historia", label_visibility="collapsed",
                                         help="Años de historia observada que se muestran antes del pronóstico")
        leyenda = "".join(f'<span class="ac-legend-item"><i class="{forma}" style="--c:{color}"></i>{e(nombre)}</span>'
                          for nombre, color, forma in charts.LEYENDA_PRONOSTICO)
        bloque_html(f'<div class="ac-legend">{leyenda}</div>')
        fig = charts.pronostico(res["historico"], res["pronostico"], None, meses_historia=HISTORIA.get(vista, 72),
                                backtest=res["backtest"], modelo_backtest=res["modelo"], altura=440, selector=False,
                                leyenda=False)
        charts.mostrar(fig, "fc_principal", forecast.interpretar_pronostico(res), "Interpretación del pronóstico")


def _resumen(res: dict, cfg: dict) -> None:
    fc, hist = res["pronostico"], res["historico"]
    ultimo, primero, final = hist.iloc[-1], fc.iloc[0], fc.iloc[-1]
    cambio = (final["estimacion"] / ultimo["y"] - 1) * 100
    tabla = res["tabla"].set_index("modelo")
    filas = [
        ("calendar", f"Último observado · {charts.etiqueta_mes(ultimo['periodo'])}", f"{fmt_num(ultimo['y'], 2)} Bs/lb"),
        ("trending_up", f"Próximo mes · {charts.etiqueta_mes(primero['periodo'])}",
         f"{fmt_num(primero['estimacion'], 2)} Bs/lb"),
        ("target", f"Al mes {cfg['horizonte']} · {charts.etiqueta_mes(final['periodo'])}",
         f"{fmt_num(final['estimacion'], 2)} Bs/lb"),
        ("activity", "Variación esperada", f"{'+' if cambio >= 0 else ''}{fmt_num(cambio, 1)} %"),
    ]
    if {"li_95", "ls_95"}.issubset(fc.columns):
        filas.append(("sliders", "IC 95 % próximo mes", f"{fmt_num(primero['li_95'], 1)} – {fmt_num(primero['ls_95'], 1)}"))
    ref = res.get("rmse_referencia")
    if ref is not None and np.isfinite(ref) and res["modelo"] != "ultimo_valor" and ref > 0:
        mejora = (1 - tabla.loc[res["modelo"], "RMSE"] / ref) * 100
        filas.append(("award", "Mejora frente a la referencia", f"{'+' if mejora >= 0 else ''}{fmt_num(mejora, 1)} %"))
    tarjeta_resumen("Resumen del pronóstico", filas,
                      subtitulo=f"{len(res['backtest'])} meses de backtesting · σ = {fmt_num(res['sigma'], 2)} Bs/lb",
                      nota="Estimación académica basada en patrones históricos; no constituye una cotización oficial.")


def _errores_modelos(res: dict) -> None:
    with tarjeta("fc_errores"):
        cabecera_tarjeta("Error por modelo en el backtesting", "MAE y RMSE a un mes adelante (menor es mejor)",
                         "bar_chart")
        tabla = res["tabla"].copy()
        tabla["Nombre"] = tabla["modelo"].map(NOMBRE_CORTO).fillna(tabla["Modelo"])
        tabla = tabla.sort_values("RMSE")
        fig = charts.barras_pista(tabla, "Nombre", ["MAE", "RMSE"], ["MAE", "RMSE"], [SERIES[0], SERIES[1]],
                                  eje_y="Error (Bs/lb)", formato=",.3f", etiquetar_ultimo=False, altura=360,
                                  etiquetas_eje=[n.replace(" ", "<br>", 1) for n in tabla["Nombre"]])
        mejor = tabla.iloc[0]
        charts.mostrar(fig, "fc_errores", f"El menor error lo obtiene {mejor['Nombre']} (RMSE = {fmt_num(mejor['RMSE'], 3)} "
                       f"Bs/lb). Un modelo útil debe superar a las referencias ingenuas (último valor y mismo mes del "
                       "año anterior); si no lo hace, su complejidad no está justificada.", "Lectura del gráfico")


def _intervalos(res: dict) -> None:
    with tarjeta("fc_intervalos"):
        cabecera_tarjeta("Estimación mensual e intervalos de confianza",
                         "Barra clara: 95 % · barra intensa: 80 % · línea: estimación puntual", "calendar_range")
        fc = res["pronostico"]
        charts.mostrar(charts.intervalos_pronostico(fc, altura=360), "fc_intervalos",
                       "Las barras muestran el rango plausible del precio para cada mes. Se ensanchan con el horizonte "
                       "porque la proyección es recursiva: los errores de los primeros meses se trasladan a los "
                       "siguientes.", "Lectura del gráfico")


def _ranking(res: dict) -> None:
    with tarjeta("fc_ranking"):
        cabecera_tarjeta("Ranking de modelos", "Barra: RMSE del mejor modelo ÷ RMSE de cada modelo", "award",
                         insignia="Backtesting")
        tabla = res["tabla"].sort_values("RMSE")
        mejor_rmse = float(tabla["RMSE"].min()) or 1.0
        items = []
        for _, f in tabla.iterrows():
            relativo = mejor_rmse / float(f["RMSE"]) * 100 if f["RMSE"] else 0
            precision = max(0.0, 100 - float(f["MAPE (%)"])) if pd.notna(f["MAPE (%)"]) else np.nan
            seleccionado = f["modelo"] == res["modelo"]
            items.append(ItemProgreso(
                nombre=NOMBRE_CORTO.get(f["modelo"], f["Modelo"]) + (" · seleccionado" if seleccionado else ""),
                porcentaje=relativo, insignia=f"RMSE {fmt_num(f['RMSE'], 3)}",
                nota=f"MAE {fmt_num(f['MAE'], 3)} · MAPE {fmt_num(f['MAPE (%)'], 2)} % · R² {fmt_num(f['R²'], 3)} · "
                     f"precisión {fmt_pct(precision)}",
                color=COLOR_MODELO.get(f["modelo"], COLOR_VIOLETA), destacado=seleccionado,
                nombre_icono="check_circle" if seleccionado else "line_chart"))
        lista_progreso(items)


def _precision(res: dict) -> None:
    with tarjeta("fc_precision"):
        cabecera_tarjeta("Precisión del modelo seleccionado", "100 − MAPE del backtesting", "target")
        fila = res["tabla"].set_index("modelo").loc[res["modelo"]]
        precision = max(0.0, 100 - float(fila["MAPE (%)"]))
        medidor_circular(precision, "Precisión", fmt_pct(precision), "fc_precision",
                         leyenda=f"Modelo: {forecast.MODELOS_PRONOSTICO[res['modelo']]}")
        tabla = res["tabla"].assign(Modelo=res["tabla"]["modelo"].map(NOMBRE_CORTO).fillna(res["tabla"]["Modelo"]))
        tabla_formateada(tabla[["Modelo", "MAE", "RMSE", "R²", "MAPE (%)"]],
                         {"MAE": "%.3f", "RMSE": "%.3f", "R²": "%.3f", "MAPE (%)": "%.2f"}, clave="fc_tabla_modelos")
        st.caption("Backtesting de origen móvil: cada 6 meses el modelo se reentrena solo con la historia disponible y "
                   "estima el mes siguiente, como ocurriría en la práctica.")


def _valores_y_residuos(res: dict) -> None:
    fc, modelo = res["pronostico"], res["modelo"]
    c1, c2 = st.columns([1.25, 1], gap="medium")
    with c1, tarjeta("fc_valores"):
        cabecera_tarjeta("Valores estimados", "Intervalos aproximados al 80 % y 95 % (Bs/lb)", "table")
        tabla_fc = fc.assign(Periodo=fc["periodo"].map(fmt_periodo)).drop(columns=["periodo", "h"])
        tabla_fc = tabla_fc.rename(columns={"estimacion": "Estimación", "li_80": "Inf. 80 %", "ls_80": "Sup. 80 %",
                                            "li_95": "Inf. 95 %", "ls_95": "Sup. 95 %"})
        tabla_formateada(tabla_fc[["Periodo"] + [c for c in tabla_fc.columns if c != "Periodo"]],
                         {c: "%.2f" for c in ["Estimación", "Inf. 80 %", "Sup. 80 %", "Inf. 95 %", "Sup. 95 %"]},
                         altura=38 + 35 * len(tabla_fc), clave="fc_tabla_valores")
        st.caption("La estimación de cada mes usa como rezagos las estimaciones previas.")
    with c2, tarjeta("fc_residuos"):
        cabecera_tarjeta("Residuos del backtesting", f"Observado − estimado · {_nombre(modelo)}", "activity")
        r = pd.Series(res["residuos"][modelo]).dropna()
        charts.mostrar(charts.histograma_residuos(res["residuos"][modelo], _nombre(modelo), titulo=None),
                       "fc_residuos", f"Media {fmt_num(r.mean(), 3)} y desviación {fmt_num(r.std(), 3)} Bs/lb. Residuos "
                       "centrados en cero y sin colas extremas respaldan los intervalos aproximados; una media distinta "
                       "de cero indicaría sesgo sistemático del modelo.")


def _acciones(res: dict, cfg: dict, descripcion: str, df_origen: pd.DataFrame) -> None:
    modelo = res["modelo"]
    contexto = {"Serie": descripcion, "Horizonte (meses)": cfg["horizonte"], "Objetivo": OBJETIVOS[cfg["objetivo"]],
                "Modelo": forecast.MODELOS_PRONOSTICO[modelo], "Sigma backtesting": round(res["sigma"], 4),
                "Origen de los datos": ", ".join(df_origen["origen_dato"].dropna().unique())}
    c1, c2 = st.columns(2)
    c1.download_button("Descargar resultados (Excel)", data=lambda: reports.pronostico_excel(res, contexto),
                       file_name="pronostico_precio_hoja_coca.xlsx", icon=":material/download:", on_click="ignore",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    if c2.button("Guardar modelo entrenado (joblib)", icon=":material/save:", width="stretch",
                 disabled=modelo in ("ultimo_valor", "estacional_ingenuo")):
        try:
            panel = res["panel"]
            from services.ml_lab import construir_caracteristicas, crear_pipeline

            feat = construir_caracteristicas(panel)
            columnas = forecast._columnas(feat)
            y = feat["y"] - feat["lag_1"] if cfg["objetivo"] == "diferencia" else feat["y"]
            pipe = crear_pipeline(modelo, columnas, [], None, cfg["objetivo"]).fit(feat[columnas], y)
            ruta = guardar_modelo(pipe, f"pronostico_{modelo}", {**contexto, "variables": columnas})
            st.success(f"Modelo guardado en models/{ruta.name}", icon=":material/check_circle:")
        except OSError as exc:
            st.error(f"No se pudo guardar el modelo: {exc}", icon=":material/error:")
    with st.expander("Metodología y limitaciones del pronóstico", icon=":material/menu_book:"):
        st.markdown(
            "- **Variables explicativas:** precio de los meses t−1, t−2, t−3 y t−12, media y desviación de los 3 meses "
            "previos y componentes seno/coseno del mes. No se usa información del mes que se estima (sin fuga de datos).\n"
            "- **Objetivo:** " + OBJETIVOS[cfg["objetivo"]].lower() + ". Con la variación mensual, los modelos de árboles "
            "pueden seguir tendencias que superan el rango histórico.\n"
            "- **Proyección recursiva:** cada mes estimado se usa como rezago del siguiente; el error se acumula con el "
            "horizonte.\n"
            "- **Intervalos:** desviación de los errores del backtesting × √h, con supuesto de normalidad. Son "
            "aproximados y no contemplan cambios estructurales (bloqueos, políticas, choques de oferta o demanda).\n"
            "- **Alcance:** estimación académica. No es una cotización oficial ni una recomendación comercial.")


def _resultados(res: dict, cfg: dict, descripcion: str, df_origen: pd.DataFrame) -> None:
    _kpis(res, cfg)
    c1, c2 = st.columns([2.25, 1], gap="medium")
    with c1:
        _grafico_principal(res, descripcion)
    with c2:
        _resumen(res, cfg)
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        _intervalos(res)
    with c2:
        _errores_modelos(res)
    c1, c2 = st.columns([1.1, 1], gap="medium")
    with c1:
        _ranking(res)
    with c2:
        _precision(res)
    _valores_y_residuos(res)
    _acciones(res, cfg, descripcion, df_origen)


def render() -> None:
    encabezado_pagina("Predicción de precios de la hoja de coca", "Pronóstico académico del precio medio mensual por "
                      "libra con validación temporal y comparación frente a modelos de referencia.", "trending_up")
    estado = state.coca()
    if not estado:
        st.info("No hay un dataset activo.", icon=":material/info:")
        return
    df = estado["proc"]
    banner("Las estimaciones se calculan con el dataset activo. Son proyecciones académicas basadas en patrones "
           "históricos y no constituyen cotizaciones oficiales de ADEPCOCA.", "edu", "Estimación académica",
           "trending_up")
    cfg, enviado = _formulario(df)
    guardado = st.session_state.get("pronostico")
    # La primera visita calcula el pronóstico con la configuración por defecto (resultado en caché).
    if cfg is not None and (enviado or guardado is None):
        sub, descripcion = _filtrar(df, cfg)
        panel = forecast.serie_objetivo(sub)
        if panel.empty:
            st.warning("La selección no tiene registros válidos.", icon=":material/warning:")
            return
        with st.spinner("Entrenando modelos y ejecutando el backtesting…"):
            res = state.pronostico_cache(panel, tuple(cfg["modelos"]), cfg["horizonte"], cfg["objetivo"],
                                         cfg["manual"])
        if not res["ok"]:
            st.warning(res["mensaje"], icon=":material/warning:")
            st.session_state["pronostico"] = None
            return
        res["panel"] = panel
        st.session_state["pronostico"] = {"resultado": res, "cfg": cfg, "descripcion": descripcion}
        guardado = st.session_state["pronostico"]
    if not guardado:
        interpretacion("Configure la serie y los modelos, y presione «Generar pronóstico». El sistema compara los "
                       "modelos con un backtesting temporal y proyecta el horizonte elegido con el de menor error.",
                       "Cómo usar este módulo")
        return
    _resultados(guardado["resultado"], guardado["cfg"], guardado["descripcion"], df)


render()
