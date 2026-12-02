"""Módulo 5 · Análisis temporal y estacional."""
from __future__ import annotations

import streamlit as st

from components import charts
from components.filters import barra_filtros
from components.kpi import KPI, tarjetas_kpi
from components.layout import aviso_origen, encabezado_pagina, interpretacion, seccion, sin_datos
from components.tables import tabla_formateada
from services import state, stats_service, temporal
from utils.config import COLOR_AZUL_KPI, COLOR_ESTACION, ESTACIONES, SERIES
from utils.formatters import fmt_int, fmt_num, fmt_periodo


def _kpis(mensual, anual, suficiencia, desc) -> None:
    items = [
        KPI("Meses con datos", fmt_int(suficiencia["con_datos"]), f"{fmt_int(suficiencia['huecos'])} meses sin "
            "observaciones en el rango", "calendar", COLOR_AZUL_KPI),
    ]
    validos = mensual.dropna(subset=["valor"])
    if not validos.empty:
        items.append(KPI("Primer y último periodo", f"{validos['periodo'].min():%m/%Y} – {validos['periodo'].max():%m/%Y}",
                         fmt_periodo(validos["periodo"].max()), "clock", SERIES[4]))
    if len(anual) >= 2:
        completos = anual[anual["completo"]] if anual["completo"].sum() >= 2 else anual
        ini, fin = completos.iloc[0], completos.iloc[-1]
        anios = fin["anio"] - ini["anio"]
        tcac = ((fin["media"] / ini["media"]) ** (1 / anios) - 1) * 100 if anios > 0 else float("nan")
        items.append(KPI("Crecimiento anual compuesto", fmt_num(tcac, 2), f"{int(ini['anio'])} a {int(fin['anio'])} "
                         "(años completos)", "trending_up", SERIES[0], "%"))
    if desc and desc.get("ok"):
        idx = desc["indices"]
        alto = idx.loc[idx["indice"].idxmax(), "mes_nombre"]
        bajo = idx.loc[idx["indice"].idxmin(), "mes_nombre"]
        items.append(KPI("Estacionalidad", f"{alto} / {bajo}", "Mes con mayor / menor componente estacional", "sun",
                         SERIES[2]))
        items.append(KPI("Fuerza estacional", fmt_num(desc["fuerza_estacional"], 2), "0 = nula · 1 = muy marcada "
                         f"· tendencia {fmt_num(desc['fuerza_tendencia'], 2)}", "activity", SERIES[3]))
    tarjetas_kpi(items)


