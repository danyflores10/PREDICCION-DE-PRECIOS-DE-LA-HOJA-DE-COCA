"""Módulo 6 · Análisis climático: relación histórica entre clima y precio (como hipótesis)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.kpi import KPI, tarjetas_kpi
from components.layout import banner, encabezado_pagina, interpretacion, seccion, sin_datos
from components.tables import tabla_formateada
from services import state, stats_service
from services.climate import (
    LIMITACIONES_CORRELACION,
    NIVELES_UNION,
    VARIABLES_CLIMA,
    ErrorClima,
    anomalias,
    correlacion_rezagos,
    evaluar_hipotesis_frio,
    tabla_correlaciones,
    tabla_equivalencias,
    unir_precio_clima,
)
from services.column_mapper import CAMPOS_CLIMA, NO_DISPONIBLE, detectar_mapeo, validar_mapeo
from services.data_loader import EXTENSIONES_ADMITIDAS, ErrorLectura
from utils.config import COLOR_AZUL_KPI, COLOR_PROVINCIA, MESES_CORTOS, SERIES
from utils.formatters import fmt_int, fmt_num, fmt_periodo


def _importar() -> None:
    with st.expander("Importar un dataset meteorológico propio (por ejemplo, registros del SENAMHI)",
                     icon=":material/upload_file:"):
        archivo = st.file_uploader("Archivo CSV o Excel con datos meteorológicos",
                                   type=[e.strip(".") for e in EXTENSIONES_ADMITIDAS], key="carga_clima")
        if archivo is None:
            if not (st.session_state.get("clima") or {}).get("meta", {}).get("es_demo", True):
                if st.button("Restaurar clima de referencia", icon=":material/restart_alt:"):
                    state.cargar_demo_clima()
                    st.rerun()
            return
        try:
            df_raw, info = state.leer_archivo_cache(archivo.name, archivo.getvalue())
        except ErrorLectura as exc:
            st.error(f"No se pudo leer el archivo: {exc}", icon=":material/error:")
            return
        st.dataframe(df_raw.head(8), hide_index=True, width="stretch")
        columnas = list(df_raw.columns)
        sugerido = detectar_mapeo(columnas, CAMPOS_CLIMA)
        with st.form("form_clima"):
            opciones = [NO_DISPONIBLE] + columnas
            mapeo = {}
            cols = st.columns(3)
            for i, (campo, meta) in enumerate(CAMPOS_CLIMA.items()):
                valor = sugerido.get(campo)
                sel = cols[i % 3].selectbox(meta["etiqueta"], opciones,
                                            index=opciones.index(valor) if valor in opciones else 0, key=f"mapc_{campo}")
                mapeo[campo] = None if sel == NO_DISPONIBLE else sel
            enviado = st.form_submit_button("Procesar dataset climático", type="primary", icon=":material/play_arrow:")
        if enviado:
            errores = validar_mapeo(mapeo, columnas, "clima")
            if errores:
                for err in errores:
                    st.error(err, icon=":material/error:")
                return
            try:
                state.activar_clima(df_raw, mapeo, archivo.name)
            except ErrorClima as exc:
                st.error(str(exc), icon=":material/error:")
                return
            st.rerun()


def _resumen_clima(clima: dict) -> None:
    mensual, rep = clima["mensual"], clima["reporte"]
    tarjetas_kpi([
        KPI("Estaciones", fmt_int(len(rep["estaciones"])), ", ".join(rep["estaciones"][:6]), "map_pin", COLOR_AZUL_KPI),
        KPI("Periodo", f"{rep['periodo_inicio']:%m/%Y} – {rep['periodo_fin']:%m/%Y}",
            f"Frecuencia original: {rep['frecuencia_detectada'].lower()}", "calendar", SERIES[4]),
        KPI("Observaciones mensuales", fmt_int(len(mensual)), f"De {fmt_int(rep['registros_originales'])} registros "
            "originales", "database", SERIES[0]),
        KPI("Variables", fmt_int(len(rep["variables"])), ", ".join(VARIABLES_CLIMA[v].split(" (")[0] for v in rep["variables"]),
            "thermometer", SERIES[2]),
    ])
    variables = rep["variables"]
    climatologia = mensual.groupby("mes")[variables].mean().reindex(range(1, 13)).reset_index()
    climatologia["mes_corto"] = MESES_CORTOS
    c1, c2 = st.columns(2)
    with c1, st.container(border=True):
        temps = [v for v in ["temp_min", "temp_prom", "temp_max"] if v in variables]
        if temps:
            largo = climatologia.melt(id_vars=["mes", "mes_corto"], value_vars=temps, var_name="variable", value_name="valor")
            largo["variable"] = largo["variable"].map(lambda v: VARIABLES_CLIMA[v].split(" (")[0])
            orden = [VARIABLES_CLIMA[v].split(" (")[0] for v in temps]
            colores = dict(zip(orden, [SERIES[1], SERIES[0], SERIES[5]][:len(orden)]))
            fig = charts.lineas_por_grupo(largo, "mes_corto", "valor", "variable", "Climatología: temperatura mensual",
                                          "Mes", "Temperatura (°C)", colores=colores, orden=orden,
                                          subtitulo="Promedio de todas las estaciones y años", ordenar=False)
            fig.update_xaxes(type="category", categoryorder="array", categoryarray=MESES_CORTOS)
            charts.mostrar(fig, "clima_temp", "Las temperaturas más bajas se concentran a mitad de año (invierno "
                           "austral). Este ciclo se repite cada año, igual que el ciclo del precio: por eso ambas series "
                           "pueden parecer relacionadas sin que una cause a la otra.")
    with c2, st.container(border=True):
        if "precipitacion" in variables:
            fig = charts.barras(climatologia, "mes_corto", "precipitacion", "Climatología: precipitación mensual", "Mes",
                                "Precipitación (mm)", unidad="mm", color=SERIES[1],
                                subtitulo="Promedio de todas las estaciones y años")
            charts.mostrar(fig, "clima_lluvia", "La época lluviosa (noviembre a marzo) concentra la mayor parte de la "
                           "precipitación anual; los meses de mayo a agosto son los más secos.")
    if any(rep["faltantes"].values()):
        st.caption("Valores faltantes en el clima mensual: " + ", ".join(f"{k}: {v}" for k, v in rep["faltantes"].items())
                   + ". No se rellenan; las correlaciones usan solo pares completos.")


def _analisis(clima: dict, precios: pd.DataFrame) -> None:
    seccion("Unión de datasets por periodo y ubicación", None, "workflow")
    c1, c2 = st.columns([1.2, 1])
    nivel = c1.radio("Nivel de unión", list(NIVELES_UNION), format_func=NIVELES_UNION.get, index=1, key="clima_nivel")
    with c2:
        with st.popover("Tabla de equivalencias regional → estación", icon=":material/table_view:"):
            st.dataframe(tabla_equivalencias(clima["mensual"]), hide_index=True, width="stretch", height=420)
            st.caption("Asignación aproximada y configurable (utils/config.py · ESTACION_POR_REGIONAL).")
    try:
        unido, info = unir_precio_clima(precios, clima["mensual"], nivel)
    except ErrorClima as exc:
        st.warning(str(exc), icon=":material/warning:")
        return
    variables = info["variables"]
    grupo = info["grupo"]
    tarjetas_kpi([
        KPI("Periodos unidos", fmt_int(info["meses"]), f"{fmt_periodo(unido['periodo'].min())} – "
            f"{fmt_periodo(unido['periodo'].max())}", "calendar", COLOR_AZUL_KPI),
        KPI("Observaciones", fmt_int(info["filas"]), "Pares precio–clima (mes × ubicación)", "database", SERIES[0]),
        KPI("Nivel", {"regional": "Regional", "provincia": "Provincia", "general": "General"}[nivel],
            "Ubicaciones compatibles", "map_pin", SERIES[4]),
    ])
    pestanas = st.tabs([":material/table_chart: Correlaciones", ":material/grid_on: Matriz",
                        ":material/scatter_plot: Dispersión", ":material/history: Rezagos",
                        ":material/science: Hipótesis y limitaciones"])
    crudas = tabla_correlaciones(unido, variables, grupo, usar_anomalias=False)
    anom = tabla_correlaciones(unido, variables, grupo, usar_anomalias=True)
    formatos = {"Pearson r": "%.3f", "p (Pearson)": "%.4f", "Spearman ρ": "%.3f", "p (Spearman)": "%.4f"}
    with pestanas[0]:
        seccion("Datos originales", "Incluyen tendencia y ciclo anual comunes", "table")
        tabla_formateada(crudas.drop(columns="variable"), formatos, clave="clima_corr_crudas")
        seccion("Anomalías (sin tendencia ni estacionalidad)", "Se resta el nivel de cada año y el promedio de cada mes",
                "filter")
        tabla_formateada(anom.drop(columns="variable"), formatos, clave="clima_corr_anom")
        fuerte = crudas.iloc[crudas["Spearman ρ"].abs().idxmax()] if crudas["Spearman ρ"].notna().any() else None
        if fuerte is not None:
            fila_anom = anom.set_index("variable").loc[fuerte["variable"]]
            interpretacion(
                f"En datos originales, la mayor asociación es con «{fuerte['Variable']}» (ρ = "
                f"{fmt_num(fuerte['Spearman ρ'], 3)}, {fuerte['Magnitud']}). Al eliminar tendencia y estacionalidad, "
                f"ρ = {fmt_num(fila_anom['Spearman ρ'], 3)} ({fila_anom['Magnitud']}). Si la asociación se reduce, la "
                "relación original se explica principalmente por patrones temporales compartidos.")
    with pestanas[1]:
        metodo = st.segmented_control("Coeficiente", ["Spearman", "Pearson"], default="Spearman", key="clima_metodo") \
            or "Spearman"
        usar_anom = st.toggle("Usar anomalías (sin tendencia ni estacionalidad)", value=False, key="clima_anom_mat")
        base = anomalias(unido, ["precio_medio"] + variables, grupo) if usar_anom else unido
        etiquetas = {"precio_medio": "Precio medio (Bs/lb)", **{v: VARIABLES_CLIMA[v] for v in variables}}
        matriz = stats_service.matriz_correlacion(base, ["precio_medio"] + variables, metodo.lower())
        with st.container(border=True):
            charts.mostrar(charts.matriz_correlacion(matriz, f"Matriz de correlación precio–clima ({metodo})", metodo,
                                                     etiquetas, altura=480), f"clima_matriz_{metodo}_{usar_anom}",
                           "Las correlaciones altas entre variables climáticas (por ejemplo, temperatura media y "
                           "mínima) indican redundancia; conviene no interpretarlas como efectos independientes.")
    with pestanas[2]:
        var = st.selectbox("Variable climática", variables, format_func=VARIABLES_CLIMA.get, key="clima_var",
                           index=variables.index("temp_min") if "temp_min" in variables else 0)
        usar_anom_d = st.toggle("Mostrar anomalías", value=False, key="clima_anom_disp")
        base = anomalias(unido, ["precio_medio", var], grupo) if usar_anom_d else unido
        color_col = "provincia" if grupo == "provincia" else None
        etiqueta_x = VARIABLES_CLIMA[var] + (" — anomalía" if usar_anom_d else "")
        etiqueta_y = "Precio medio (Bs/lb)" + (" — anomalía" if usar_anom_d else "")
        with st.container(border=True):
            fig, ajuste = charts.dispersion(base, var, "precio_medio", f"Precio medio vs {VARIABLES_CLIMA[var].split(' (')[0].lower()}",
                                            etiqueta_x, etiqueta_y, color_col, COLOR_PROVINCIA if color_col else None)
            res = stats_service.correlacion(base[var], base["precio_medio"], "spearman")
            texto = stats_service.interpretar_correlacion(res["r"], res["p"], res["n"], VARIABLES_CLIMA[var],
                                                          "precio medio", "Spearman")
            charts.mostrar(fig, f"clima_disp_{var}_{usar_anom_d}", texto)
    with pestanas[3]:
        var_r = st.selectbox("Variable climática", variables, format_func=VARIABLES_CLIMA.get, key="clima_var_rez",
                             index=variables.index("precipitacion") if "precipitacion" in variables else 0)
        rez = correlacion_rezagos(unido, var_r, grupo, 3)
        rez["Rezago"] = rez["Rezago (meses)"].map(lambda k: "Mismo mes" if k == 0 else f"{k} mes(es) antes")
        with st.container(border=True):
            fig = charts.barras(rez, "Rezago", "Coeficiente", f"Correlación de Spearman con rezago — {VARIABLES_CLIMA[var_r]}",
                                "Rezago del clima respecto al precio", "Coeficiente ρ", formato=",.3f", color=SERIES[3],
                                subtitulo="Precio del mes t frente al clima de los meses t, t−1, t−2 y t−3",
                                hover_extra="<br>p = %{customdata:.4f}")
            fig.update_traces(customdata=rez["p"])
            fig.add_hline(y=0, line_width=1, line_color=charts.EJE)
            charts.mostrar(fig, f"clima_rezagos_{var_r}", "Un coeficiente que cambia de forma gradual con el rezago "
                           "suele reflejar el ciclo estacional compartido. Solo se emparejan meses realmente consecutivos.")
    with pestanas[4]:
        hip = evaluar_hipotesis_frio(crudas, anom)
        seccion("Hipótesis: «las temperaturas bajas se asocian con precios más altos»", None, "science")
        if hip["aplica"]:
            st.markdown(hip["texto"])
        else:
            st.info(hip["texto"], icon=":material/info:")
        seccion("Limitaciones de la correlación", None, "alert")
        st.markdown("\n".join(f"- {t}" for t in LIMITACIONES_CORRELACION))


def render() -> None:
    encabezado_pagina("Análisis climático", "Relación histórica entre precio y variables meteorológicas evaluada como "
                      "hipótesis científica mediante correlaciones de Pearson y Spearman.", "cloud_rain")
    estado = state.coca()
    if not estado:
        sin_datos("No hay un dataset de precios activo.")
        return
    if st.session_state.get("clima") is None:
        with st.spinner("Cargando el dataset climático de referencia…"):
            state.cargar_demo_clima()
    clima = st.session_state.get("clima")
    _importar()
    if not clima:
        sin_datos("No hay un dataset climático activo. Importe uno para continuar.")
        return
    if clima["meta"]["es_demo"]:
        banner("Dataset climático de referencia con seis estaciones de los Yungas. Para conclusiones definitivas, "
               "contraste los resultados con registros meteorológicos oficiales (por ejemplo, del SENAMHI).", "edu",
               "Clima de referencia", "cloud_rain")
    st.caption(f"Dataset climático: {clima['meta']['nombre']} · cargado {clima['meta']['fecha_carga']:%d/%m/%Y %H:%M}")
    _resumen_clima(clima)
    precios = estado["proc"].loc[estado["proc"]["es_valido"]]
    _analisis(clima, precios)


render()
