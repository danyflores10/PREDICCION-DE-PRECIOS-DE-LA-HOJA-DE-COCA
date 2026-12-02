"""Módulo 8 · Reportes descargables."""
from __future__ import annotations

import streamlit as st

from components import charts
from components.icons import icono
from components.layout import bloque_html, e, encabezado_pagina, seccion, sin_datos
from services import quality, reports, state, stats_service, temporal
from services.etl import calidades_presentes
from utils.config import COLOR_CALIDAD
from utils.formatters import fmt_int, fmt_num, fmt_pct

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


def _tarjeta(titulo: str, descripcion: str, nombre_icono: str) -> None:
    bloque_html(f'<div class="ac-card-head"><span class="ac-kpi-icon">{icono(nombre_icono, 18)}</span>'
                f'<span class="ac-card-h">{e(titulo)}</span></div><div class="ac-p ac-desc">{e(descripcion)}</div>')


def _informe_html(df, reporte: dict, meta: dict) -> str:
    """Construye el informe HTML con gráficos interactivos e interpretaciones."""
    validos = df.loc[df["es_valido"]]
    desc = stats_service.estadistica_descriptiva(validos["precio_bs_lb"])
    mensual = temporal.serie_mensual(validos)
    anual = temporal.serie_anual(validos)
    resumen = quality.resumen_calidad(df)
    por_reg = stats_service.estadisticas_por_grupo(validos, "regional").sort_values("media", ascending=False)
    secciones = [
        {"titulo": "Evolución histórica", "figura": charts.serie_temporal(mensual, "Precio medio mensual"),
         "interpretacion": temporal.interpretar_tendencia(anual)},
        {"titulo": "Distribución del precio", "figura": charts.histograma(validos["precio_bs_lb"], "Histograma del precio",
                                                                          "Precio (Bs/lb)"),
         "interpretacion": stats_service.interpretar_distribucion(desc)},
        {"titulo": "Precio por regional", "figura": charts.barras(por_reg, "media", "regional", "Precio medio por regional",
                                                                  "Precio medio (Bs/lb)", "", unidad="Bs/lb",
                                                                  horizontal=True, altura=560),
         "interpretacion": stats_service.interpretar_grupos(por_reg, "regional")},
        {"titulo": "Precio por calidad", "figura": charts.caja(validos, "calidad", "precio_bs_lb", "Precio por calidad",
                                                               "Calidad", "Precio (Bs/lb)",
                                                               orden=calidades_presentes(validos), colores=COLOR_CALIDAD),
         "interpretacion": stats_service.prueba_kruskal(validos, "calidad")["mensaje"]},
        {"titulo": "Mapa de calor año × mes", "figura": charts.mapa_calor(temporal.pivot_anio_mes(validos),
                                                                         "Precio medio por año y mes"),
         "interpretacion": "Lectura vertical: evolución entre años; lectura horizontal: patrón estacional."},
        {"titulo": "Calidad de datos", "figura": charts.calidad_dimensiones(resumen),
         "interpretacion": f"Índice global de calidad: {fmt_pct(resumen['indice_global'])}. Duplicados: "
                           f"{fmt_int(resumen['duplicados'])}; atípicos identificados: {fmt_int(resumen['atipicos'])} "
                           "(conservados)."},
    ]
    kpis = [("Registros", fmt_int(len(df))), ("Válidos", fmt_int(int(df["es_valido"].sum()))),
            ("Precio medio", f"{fmt_num(desc.get('media'), 2)} Bs/lb"),
            ("Mínimo – máximo", f"{fmt_num(desc.get('minimo'), 2)} – {fmt_num(desc.get('maximo'), 2)}"),
            ("Periodo", f"{df['fecha'].min():%m/%Y} – {df['fecha'].max():%m/%Y}")]
    origen = ", ".join(df["origen_dato"].dropna().unique())
    return reports.informe_html("Informe de resultados — ADEPCOCA Analytics", {**meta, "origen": origen}, kpis, secciones)


