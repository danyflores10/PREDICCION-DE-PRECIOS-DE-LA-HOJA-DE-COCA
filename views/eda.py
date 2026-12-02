"""Módulo 4 · Análisis exploratorio de datos (EDA)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.filters import barra_filtros
from components.kpi import KPI, tarjetas_kpi
from components.layout import aviso_origen, encabezado_pagina, interpretacion, seccion, sin_datos
from components.tables import tabla_formateada
from services import state, stats_service, temporal
from services.etl import calidades_presentes
from utils.config import (
    COLOR_AZUL_KPI,
    COLOR_CALIDAD,
    COLOR_ESTACION,
    COLOR_PROVINCIA,
    ESTACIONES,
    PROVINCIAS,
    SERIES,
)
from utils.formatters import fmt_int, fmt_num

VARIABLES = {
    "precio_bs_lb": ("Precio", "Bs/lb", "del precio"),
    "cantidad_lb": ("Cantidad", "lb", "de la cantidad comercializada"),
    "monto_bs": ("Monto total", "Bs", "del monto total"),
}
GRUPOS = {
    "regional": "Regional", "provincia": "Provincia", "calidad": "Calidad", "estacion": "Estación del año",
    "epoca": "Época (lluviosa / seca)", "anio": "Año",
}


def _orden_y_colores(df: pd.DataFrame, grupo: str, var: str = "precio_bs_lb") -> tuple[list, dict | str]:
    if grupo == "calidad":
        return calidades_presentes(df), COLOR_CALIDAD
    if grupo == "provincia":
        return [p for p in PROVINCIAS if p in df["provincia"].unique()], COLOR_PROVINCIA
    if grupo == "estacion":
        return [e for e in ESTACIONES if e in df["estacion"].unique()], COLOR_ESTACION
    if grupo == "epoca":
        return [e for e in ["Lluviosa", "Seca"] if e in df["epoca"].unique()], {"Lluviosa": SERIES[1], "Seca": SERIES[2]}
    if grupo == "anio":
        return sorted(df["anio_txt"].dropna().unique()), SERIES[0]
    orden = df.groupby(grupo)[var].median().sort_values(ascending=False).index.tolist()
    return orden, SERIES[0]


def _descriptiva(validos: pd.DataFrame, var: str) -> None:
    nombre, unidad, articulo = VARIABLES[var]
    desc = stats_service.estadistica_descriptiva(validos[var])
    if desc.get("n", 0) == 0:
        sin_datos("La variable seleccionada no tiene datos.")
        return
    tarjetas_kpi([
        KPI("Media", fmt_num(desc["media"], 2), f"Error estándar {fmt_num(desc['error_estandar'], 3)}", "sigma",
            SERIES[0], unidad),
        KPI("Mediana", fmt_num(desc["mediana"], 2), f"Q1 {fmt_num(desc['q1'], 2)} · Q3 {fmt_num(desc['q3'], 2)}",
            "target", SERIES[1], unidad),
        KPI("Moda", fmt_num(desc["moda"], 2), f"Se repite {fmt_int(desc['frecuencia_moda'])} veces", "hash", SERIES[4],
            unidad),
        KPI("Desviación estándar", fmt_num(desc["desviacion"], 2), f"Varianza {fmt_num(desc['varianza'], 2)} · "
            f"CV {fmt_num(desc['cv'], 1)} %", "activity", SERIES[2], unidad),
        KPI("Rango", f"{fmt_num(desc['minimo'], 2)} – {fmt_num(desc['maximo'], 2)}", f"IQR {fmt_num(desc['iqr'], 2)}",
            "sliders", COLOR_AZUL_KPI, unidad),
    ])
    c1, c2 = st.columns([1.3, 1])
    with c1:
        seccion("Medidas de tendencia central, dispersión y forma", f"n = {fmt_int(desc['n'])}", "sigma")
        st.dataframe(stats_service.tabla_descriptiva(validos, [var]), hide_index=True, width="stretch", height=560)
    with c2:
        seccion("Percentiles", None, "percent")
        perc = stats_service.percentiles(validos[var])
        perc["Valor"] = perc["Valor"].map(lambda v: f"{fmt_num(v, 2)} {unidad}")
        st.dataframe(perc, hide_index=True, width="stretch")
        normalidad = stats_service.prueba_normalidad(validos[var])
        interpretacion(normalidad["mensaje"], "Prueba de normalidad")
    interpretacion(stats_service.interpretar_distribucion(desc, articulo, unidad))
    st.caption("Moda: con variables continuas el valor exacto más frecuente puede ser poco representativo; la clase "
               "modal de la tabla de frecuencias (pestaña «Distribución») es una referencia complementaria.")


def _distribucion(validos: pd.DataFrame, var: str, subt: str) -> None:
    nombre, unidad, articulo = VARIABLES[var]
    desc = stats_service.estadistica_descriptiva(validos[var])
    c1, c2 = st.columns([1.4, 1])
    with c1, st.container(border=True):
        charts.mostrar(charts.histograma(validos[var], f"Histograma {articulo}", f"{nombre} ({unidad})", unidad),
                       f"eda_hist_{var}", stats_service.interpretar_distribucion(desc, articulo, unidad))
    with c2, st.container(border=True):
        fig = charts.caja(validos.assign(_todo="Todos los registros"), "_todo", var, f"Diagrama de caja {articulo}",
                          "", f"{nombre} ({unidad})", unidad, altura=420)
        n_atip = int(validos["es_atipico"].sum()) if var == "precio_bs_lb" else None
        texto = (f"La caja abarca el 50 % central ({fmt_num(desc['q1'], 2)} a {fmt_num(desc['q3'], 2)} {unidad}). "
                 + (f"{fmt_int(n_atip)} precios fueron marcados como atípicos por año en el ETL; los puntos del "
                    "gráfico usan el IQR del periodo filtrado." if n_atip is not None else ""))
        charts.mostrar(fig, f"eda_box_{var}", texto)
    seccion("Distribución de frecuencias", "Clases según la regla de Sturges", "table")
    frec = stats_service.tabla_frecuencias(validos[var])
    if not frec.empty:
        modal = frec.loc[frec["fi"].idxmax()]
        tabla_formateada(frec, {"Marca de clase": "%.2f", "hi (%)": "%.2f", "Hi (%)": "%.2f"}, clave=f"eda_frec_{var}")
        interpretacion(f"La clase modal es {modal['Intervalo']} {unidad}, con {fmt_int(modal['fi'])} registros "
                       f"({fmt_num(modal['hi (%)'], 1)} %). fi: frecuencia absoluta; hi: relativa; Fi y Hi: acumuladas.")


def _grupos(validos: pd.DataFrame, var: str) -> None:
    nombre, unidad, articulo = VARIABLES[var]
    grupo = st.segmented_control("Comparar por", list(GRUPOS), format_func=GRUPOS.get, default="calidad",
                                 key="eda_grupo") or "calidad"
    datos = validos.assign(anio_txt=validos["anio"].astype("Int64").astype(str))
    col_grupo = "anio_txt" if grupo == "anio" else grupo
    orden, colores = _orden_y_colores(datos, grupo, var)
    tabla = stats_service.estadisticas_por_grupo(datos, col_grupo, var)
    if tabla.empty:
        sin_datos("No hay datos para esta agrupación.")
        return
    horizontal = grupo == "regional"
    c1, c2 = st.columns([1.3, 1])
    with c1, st.container(border=True):
        fig = charts.caja(datos, col_grupo, var, f"{nombre} por {GRUPOS[grupo].lower()}", GRUPOS[grupo],
                          f"{nombre} ({unidad})", unidad, orden=orden, colores=colores, horizontal=horizontal,
                          altura=max(420, 28 * len(orden) + 120) if horizontal else 440)
        prueba = stats_service.prueba_kruskal(datos, col_grupo, var)
        charts.mostrar(fig, f"eda_grupo_box_{grupo}_{var}", prueba["mensaje"], "Prueba de Kruskal-Wallis")
    with c2, st.container(border=True):
        tabla_ord = tabla.set_index(col_grupo).reindex(orden).reset_index() if orden else tabla
        fig = charts.barras(tabla_ord, "media", col_grupo, f"Media {articulo} por {GRUPOS[grupo].lower()}",
                            f"Media ({unidad})", "", unidad=unidad, horizontal=True,
                            altura=max(420, 28 * len(orden) + 120) if horizontal else 440,
                            hover_extra="<br>Registros: %{customdata:,}")
        fig.update_traces(customdata=tabla_ord["registros"])
        charts.mostrar(fig, f"eda_grupo_bar_{grupo}_{var}", stats_service.interpretar_grupos(
            tabla.rename(columns={col_grupo: grupo}), grupo, unidad))
    tabla_formateada(tabla.rename(columns={col_grupo: GRUPOS[grupo]}),
                     {c: "%.2f" for c in ["media", "mediana", "desviacion", "minimo", "q1", "q3", "maximo", "cv"]},
                     clave=f"eda_tabla_grupo_{grupo}")


def _relaciones(validos: pd.DataFrame) -> None:
    numericas = {"precio_bs_lb": "Precio (Bs/lb)", "cantidad_lb": "Cantidad (lb)", "monto_bs": "Monto (Bs)",
                 "anio": "Año", "mes": "Mes"}
    disponibles = [c for c in numericas if validos[c].notna().sum() > 2]
    c1, c2, c3 = st.columns(3)
    x = c1.selectbox("Variable X", disponibles, index=disponibles.index("cantidad_lb") if "cantidad_lb" in disponibles
                     else 0, format_func=numericas.get, key="eda_x")
    y = c2.selectbox("Variable Y", disponibles, index=0, format_func=numericas.get, key="eda_y")
    color = c3.selectbox("Color por", ["(ninguno)", "calidad", "provincia", "epoca"], key="eda_color",
                         format_func=lambda c: {"(ninguno)": "Sin agrupar", "calidad": "Calidad", "provincia": "Provincia",
                                                "epoca": "Época"}[c])
    color_col = None if color == "(ninguno)" else color
    orden, colores = _orden_y_colores(validos, color_col) if color_col else (None, None)
    datos = validos.assign(**{c: pd.to_numeric(validos[c], errors="coerce") for c in ["anio", "mes"]})
    with st.container(border=True):
        fig, ajuste = charts.dispersion(datos, x, y, f"Diagrama de dispersión: {numericas[y]} vs {numericas[x]}",
                                        numericas[x], numericas[y], color_col, colores if isinstance(colores, dict) else None,
                                        orden)
        r = stats_service.correlacion(datos[x], datos[y], "pearson")
        rs = stats_service.correlacion(datos[x], datos[y], "spearman")
        texto = stats_service.interpretar_correlacion(r["r"], r["p"], r["n"], numericas[x], numericas[y])
        if ajuste:
            texto += (f" Spearman ρ = {fmt_num(rs['r'], 3)}. Recta de mínimos cuadrados: pendiente "
                      f"{fmt_num(ajuste['pendiente'], 4)} y R² = {fmt_num(ajuste['r2'], 3)}.")
        charts.mostrar(fig, f"eda_disp_{x}_{y}", texto)
    seccion("Matriz de correlación", "Variables numéricas de los registros válidos", "grid")
    metodo = st.segmented_control("Coeficiente", ["Pearson", "Spearman"], default="Pearson", key="eda_metodo") or "Pearson"
    matriz = stats_service.matriz_correlacion(datos, disponibles, metodo.lower())
    with st.container(border=True):
        fig = charts.matriz_correlacion(matriz, f"Matriz de correlación de {metodo}", metodo, numericas)
        texto = None
        if not matriz.empty and "precio_bs_lb" in matriz:
            otras = matriz["precio_bs_lb"].drop("precio_bs_lb").dropna()
            if not otras.empty:
                fuerte = otras.abs().idxmax()
                texto = (f"La variable más asociada al precio es «{numericas.get(fuerte, fuerte)}» "
                         f"(coeficiente {fmt_num(otras[fuerte], 3)}, magnitud {stats_service.fuerza_correlacion(otras[fuerte])}). "
                         "La asociación con el año refleja la tendencia temporal; la correlación no implica causalidad. "
                         "El monto depende por construcción de la cantidad y el precio.")
        charts.mostrar(fig, f"eda_matriz_{metodo}", texto)


def _tendencias(validos: pd.DataFrame) -> None:
    opciones = {"calidad": "Calidad", "provincia": "Provincia", "epoca": "Época"}
    grupo = st.segmented_control("Serie por", list(opciones), format_func=opciones.get, default="calidad",
                                 key="eda_tend") or "calidad"
    sub = temporal.datos_subanuales(validos)
    mensual = sub.groupby(["periodo", grupo])["precio_bs_lb"].mean().reset_index()
    orden, colores = _orden_y_colores(sub, grupo)
    with st.container(border=True):
        fig = charts.lineas_por_grupo(mensual, "periodo", "precio_bs_lb", grupo, f"Precio medio mensual por {opciones[grupo].lower()}",
                                      "Periodo", "Precio medio (Bs/lb)", colores=colores if isinstance(colores, dict) else None,
                                      orden=orden, fechas=True, altura=440)
        charts.mostrar(fig, f"eda_tend_{grupo}", "Las series conservan colores fijos por categoría. Las diferencias "
                       "persistentes entre líneas indican brechas de precio estructurales; los cruces indican periodos "
                       "en que el orden cambia.")
    anual = sub.groupby("anio")["precio_bs_lb"].agg(["mean", "size"]).reset_index()
    anual["anio"] = anual["anio"].astype(int).astype(str)
    with st.container(border=True):
        fig = charts.barras(anual, "anio", "mean", "Precio medio por año", "Año", "Precio medio (Bs/lb)",
                            unidad="Bs/lb", hover_extra="<br>Registros: %{customdata:,}")
        fig.update_traces(customdata=anual["size"])
        charts.mostrar(fig, "eda_barras_anio", "Cada barra resume todos los registros válidos del año filtrado. "
                       "Compare la altura relativa para identificar años de precios altos o bajos.")


def render() -> None:
    encabezado_pagina("Análisis exploratorio de datos", "Estadística descriptiva, distribuciones, comparaciones entre "
                      "grupos y relaciones entre variables.", "bar_chart")
    estado = state.coca()
    if not estado:
        sin_datos("No hay un dataset activo.")
        return
    aviso_origen(estado["proc"])
    df, filtros_txt = barra_filtros(estado["proc"], "eda")
    validos = df.loc[df["es_valido"]] if df is not None else df
    if validos is None or validos.empty:
        sin_datos()
        return
    var = st.segmented_control("Variable de análisis", list(VARIABLES), default="precio_bs_lb",
                               format_func=lambda v: f"{VARIABLES[v][0]} ({VARIABLES[v][1]})", key="eda_var") or "precio_bs_lb"
    pestanas = st.tabs([":material/functions: Estadística descriptiva", ":material/bar_chart: Distribución",
                        ":material/stacked_bar_chart: Comparación por grupos", ":material/scatter_plot: Relaciones",
                        ":material/show_chart: Tendencias"])
    with pestanas[0]:
        _descriptiva(validos, var)
    with pestanas[1]:
        _distribucion(validos, var, filtros_txt)
    with pestanas[2]:
        _grupos(validos, var)
    with pestanas[3]:
        _relaciones(validos)
    with pestanas[4]:
        _tendencias(validos)


render()