def render() -> None:
    encabezado_pagina("Análisis temporal y estacional", "Evolución anual, distribución mensual, estaciones del año, "
                      "variaciones, medias móviles, mapa de calor y descomposición de la serie.", "calendar")
    estado = state.coca()
    if not estado:
        sin_datos("No hay un dataset activo.")
        return
    aviso_origen(estado["proc"])
    df, filtros_txt = barra_filtros(estado["proc"], "temp")
    validos = df.loc[df["es_valido"]] if df is not None else df
    if validos is None or validos.empty:
        sin_datos()
        return
    gran = temporal.resumen_granularidad(validos)
    if gran["mensaje"]:
        st.warning(gran["mensaje"], icon=":material/warning:")
    mensual = temporal.serie_mensual(validos)
    anual = temporal.serie_anual(validos)
    suficiencia = temporal.evaluar_suficiencia(mensual)
    desc_auto = temporal.descomponer(mensual, "multiplicativo", "stl") if suficiencia["suficiente"] else None
    _kpis(mensual, anual, suficiencia, desc_auto)
    subt = f"Filtros: {filtros_txt}" if filtros_txt else None

    pestanas = st.tabs([":material/bar_chart: Evolución anual", ":material/date_range: Distribución mensual",
                        ":material/wb_sunny: Estaciones del año", ":material/swap_vert: Variaciones",
                        ":material/timeline: Medias móviles", ":material/grid_on: Mapa de calor",
                        ":material/stacked_line_chart: Descomposición"])
    with pestanas[0]:
        if anual.empty:
            sin_datos("No hay registros diarios o mensuales para construir la serie anual.")
        else:
            a = anual.assign(anio_txt=anual["anio"].astype(str))
            opacidad = a["completo"].map({True: 1.0, False: 0.45})
            c1, c2 = st.columns([1.3, 1])
            with c1, st.container(border=True):
                fig = charts.barras(a, "anio_txt", "media", "Evolución histórica anual del precio medio", "Año",
                                    "Precio medio (Bs/lb)", unidad="Bs/lb", subtitulo="Barras tenues: años con menos de "
                                    "12 meses observados", opacidad=opacidad,
                                    hover_extra="<br>Meses con datos: %{customdata}")
                fig.update_traces(customdata=a["meses_con_datos"])
                charts.mostrar(fig, "temp_anual", temporal.interpretar_tendencia(anual))
            with c2, st.container(border=True):
                fig = charts.variaciones(a.dropna(subset=["var_pct"]), "var_pct", "Variación porcentual interanual",
                                         "Año", fechas=False, columna_x="anio_txt")
                charts.mostrar(fig, "temp_var_anual", "Variación del precio medio de cada año respecto al anterior. "
                               "Las variaciones de años incompletos deben leerse con cautela.")
            tabla_formateada(anual.rename(columns={"anio": "Año", "registros": "Registros", "meses_con_datos": "Meses",
                                                   "media": "Media", "mediana": "Mediana", "desviacion": "Desv. estándar",
                                                   "minimo": "Mínimo", "maximo": "Máximo", "var_pct": "Var. %",
                                                   "completo": "Año completo"}),
                             {c: "%.2f" for c in ["Media", "Mediana", "Desv. estándar", "Mínimo", "Máximo", "Var. %"]},
                             clave="temp_tabla_anual")
        anuales = temporal.serie_anual_registros_anuales(validos)
        if not anuales.empty:
            seccion("Registros originalmente anuales", "Se muestran por separado; no se mezclan con los mensuales", "alert")
            tabla_formateada(anuales, {"media": "%.2f", "minimo": "%.2f", "maximo": "%.2f"}, clave="temp_anuales")
    with pestanas[1]:
        por_mes = temporal.conteo_por_mes(validos)
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            fig = charts.barras(por_mes, "mes_corto", "registros", "Distribución de observaciones por mes", "Mes",
                                "Registros", formato=",.0f", unidad="registros", subtitulo=subt)
            maximo, minimo = por_mes.loc[por_mes["registros"].idxmax()], por_mes.loc[por_mes["registros"].idxmin()]
            charts.mostrar(fig, "temp_obs_mes", f"{maximo['mes_nombre']} concentra más observaciones "
                           f"({fmt_int(maximo['registros'])}) y {minimo['mes_nombre']} menos ({fmt_int(minimo['registros'])}). "
                           "Una cobertura similar entre meses permite comparar promedios mensuales sin sesgo de volumen.")
        with c2, st.container(border=True):
            fig = charts.barras(por_mes.dropna(subset=["media"]), "mes_corto", "media", "Precio medio por mes calendario",
                                "Mes", "Precio medio (Bs/lb)", unidad="Bs/lb", subtitulo="Promedio de todos los años")
            if por_mes["media"].notna().any():
                alto = por_mes.loc[por_mes["media"].idxmax()]
                bajo = por_mes.loc[por_mes["media"].idxmin()]
                texto = (f"El promedio histórico es mayor en {alto['mes_nombre']} ({fmt_num(alto['media'], 2)} Bs/lb) y menor "
                         f"en {bajo['mes_nombre']} ({fmt_num(bajo['media'], 2)} Bs/lb). Este promedio mezcla años con "
                         "niveles distintos; la descomposición separa mejor la estacionalidad de la tendencia.")
            else:
                texto = None
            charts.mostrar(fig, "temp_media_mes", texto)
    with pestanas[2]:
        est = temporal.comparacion_estaciones(validos)
        if est.empty:
            sin_datos("No hay datos con mes para comparar estaciones.")
        else:
            sub = temporal.datos_subanuales(validos)
            c1, c2 = st.columns(2)
            with c1, st.container(border=True):
                fig = charts.caja(sub, "estacion", "precio_bs_lb", "Precio por estación del año", "Estación",
                                  "Precio (Bs/lb)", orden=[e for e in ESTACIONES if e in est["estacion"].tolist()],
                                  colores=COLOR_ESTACION, subtitulo="Hemisferio sur: verano dic–feb, otoño mar–may, "
                                  "invierno jun–ago, primavera sep–nov")
                charts.mostrar(fig, "temp_est_box", stats_service.prueba_kruskal(sub, "estacion")["mensaje"],
                               "Prueba de Kruskal-Wallis")
            with c2, st.container(border=True):
                por_anio = temporal.estaciones_por_anio(validos)
                fig = charts.lineas_por_grupo(por_anio, "anio", "precio_bs_lb", "estacion",
                                              "Comparación histórica entre estaciones", "Año", "Precio medio (Bs/lb)",
                                              colores=COLOR_ESTACION, orden=ESTACIONES)
                charts.mostrar(fig, "temp_est_lineas", stats_service.interpretar_grupos(est, "estacion"))
            tabla_formateada(est, {c: "%.2f" for c in ["media", "mediana", "desviacion", "minimo", "maximo"]},
                             clave="temp_tabla_est")
    with pestanas[3]:
        var = temporal.variaciones(mensual)
        tipo = st.segmented_control("Tipo de variación", ["Interanual (12 meses)", "Mensual (mes anterior)"],
                                    default="Interanual (12 meses)", key="temp_tipo_var") or "Interanual (12 meses)"
        columna = "var_interanual_pct" if tipo.startswith("Interanual") else "var_mensual_pct"
        with st.container(border=True):
            fig = charts.variaciones(var, columna, f"Variación porcentual {tipo.lower()} del precio medio")
            serie_var = var[columna].dropna()
            texto = None
            if not serie_var.empty:
                texto = (f"Variación media {fmt_num(serie_var.mean(), 2)} %, máxima {fmt_num(serie_var.max(), 2)} % y mínima "
                         f"{fmt_num(serie_var.min(), 2)} %. Proporción de periodos con aumento: "
                         f"{fmt_num((serie_var > 0).mean() * 100, 1)} %. Solo se calculan variaciones entre meses con datos.")
            charts.mostrar(fig, f"temp_var_{columna}", texto)
    with pestanas[4]:
        ventanas = st.multiselect("Ventanas (meses)", [3, 6, 12, 24], default=[3, 12], key="temp_ventanas",
                                  placeholder="Seleccione ventanas")
        mm = temporal.medias_moviles(mensual, tuple(ventanas) or (12,))
        with st.container(border=True):
            charts.mostrar(charts.medias_moviles(mm, ventanas or [12]), "temp_mm",
                           "Las medias móviles son descriptivas: resumen el pasado para mostrar la tendencia, pero no "
                           "son pronósticos. Ventanas largas suavizan más y reaccionan con más retraso.")
    with pestanas[5]:
        pivot = temporal.pivot_anio_mes(validos)
        with st.container(border=True):
            fig = charts.mapa_calor(pivot, "Mapa de calor del precio medio por año y mes")
            texto = None
            if not pivot.empty:
                celda = pivot.stack().idxmax()
                texto = (f"El precio medio mensual más alto de la selección se registró en {celda[1]:02d}/{celda[0]} "
                         f"({fmt_num(pivot.stack().max(), 2)} Bs/lb). Lectura vertical: evolución entre años; lectura "
                         "horizontal: patrón dentro del año.")
            charts.mostrar(fig, "temp_heatmap", texto)
    with pestanas[6]:
        interpretacion(suficiencia["mensaje"], "Suficiencia de la serie")
        c1, c2, c3 = st.columns(3)
        modelo = c1.segmented_control("Modelo", ["multiplicativo", "aditivo"], default="multiplicativo",
                                      format_func=str.capitalize, key="temp_modelo") or "multiplicativo"
        metodo = c2.segmented_control("Método", ["stl", "clasica"], default="stl", key="temp_metodo",
                                      format_func=lambda m: "STL robusto" if m == "stl" else "Clásico") or "stl"
        interpolar = c3.toggle("Interpolar meses faltantes (solo para este cálculo)", value=False, key="temp_interp",
                               disabled=suficiencia["huecos"] == 0)
        resultado = temporal.descomponer(mensual, modelo, metodo, interpolar)
        if not resultado["ok"]:
            st.warning(resultado["mensaje"], icon=":material/warning:")
        else:
            if resultado["nota"]:
                st.info(resultado["nota"], icon=":material/info:")
            with st.container(border=True):
                charts.mostrar(charts.descomposicion(resultado["componentes"], resultado["multiplicativo"]), "temp_desc")
            idx = resultado["indices"]
            columna = "indice_pct" if resultado["multiplicativo"] else "indice"
            with st.container(border=True):
                fig = charts.variaciones(idx.rename(columns={columna: "_v"}), "_v", "Índice estacional por mes",
                                         "Mes", fechas=False, columna_x="mes_corto")
                if fig is not None:
                    fig.update_yaxes(title_text="% sobre la tendencia" if resultado["multiplicativo"] else "Bs/lb")
                    fig.update_traces(hovertemplate="<b>%{customdata}</b><br>Efecto estacional: %{y:+,.2f}"
                                      + (" %" if resultado["multiplicativo"] else " Bs/lb") + "<extra></extra>")
                charts.mostrar(fig, "temp_indices", temporal.interpretar_estacionalidad(idx, resultado["multiplicativo"])
                               + f" Fuerza de la tendencia: {fmt_num(resultado['fuerza_tendencia'], 2)}; fuerza "
                                 f"estacional: {fmt_num(resultado['fuerza_estacional'], 2)} (método {resultado['metodo']}).")


render()
