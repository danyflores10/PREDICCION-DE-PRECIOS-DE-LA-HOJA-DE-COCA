"""Módulo 2 · Gestión del dataset: importación, exploración, estructura, estadísticas y descargas."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from components import charts
from components.kpi import KPI, tarjetas_kpi
from components.layout import aviso_origen, banner, encabezado_pagina, seccion, sin_datos
from components.tables import config_columnas_procesado, mostrar_tabla
from services import quality, reports, state, stats_service
from services.column_mapper import CAMPOS_PRECIOS, NO_DISPONIBLE, detectar_mapeo, validar_mapeo
from services.data_loader import EXTENSIONES_ADMITIDAS, NOMBRE_DELIMITADOR, ErrorLectura, listar_hojas_excel, extension
from services.etl import ErrorETL, OpcionesETL
from utils.config import COLOR_AZUL_KPI, MONEDAS, REGIONALES, SERIES, TIPO_CAMBIO_BS_USD, UNIDADES_PESO
from utils.dictionary import diccionario_df
from utils.formatters import fmt_int, normalizar_texto, tamanio_legible

CODIFICACIONES_UI = {"Automática": None, "UTF-8": "utf-8", "UTF-8 con BOM": "utf-8-sig", "Latin-1 (ISO-8859-1)": "latin-1",
                     "Windows-1252": "cp1252", "UTF-16": "utf-16"}
DELIMITADORES_UI = {"Automático": None, "Coma (,)": ",", "Punto y coma (;)": ";", "Tabulación": "\t",
                    "Barra vertical (|)": "|"}


def _seccion_importar() -> None:
    seccion("Importar un archivo", "CSV, TXT o Excel (.xlsx) · máx. 200 MB", "upload")
    archivo = st.file_uploader("Seleccione el archivo de registros de precios", type=[e.strip(".") for e in EXTENSIONES_ADMITIDAS],
                               key="carga_precios", help="El sistema detecta la codificación y el delimitador.")
    if archivo is None:
        st.caption("Sin archivo nuevo: se mantiene el dataset activo. Puede restaurar el dataset de demostración "
                   "cuando lo necesite.")
        if st.button("Restaurar dataset base", icon=":material/restart_alt:"):
            state.cargar_demo_coca()
            st.rerun()
        return

    contenido = archivo.getvalue()
    es_excel = extension(archivo.name) in (".xlsx", ".xlsm")
    with st.expander("Opciones de lectura", icon=":material/tune:", expanded=False):
        c1, c2, c3 = st.columns(3)
        cod = c1.selectbox("Codificación", list(CODIFICACIONES_UI), disabled=es_excel)
        sep = c2.selectbox("Delimitador", list(DELIMITADORES_UI), disabled=es_excel)
        hoja = None
        if es_excel:
            try:
                hojas = listar_hojas_excel(contenido)
                hoja = c3.selectbox("Hoja de Excel", hojas)
            except ErrorLectura as exc:
                st.error(str(exc), icon=":material/error:")
                return
    try:
        df_raw, info = state.leer_archivo_cache(archivo.name, contenido, hoja, CODIFICACIONES_UI[cod],
                                                DELIMITADORES_UI[sep])
    except ErrorLectura as exc:
        st.error(f"No se pudo leer el archivo: {exc}", icon=":material/error:")
        return
    except Exception as exc:  # errores inesperados de formato
        st.error(f"Error inesperado al leer el archivo: {exc}", icon=":material/error:")
        return

    tarjetas_kpi([
        KPI("Filas leídas", fmt_int(info["filas"]), archivo.name, "table", COLOR_AZUL_KPI),
        KPI("Columnas", fmt_int(info["columnas"]), "Encabezados detectados", "layers", SERIES[4]),
        KPI("Formato", info["formato"], f"Hoja: {info['hoja']}" if info.get("hoja") else
            f"Codificación: {info.get('codificacion')}", "file_text", SERIES[3]),
        KPI("Delimitador", NOMBRE_DELIMITADOR.get(info.get("delimitador"), "—") if info["formato"] == "CSV" else "No aplica",
            tamanio_legible(info["tamanio_bytes"]), "filter", SERIES[2]),
    ])
    for adv in info.get("advertencias", []):
        st.warning(adv, icon=":material/warning:")
    st.dataframe(df_raw.head(12), hide_index=True, width="stretch")

    columnas = list(df_raw.columns)
    sugerido = detectar_mapeo(columnas, CAMPOS_PRECIOS)
    with st.form("form_mapeo"):
        st.markdown("**Asignación de columnas.** El sistema propone una asignación automática según los nombres "
                    "de las columnas; corríjala si es necesario.")
        opciones_col = [NO_DISPONIBLE] + columnas
        mapeo: dict[str, str | None] = {}
        cols = st.columns(3)
        for i, (campo, meta_campo) in enumerate(CAMPOS_PRECIOS.items()):
            etiqueta = meta_campo["etiqueta"] + (" *" if meta_campo["obligatorio"] else "")
            valor = sugerido.get(campo)
            seleccion = cols[i % 3].selectbox(etiqueta, opciones_col,
                                              index=opciones_col.index(valor) if valor in opciones_col else 0,
                                              key=f"map_{campo}")
            mapeo[campo] = None if seleccion == NO_DISPONIBLE else seleccion
        st.markdown("**Declaración de origen y unidades**")
        c1, c2, c3, c4 = st.columns(4)
        origen = c1.radio("Origen de los registros", ["Real", "Simulado"], horizontal=True,
                          help="Se aplica cuando el archivo no tiene una columna «Tipo de registro». "
                               "Declare «Real» solo si los datos provienen de una fuente verificable.")
        unidad_precio = c2.selectbox("Unidad del precio", ["auto"] + UNIDADES_PESO,
                                     format_func=lambda u: "Detectar del encabezado" if u == "auto" else f"Bs por {u}")
        unidad_cant = c3.selectbox("Unidad de la cantidad", ["auto"] + UNIDADES_PESO,
                                   format_func=lambda u: "Detectar del encabezado" if u == "auto" else u)
        moneda = c4.selectbox("Moneda", ["auto"] + MONEDAS,
                              format_func=lambda m: "Detectar del encabezado" if m == "auto" else m)
        tipo_cambio = st.number_input("Tipo de cambio (Bs por USD, solo si la moneda es USD)", min_value=0.1,
                                      value=TIPO_CAMBIO_BS_USD, step=0.01)
        enviado = st.form_submit_button("Procesar y activar dataset", type="primary", icon=":material/play_arrow:")
    if enviado:
        errores = validar_mapeo(mapeo, columnas, "precios")
        if errores:
            for err in errores:
                st.error(err, icon=":material/error:")
            return
        opciones = {**OpcionesETL().a_dict(), "origen_por_defecto": origen, "unidad_precio": unidad_precio,
                    "unidad_cantidad": unidad_cant, "moneda": moneda, "tipo_cambio": float(tipo_cambio)}
        try:
            with st.spinner("Ejecutando el proceso ETL…"):
                state.activar_dataset_coca(df_raw, info, mapeo, opciones, archivo.name)
        except ErrorETL as exc:
            st.error(f"El proceso ETL no pudo completarse: {exc}", icon=":material/error:")
            return
        except Exception as exc:
            st.error(f"Error inesperado durante el procesamiento: {exc}", icon=":material/error:")
            return
        st.session_state["mensaje_dataset"] = f"Dataset «{archivo.name}» procesado y activado correctamente."
        st.rerun()


def _buscar(base: pd.DataFrame, texto: str) -> pd.Series:
    """Búsqueda insensible a mayúsculas y tildes en columnas de texto (eficiente: trabaja sobre valores únicos)."""
    objetivo = normalizar_texto(texto)
    mascara = pd.Series(False, index=base.index)
    if not objetivo:
        return ~mascara
    for col in [c for c in base.columns if base[c].dtype == object]:
        serie = base[col]
        unicos = pd.unique(serie.dropna().astype(str))
        if len(unicos) <= 5000:
            coinciden = {u for u in unicos if objetivo in normalizar_texto(u)}
            mascara |= serie.astype(str).isin(coinciden) & serie.notna()
        else:
            mascara |= serie.astype(str).str.lower().str.contains(texto.lower().strip(), regex=False, na=False)
    return mascara


def _seccion_explorar(df: pd.DataFrame, raw: pd.DataFrame) -> None:
    seccion("Explorar registros", "Búsqueda, filtros y ordenamiento (clic en el encabezado de una columna)", "search")
    vista = st.segmented_control("Versión del dataset", ["Procesado", "Original"], default="Procesado",
                                 key="vista_dataset")
    base = raw if vista == "Original" else df
    c1, c2, c3 = st.columns([2, 1.2, 1])
    texto = c1.text_input("Buscar", placeholder="Regional, calidad, ID, mercado…", key="busqueda_dataset")
    if vista != "Original":
        marcas = c2.multiselect("Mostrar solo", ["Atípicos", "Duplicados", "Faltantes", "Imputados", "Con inconsistencias"],
                                placeholder="Todos los registros", key="marcas_dataset")
    else:
        marcas = []
    limite = c3.selectbox("Filas a mostrar", [500, 1000, 5000, 20000, "Todas"], index=1, key="limite_dataset")
    resultado = base
    if texto:
        resultado = resultado[_buscar(base, texto)]
    filtros = {"Atípicos": "es_atipico", "Duplicados": "es_duplicado"}
    for m in marcas:
        if m in filtros:
            resultado = resultado[resultado[filtros[m]]]
        elif m == "Faltantes":
            resultado = resultado[resultado["estado_precio"].eq("Faltante")]
        elif m == "Imputados":
            resultado = resultado[resultado["estado_precio"].eq("Imputado")]
        elif m == "Con inconsistencias":
            resultado = resultado[resultado["inconsistencias"].notna()]
    st.caption(f"{fmt_int(len(resultado))} registros coinciden con la búsqueda de un total de {fmt_int(len(base))}.")
    mostrar_tabla(resultado, config_columnas_procesado() if vista != "Original" else None, altura=460,
                  max_filas=None if limite == "Todas" else int(limite), clave="tabla_explorar")


def _seccion_estructura(df: pd.DataFrame, raw: pd.DataFrame, reporte: dict) -> None:
    resumen = quality.resumen_calidad(df)
    tarjetas_kpi([
        KPI("Duplicados exactos", fmt_int(resumen["duplicados"]), "Marcados; excluidos del análisis", "copy", SERIES[4]),
        KPI("Precios faltantes", fmt_int(reporte["faltantes_precio"]), "No se inventan valores", "x_circle", SERIES[5]),
        KPI("Atípicos (IQR)", fmt_int(resumen["atipicos"]), "Identificados, no eliminados", "alert", SERIES[2]),
        KPI("Inconsistencias", fmt_int(resumen["inconsistentes"]), "Registros con alguna regla incumplida", "scale",
            SERIES[1]),
    ])
    col1, col2 = st.columns([1.1, 1])
    with col1, st.container(border=True):
        falt = quality.faltantes_por_campo(df)
        charts.mostrar(charts.faltantes(falt), "ds_faltantes",
                       "Los campos con mayor porcentaje de faltantes limitan los análisis que dependen de ellos. "
                       "Los registros sin precio no se usan en los cálculos de precio y no se rellenan salvo que se "
                       "active la imputación documentada en «Preparación y limpieza».")
    with col2, st.container(border=True):
        tipos = quality.conteo_tipo_registro(df)
        charts.mostrar(charts.barras(tipos, "registros", "tipo", "Registros por tipo", "Registros", "",
                                     formato=",.0f", horizontal=True, texto=True, altura=300,
                                     subtitulo="Trazabilidad: Real, Simulado, Imputado o Faltante"), "ds_tipos")
    t1, t2, t3 = st.tabs(["Tipos de datos (procesado)", "Tipos de datos (original)", "Registros duplicados"])
    with t1:
        mostrar_tabla(quality.tabla_columnas(df), clave="ds_tipos_proc", max_filas=None)
    with t2:
        mostrar_tabla(quality.tabla_columnas(raw), clave="ds_tipos_raw", max_filas=None)
    with t3:
        dup = df[df["es_duplicado"]]
        st.caption(f"{fmt_int(len(dup))} registros repiten exactamente a uno anterior. Se conservan marcados y se "
                   "excluyen de los cálculos (no se cuentan dos veces).")
        mostrar_tabla(dup, config_columnas_procesado(), clave="ds_dup")


def _seccion_estadisticas(df: pd.DataFrame) -> None:
    validos = df.loc[df["es_valido"]]
    if validos.empty:
        sin_datos("No hay registros válidos para calcular estadísticas.")
        return
    seccion("Variables numéricas", "Calculado sobre registros válidos", "sigma")
    mostrar_tabla(stats_service.tabla_descriptiva(validos, ["precio_bs_lb", "cantidad_lb", "monto_bs"]),
                  clave="ds_desc", max_filas=None)
    seccion("Variables categóricas", None, "layers")
    cols = st.columns(3)
    for col, (campo, titulo) in zip(cols, [("regional", "Regional"), ("calidad", "Calidad"), ("provincia", "Provincia")]):
        conteo = validos[campo].value_counts().rename_axis(titulo).reset_index(name="Registros")
        conteo["%"] = (conteo["Registros"] / conteo["Registros"].sum() * 100).round(2)
        with col:
            st.dataframe(conteo, hide_index=True, width="stretch", height=320)


def _seccion_diccionario(estado: dict) -> None:
    seccion("Diccionario de datos del dataset procesado", None, "book")
    st.dataframe(diccionario_df("precios"), hide_index=True, width="stretch")
    c1, c2 = st.columns(2)
    with c1:
        seccion("Asignación de columnas aplicada", None, "workflow")
        mapeo = pd.DataFrame([{"Campo estándar": CAMPOS_PRECIOS[k]["etiqueta"], "Columna del archivo": v}
                              for k, v in estado["mapeo"].items() if v])
        st.dataframe(mapeo, hide_index=True, width="stretch")
        unidades = estado["reporte"]["unidades"]
        st.caption(f"Unidades de origen: precio en {unidades['moneda']}/{unidades['precio']}, cantidad en "
                   f"{unidades['cantidad']}. Todo se estandariza a Bs/lb y lb.")
    with c2:
        seccion("Catálogo de regionales", "17 regionales", "map_pin")
        st.dataframe(pd.DataFrame(REGIONALES).rename(columns={"n": "N.º", "regional": "Regional", "provincia": "Provincia"}),
                     hide_index=True, width="stretch", height=420)


def _seccion_descargas(estado: dict) -> None:
    seccion("Descargas", "Los archivos se generan al hacer clic", "download")
    proc, raw, nombre = estado["proc"], estado["raw"], estado["meta"]["nombre"].rsplit(".", 1)[0]
    c1, c2, c3 = st.columns(3)
    c1.download_button("Dataset original (CSV)", data=lambda: reports.csv_bytes(raw), file_name=f"{nombre}_original.csv",
                       mime="text/csv", icon=":material/description:", on_click="ignore", width="stretch")
    c2.download_button("Dataset procesado (CSV)", data=lambda: reports.csv_bytes(proc),
                       file_name=f"{nombre}_procesado.csv", mime="text/csv", icon=":material/task:",
                       on_click="ignore", width="stretch")
    c3.download_button("Diccionario de datos (Excel)", data=reports.diccionario_excel,
                       file_name="diccionario_de_datos.xlsx", icon=":material/menu_book:", on_click="ignore",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    meta = estado["meta"]
    if meta.get("copia_procesada"):
        st.caption(f"Copias guardadas en el proyecto: data/raw/{meta.get('copia_raw')} y "
                   f"data/processed/{meta.get('copia_procesada')}.")


def render() -> None:
    encabezado_pagina("Gestión del dataset", "Importe, explore y valide los registros históricos de precios. "
                      "El sistema reconoce distintos nombres de columnas y permite asignarlos manualmente.", "database")
    mensaje = st.session_state.pop("mensaje_dataset", None)
    if mensaje:
        st.success(mensaje, icon=":material/check_circle:")
    estado = state.coca()
    pestanas = st.tabs([":material/upload_file: Importar", ":material/table_view: Explorar",
                        ":material/fact_check: Estructura y calidad", ":material/functions: Estadísticas",
                        ":material/menu_book: Diccionario", ":material/download: Descargas"])
    with pestanas[0]:
        if estado:
            meta = estado["meta"]
            banner(f"Dataset activo: {meta['nombre']} · {fmt_int(len(estado['proc']))} registros. "
                   + ("Es el dataset base del sistema." if meta.get("es_demo") else
                      "Importado por el usuario."), "edu", nombre_icono="database")
        _seccion_importar()
    if not estado:
        return
    df, raw, reporte = estado["proc"], estado["raw"], estado["reporte"]
    with pestanas[1]:
        aviso_origen(df)
        _seccion_explorar(df, raw)
    with pestanas[2]:
        _seccion_estructura(df, raw, reporte)
    with pestanas[3]:
        _seccion_estadisticas(df)
    with pestanas[4]:
        _seccion_diccionario(estado)
    with pestanas[5]:
        _seccion_descargas(estado)


render()
