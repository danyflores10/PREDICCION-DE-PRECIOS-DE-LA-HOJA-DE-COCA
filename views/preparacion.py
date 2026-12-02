"""Módulo 3 · Preparación y limpieza de datos (ETL) con reporte antes y después."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components import charts
from components.kpi import KPI, tarjetas_kpi
from components.layout import bloque_html, encabezado_pagina, interpretacion, parrafo, seccion, sin_datos, tarjeta_html
from components.tables import config_columnas_procesado, mostrar_tabla
from services import quality, state
from services.etl import AGRUPACIONES_IQR, METODOS_IMPUTACION, ErrorETL, comparativo_antes_despues
from utils.config import COLOR_AZUL_KPI, MONEDAS, SERIES, UNIDADES_PESO
from utils.formatters import fmt_int, fmt_num

PRINCIPIOS = [
    ("Atípicos: identificar, no eliminar", "shield_check",
     "Se marcan con el criterio IQR de Tukey. Pueden ser variaciones históricas reales (crisis, escasez), por lo que "
     "se conservan y el usuario decide cómo tratarlos."),
    ("Faltantes: no se inventan", "x_circle",
     "Los precios ausentes quedan como «Faltante». La imputación es opcional, documentada y cada valor imputado se "
     "identifica como «Imputado»."),
    ("Trazabilidad completa", "file_text",
     "Cada paso queda en una bitácora con los registros afectados. El dataset original se conserva intacto para "
     "comparar el antes y el después."),
]


def _formulario(estado: dict) -> None:
    op = estado["opciones"]
    with st.form("form_etl"):
        seccion("Configuración del proceso", None, "sliders")
        c1, c2 = st.columns([1.3, 1])
        with c1:
            claves_imp = list(METODOS_IMPUTACION)
            imputacion = st.radio("Tratamiento de precios faltantes", claves_imp,
                                  index=claves_imp.index(op.get("imputacion", "ninguna")),
                                  format_func=lambda k: METODOS_IMPUTACION[k],
                                  help="La imputación solo afecta a registros con fecha válida y se marca en cada fila.")
            eliminar = st.toggle("Eliminar duplicados exactos (si no, solo se marcan)",
                                 value=bool(op.get("eliminar_duplicados", False)))
        with c2:
            k = st.select_slider("Factor k del IQR", options=[1.0, 1.5, 2.0, 2.5, 3.0], value=float(op.get("iqr_k", 1.5)),
                                 help="1,5 = atípico leve (Tukey); 3,0 = atípico extremo.")
            claves_iqr = list(AGRUPACIONES_IQR)
            agrup = st.selectbox("Cálculo de los cuartiles", claves_iqr,
                                 index=claves_iqr.index(op.get("iqr_agrupacion", "anio")),
                                 format_func=lambda a: AGRUPACIONES_IQR[a])
            r1, r2 = st.columns(2)
            rmin = r1.number_input("Rango de referencia mín. (Bs/lb)", value=float(op.get("rango_ref_min", 20.0)),
                                   min_value=0.0, step=1.0)
            rmax = r2.number_input("Rango de referencia máx. (Bs/lb)", value=float(op.get("rango_ref_max", 80.0)),
                                   min_value=0.0, step=1.0)
        with st.expander("Estandarización de unidades monetarias y de peso", icon=":material/scale:"):
            u1, u2, u3, u4 = st.columns(4)
            unidades = ["auto"] + UNIDADES_PESO
            unidad_precio = u1.selectbox("Unidad del precio", unidades, index=unidades.index(op.get("unidad_precio", "auto")),
                                         format_func=lambda u: "Detectar" if u == "auto" else f"Bs por {u}")
            unidad_cant = u2.selectbox("Unidad de la cantidad", unidades,
                                       index=unidades.index(op.get("unidad_cantidad", "auto")),
                                       format_func=lambda u: "Detectar" if u == "auto" else u)
            monedas = ["auto"] + MONEDAS
            moneda = u3.selectbox("Moneda", monedas, index=monedas.index(op.get("moneda", "auto")),
                                  format_func=lambda m: "Detectar" if m == "auto" else m)
            tc = u4.number_input("Bs por USD", value=float(op.get("tipo_cambio", 6.96)), min_value=0.1, step=0.01)
        enviado = st.form_submit_button("Ejecutar proceso ETL", type="primary", icon=":material/play_arrow:")
    if enviado:
        if rmin >= rmax:
            st.error("El mínimo del rango de referencia debe ser menor que el máximo.", icon=":material/error:")
            return
        nuevas = {**op, "imputacion": imputacion, "eliminar_duplicados": eliminar, "iqr_k": float(k),
                  "iqr_agrupacion": agrup, "rango_ref_min": float(rmin), "rango_ref_max": float(rmax),
                  "unidad_precio": unidad_precio, "unidad_cantidad": unidad_cant, "moneda": moneda,
                  "tipo_cambio": float(tc)}
        try:
            with st.spinner("Reprocesando el dataset…"):
                state.reprocesar_coca(nuevas)
        except ErrorETL as exc:
            st.error(f"No se pudo completar el ETL: {exc}", icon=":material/error:")
            return
        st.session_state["mensaje_etl"] = "Proceso ETL ejecutado. Todos los módulos usan ahora el nuevo resultado."
        st.rerun()


def _grafico_antes_despues(reporte: dict) -> go.Figure | None:
    antes = reporte["antes"]["nulos_por_columna"]
    mapeo_inv = {v: k for k, v in reporte["mapeo"].items()}
    equivalencia = {"precio": "precio_bs_lb", "cantidad": "cantidad_lb", "monto": "monto_bs"}
    despues = reporte["despues"]["nulos_por_columna"]
    filas = []
    for col_original, n_antes in antes.items():
        campo = mapeo_inv.get(col_original)
        if not campo:
            continue
        col_proc = equivalencia.get(campo, campo)
        if col_proc in despues:
            filas.append({"Campo": col_original, "Antes": n_antes, "Después": despues[col_proc]})
    if not filas:
        return None
    tabla = pd.DataFrame(filas)
    return charts.barras_agrupadas(tabla, "Campo", ["Antes", "Después"], ["Antes del ETL", "Después del ETL"],
                                   "Valores nulos antes y después del procesamiento", "Campo", "Valores nulos",
                                   formato=",.0f", subtitulo="Disminuyen solo si se activa la imputación o se "
                                   "eliminan duplicados; nunca se inventan datos", altura=380)


def render() -> None:
    encabezado_pagina("Preparación y limpieza de datos", "Proceso ETL configurable: normalización, conversión de "
                      "fechas, validación de tipos, duplicados, faltantes, atípicos (IQR) y unidades.", "layers")
    mensaje = st.session_state.pop("mensaje_etl", None)
    if mensaje:
        st.success(mensaje, icon=":material/check_circle:")
    estado = state.coca()
    if not estado:
        sin_datos("No hay un dataset activo.")
        return
    bloque_html('<div class="ac-grid-3">' + "".join(
        tarjeta_html(t, parrafo(d), nombre_icono=i) for t, i, d in PRINCIPIOS) + "</div>")
    _formulario(estado)

    df, reporte = estado["proc"], estado["reporte"]
    seccion("Resultado del procesamiento", f"Procesado el {reporte['fecha_proceso'].replace('T', ' ')}", "check_circle")
    tarjetas_kpi([
        KPI("Registros procesados", fmt_int(reporte["despues"]["filas"]), f"Originales: {fmt_int(reporte['antes']['filas'])}",
            "database", COLOR_AZUL_KPI),
        KPI("Duplicados", fmt_int(reporte["duplicados"]),
            "Eliminados" if reporte["duplicados_eliminados"] else "Marcados (no eliminados)", "copy", SERIES[4]),
        KPI("Precios faltantes", fmt_int(reporte["faltantes_precio"]), f"Imputados: {fmt_int(reporte['imputados'])}",
            "x_circle", SERIES[5]),
        KPI("Atípicos (IQR)", fmt_int(reporte["atipicos"]), f"k = {fmt_num(reporte['opciones']['iqr_k'], 1)} · conservados",
            "alert", SERIES[2]),
        KPI("Registros válidos", fmt_int(reporte["validos"]), "Aptos para el análisis estadístico", "check_circle",
            SERIES[0]),
    ])
    pestanas = st.tabs([":material/compare_arrows: Antes y después", ":material/list_alt: Bitácora",
                        ":material/scatter_plot: Atípicos", ":material/block: Faltantes",
                        ":material/content_copy: Duplicados", ":material/rule: Consistencia",
                        ":material/spellcheck: Homologación", ":material/edit_note: Imputación"])
    with pestanas[0]:
        c1, c2 = st.columns([1, 1.2])
        with c1:
            st.dataframe(comparativo_antes_despues(reporte), hide_index=True, width="stretch", height=390)
        with c2, st.container(border=True):
            charts.mostrar(_grafico_antes_despues(reporte), "etl_nulos")
        gran = reporte.get("granularidad", {})
        interpretacion("Granularidad detectada: " + ", ".join(f"{k}: {fmt_int(v)}" for k, v in gran.items()) +
                       ". Los registros anuales, si existen, se analizan por separado de los diarios o mensuales.",
                       "Frecuencia de los registros")
    with pestanas[1]:
        st.dataframe(pd.DataFrame(reporte["pasos"]), hide_index=True, width="stretch",
                     column_config={"Detalle": st.column_config.TextColumn("Detalle", width="large")})
    with pestanas[2]:
        validos = df[df["es_valido"]]
        c1, c2 = st.columns([1.4, 1])
        with c1, st.container(border=True):
            base = validos.dropna(subset=["anio"]).assign(anio_txt=lambda d: d["anio"].astype(int).astype(str))
            fig = charts.caja(base, "anio_txt", "precio_bs_lb", "Distribución del precio por año", "Año",
                              "Precio (Bs/lb)", orden=sorted(base["anio_txt"].unique()), colores=SERIES[0], altura=420,
                              mostrar_media=False)
            charts.mostrar(fig, "etl_atipicos_box", "Los puntos fuera de los bigotes son los valores atípicos "
                           "identificados con IQR. Calcular los cuartiles por año evita que la tendencia creciente del "
                           "precio marque como atípicos a todos los precios antiguos o recientes.")
        with c2:
            limites = reporte.get("limites_iqr")
            if isinstance(limites, pd.DataFrame) and not limites.empty:
                st.dataframe(limites.round(2), hide_index=True, width="stretch", height=420)
        mostrar_tabla(df[df["es_atipico"]], config_columnas_procesado(), clave="etl_tabla_atip", altura=320)
    with pestanas[3]:
        c1, c2 = st.columns(2)
        with c1, st.container(border=True):
            charts.mostrar(charts.faltantes(quality.faltantes_por_campo(df)), "etl_faltantes")
        with c2, st.container(border=True):
            por_anio = quality.faltantes_por_anio(df)
            por_anio["anio"] = por_anio["anio"].astype(str)
            charts.mostrar(charts.barras(por_anio, "anio", "faltantes", "Precios faltantes por año", "Año", "Registros",
                                         formato=",.0f", color=SERIES[5], altura=340), "etl_falt_anio")
        mostrar_tabla(df[df["estado_precio"].eq("Faltante")], config_columnas_procesado(), clave="etl_tabla_falt",
                      altura=300)
    with pestanas[4]:
        st.caption("Duplicado exacto: el registro coincide en todos sus campos con otro anterior.")
        mostrar_tabla(df[df["es_duplicado"]], config_columnas_procesado(), clave="etl_tabla_dup", altura=320)
    with pestanas[5]:
        st.dataframe(quality.tabla_inconsistencias(reporte), hide_index=True, width="stretch")
        mostrar_tabla(df[df["inconsistencias"].notna()], config_columnas_procesado(), clave="etl_tabla_inc", altura=280)
    with pestanas[6]:
        correcciones = reporte.get("correcciones_regional", {})
        st.caption(f"{len(correcciones)} variantes de escritura de regionales homologadas con el catálogo oficial.")
        if correcciones:
            st.dataframe(pd.DataFrame([{"Valor en el archivo": k, "Regional homologada": v}
                                       for k, v in sorted(correcciones.items(), key=lambda x: x[1])]),
                         hide_index=True, width="stretch", height=360)
        if reporte.get("regionales_no_reconocidas"):
            st.warning("Valores no reconocidos (se conservan): " + ", ".join(reporte["regionales_no_reconocidas"]),
                       icon=":material/warning:")
    with pestanas[7]:
        imputados = df[df["estado_precio"].eq("Imputado")]
        if imputados.empty:
            st.info("No se imputaron valores. Los precios faltantes se conservan como faltantes, que es la opción "
                    "predeterminada y más conservadora.", icon=":material/info:")
        else:
            st.warning(f"{fmt_int(len(imputados))} precios fueron imputados con: "
                       f"{imputados['metodo_imputacion'].iloc[0]}. Se identifican como «Imputado» y pueden excluirse "
                       "con el filtro «Tipo de registro».", icon=":material/edit_note:")
            mostrar_tabla(imputados, config_columnas_procesado(), clave="etl_tabla_imp", altura=320)


render()