def render() -> None:
    encabezado_pagina("Reportes", "Descargue datasets, reportes estadísticos, gráficos y resultados. Cada archivo se "
                      "genera en el momento de hacer clic.", "download")
    estado = state.coca()
    if not estado:
        sin_datos("No hay un dataset activo.")
        return
    df, reporte, meta = estado["proc"], estado["reporte"], estado["meta"]
    base = meta["nombre"].rsplit(".", 1)[0]
    seccion("Datos y análisis", f"Dataset activo: {meta['nombre']}", "database")
    c1, c2, c3 = st.columns(3)
    with c1, st.container(border=True):
        _tarjeta("Dataset procesado (CSV)", "Registros limpios con marcas de duplicados, atípicos, faltantes, imputados "
                 "y tipo de registro. UTF-8 compatible con Excel.", "table")
        st.download_button("Descargar CSV", data=lambda: reports.csv_bytes(df), file_name=f"{base}_procesado.csv",
                           mime="text/csv", icon=":material/download:", on_click="ignore", width="stretch", key="r_csv")
    with c2, st.container(border=True):
        _tarjeta("Reporte estadístico (Excel)", "Descriptiva, frecuencias, percentiles, series anual y mensual, año × mes, "
                 "grupos y correlaciones en hojas separadas.", "sigma")
        st.download_button("Descargar Excel", data=lambda: reports.reporte_estadistico_excel(df, reporte, meta),
                           file_name=f"reporte_estadistico_{base}.xlsx", mime=XLSX, icon=":material/download:",
                           on_click="ignore", width="stretch", key="r_est")
    with c3, st.container(border=True):
        _tarjeta("Informe de resultados (HTML)", "Informe autocontenido con gráficos interactivos e interpretaciones. "
                 "Se abre en cualquier navegador, sin conexión.", "file_text")
        st.download_button("Descargar informe", data=lambda: _informe_html(df, reporte, meta).encode("utf-8"),
                           file_name=f"informe_resultados_{base}.html", mime="text/html", icon=":material/download:",
                           on_click="ignore", width="stretch", key="r_html")
    c1, c2, c3 = st.columns(3)
    with c1, st.container(border=True):
        _tarjeta("Gráficos estadísticos (PNG)", "Diez gráficos en alta resolución generados con Matplotlib y Seaborn, "
                 "listos para el documento de tesis.", "image")
        st.download_button("Descargar ZIP", data=lambda: reports.graficos_png_zip(df), file_name=f"graficos_{base}.zip",
                           mime="application/zip", icon=":material/download:", on_click="ignore", width="stretch",
                           key="r_png")
    with c2, st.container(border=True):
        _tarjeta("Reporte de calidad de datos (Excel)", "Dimensiones de calidad, comparación antes/después, bitácora del "
                 "ETL, faltantes, atípicos, duplicados y homologaciones.", "shield_check")
        st.download_button("Descargar Excel", data=lambda: reports.reporte_calidad_excel(df, reporte),
                           file_name=f"calidad_datos_{base}.xlsx", mime=XLSX, icon=":material/download:",
                           on_click="ignore", width="stretch", key="r_cal")
    with c3, st.container(border=True):
        _tarjeta("Diccionario de variables (Excel)", "Descripción, tipo, unidad y origen de cada variable de los "
                 "datasets de precios y clima.", "book")
        st.download_button("Descargar Excel", data=reports.diccionario_excel, file_name="diccionario_variables.xlsx",
                           mime=XLSX, icon=":material/download:", on_click="ignore", width="stretch", key="r_dic")

    seccion("Modelado", "Disponible después de ejecutar cada módulo", "line_chart")
    c1, c2 = st.columns(2)
    ml = st.session_state.get("ml")
    with c1, st.container(border=True):
        _tarjeta("Laboratorio educativo de Machine Learning (Excel)", "Comparación de modelos, métricas de entrenamiento "
                 "y prueba, validación cruzada, predicciones e importancia de variables.", "flask")
        if ml:
            contexto = {"Fuente": ml["fuente"], **ml["cfg"]["params"], "Objetivo": ml["cfg"]["objetivo"]}
            st.download_button("Descargar resultados", data=lambda: reports.resultados_ml_excel(ml["resultado"], contexto),
                               file_name=f"laboratorio_ml_{ml['fuente']}.xlsx", mime=XLSX, icon=":material/download:",
                               on_click="ignore", width="stretch", key="r_ml")
        else:
            st.info("Ejecute primero el «Laboratorio de ML».", icon=":material/info:")
    fc = st.session_state.get("pronostico")
    with c2, st.container(border=True):
        _tarjeta("Pronóstico de precios (Excel)", "Estimaciones con intervalos, comparación de modelos en el backtesting "
                 "e histórico utilizado.", "trending_up")
        if fc:
            contexto = {"Serie": fc["descripcion"], "Horizonte": fc["cfg"]["horizonte"], "Modelo": fc["resultado"]["modelo"]}
            st.download_button("Descargar pronóstico", data=lambda: reports.pronostico_excel(fc["resultado"], contexto),
                               file_name="pronostico_precios.xlsx", mime=XLSX, icon=":material/download:",
                               on_click="ignore", width="stretch", key="r_fc")
        else:
            st.info("Genere primero un pronóstico en «Predicción de precios».", icon=":material/info:")


render()
