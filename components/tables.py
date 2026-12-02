"""Tablas interactivas (ordenables, con búsqueda y descarga nativas de st.dataframe)."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from utils.config import MAX_FILAS_TABLA
from utils.formatters import fmt_int

ETIQUETAS_PROCESADO = {
    "id_registro": "ID", "fecha": "Fecha", "granularidad": "Granularidad", "periodo": "Periodo", "anio": "Año",
    "mes": "Mes", "mes_nombre": "Nombre del mes", "trimestre": "Trimestre", "estacion": "Estación",
    "epoca": "Época", "regional": "Regional", "provincia": "Provincia", "mercado": "Mercado", "calidad": "Calidad",
    "cantidad_lb": "Cantidad (lb)", "precio_bs_lb": "Precio (Bs/lb)", "monto_bs": "Monto (Bs)",
    "origen_dato": "Origen", "estado_precio": "Estado del precio", "metodo_imputacion": "Método de imputación",
    "tipo_registro": "Tipo de registro", "es_duplicado": "Duplicado", "es_atipico": "Atípico (IQR)",
    "fuera_rango_ref": "Fuera de rango ref.", "inconsistencias": "Inconsistencias", "es_valido": "Válido",
    "fuente": "Fuente",
}


def config_columnas_procesado() -> dict:
    """Formato de columnas del dataset procesado."""
    cc = st.column_config
    config = {col: cc.Column(etq) for col, etq in ETIQUETAS_PROCESADO.items()}
    config.update({
        "fecha": cc.DateColumn("Fecha", format="DD/MM/YYYY"),
        "periodo": cc.DateColumn("Periodo", format="MM/YYYY"),
        "anio": cc.NumberColumn("Año", format="%d"),
        "mes": cc.NumberColumn("Mes", format="%d"),
        "trimestre": cc.NumberColumn("Trimestre", format="%d"),
        "cantidad_lb": cc.NumberColumn("Cantidad (lb)", format="%.2f"),
        "precio_bs_lb": cc.NumberColumn("Precio (Bs/lb)", format="%.2f", help="Precio por libra en bolivianos"),
        "monto_bs": cc.NumberColumn("Monto (Bs)", format="%.2f"),
        "es_duplicado": cc.CheckboxColumn("Duplicado"),
        "es_atipico": cc.CheckboxColumn("Atípico (IQR)"),
        "fuera_rango_ref": cc.CheckboxColumn("Fuera de rango ref."),
        "es_valido": cc.CheckboxColumn("Válido"),
    })
    return config


def mostrar_tabla(df: pd.DataFrame, column_config: dict | None = None, altura: int | str = "auto",
                  max_filas: int | None = MAX_FILAS_TABLA, clave: str | None = None, indice: bool = False) -> None:
    """Muestra una tabla interactiva limitando las filas renderizadas para mantener el rendimiento."""
    if df is None or df.empty:
        st.info("No hay registros para mostrar con la selección actual.", icon=":material/info:")
        return
    total = len(df)
    vista = df.head(max_filas) if max_filas and total > max_filas else df
    st.dataframe(vista, column_config=column_config, height=altura, hide_index=not indice, key=clave,
                 width="stretch")
    if max_filas and total > max_filas:
        st.caption(f"Se muestran las primeras {fmt_int(max_filas)} filas de {fmt_int(total)}. "
                   "Use los filtros o la descarga para acceder al conjunto completo.")


def tabla_formateada(df: pd.DataFrame, formatos: dict[str, str] | None = None, altura: int | str = "auto",
                     clave: str | None = None) -> None:
    """Tabla con formato numérico por columna (por ejemplo {'media': '%.2f'})."""
    if df is None or df.empty:
        st.info("Sin datos para mostrar.", icon=":material/info:")
        return
    cc = st.column_config
    config = {}
    for col, fmt in (formatos or {}).items():
        if col in df.columns:
            config[col] = cc.NumberColumn(col, format=fmt)
    st.dataframe(df, column_config=config, hide_index=True, height=altura, key=clave, width="stretch")
