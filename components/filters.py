"""Barra de filtros dinámicos compartida entre páginas.

Los valores elegidos se guardan en ``st.session_state["filtros"]`` para que se
mantengan al navegar entre el dashboard, el EDA y el análisis temporal.
Una selección vacía significa «todos».
"""
from __future__ import annotations

import pandas as pd
import streamlit as st

from services.etl import calidades_presentes
from utils.config import PROVINCIAS, REGIONAL_NOMBRES, TIPOS_REGISTRO

CLAVE_GLOBAL = "filtros"


def _guardar(nombre: str, clave_widget: str) -> None:
    st.session_state.setdefault(CLAVE_GLOBAL, {})[nombre] = st.session_state.get(clave_widget)


def _restablecer(pagina: str, nombres: list[str]) -> None:
    st.session_state[CLAVE_GLOBAL] = {}
    for n in nombres:
        st.session_state.pop(f"{pagina}_{n}", None)


def _ordenar_regionales(valores: list[str]) -> list[str]:
    catalogo = [r for r in REGIONAL_NOMBRES if r in valores]
    return catalogo + sorted(v for v in valores if v not in REGIONAL_NOMBRES)


def barra_filtros(df: pd.DataFrame, pagina: str, incluir_tipo: bool = True) -> tuple[pd.DataFrame, str]:
    """Muestra los filtros (años, provincia, regional, calidad y tipo de registro) y devuelve los datos filtrados.

    Devuelve también una descripción breve de los filtros activos para los subtítulos.
    """
    if df is None or df.empty:
        return df, ""
    guardados = st.session_state.setdefault(CLAVE_GLOBAL, {})
    nombres = ["anios", "provincia", "regional", "calidad", "tipo"]
    activos: list[str] = []
    filtrado = df

    with st.container(border=True):
        columnas = st.columns([1.5, 1.1, 1.5, 1.1, 1.1, 0.5], vertical_alignment="bottom")
        anios = sorted(int(a) for a in df["anio"].dropna().unique())
        if len(anios) >= 2:
            previo = guardados.get("anios") or (anios[0], anios[-1])
            previo = (max(anios[0], min(previo[0], anios[-1])), min(anios[-1], max(previo[1], anios[0])))
            rango = columnas[0].slider("Periodo (años)", min_value=anios[0], max_value=anios[-1], value=previo,
                                       key=f"{pagina}_anios", on_change=_guardar, args=("anios", f"{pagina}_anios"))
            if tuple(rango) != (anios[0], anios[-1]):
                filtrado = filtrado[filtrado["anio"].between(rango[0], rango[1])]
                activos.append(f"{rango[0]}–{rango[1]}")
        elif anios:
            columnas[0].text_input("Periodo (años)", value=str(anios[0]), disabled=True, key=f"{pagina}_anio_unico")

        provincias_disp = [p for p in PROVINCIAS if p in df["provincia"].dropna().unique()] + sorted(
            p for p in df["provincia"].dropna().unique() if p not in PROVINCIAS)
        sel_prov = columnas[1].multiselect(
            "Provincia", provincias_disp, default=[p for p in guardados.get("provincia") or [] if p in provincias_disp],
            placeholder="Todas", key=f"{pagina}_provincia", on_change=_guardar, args=("provincia", f"{pagina}_provincia"))
        if sel_prov:
            filtrado = filtrado[filtrado["provincia"].isin(sel_prov)]
            activos.append(", ".join(sel_prov))

        base_regional = df[df["provincia"].isin(sel_prov)] if sel_prov else df
        regionales_disp = _ordenar_regionales(base_regional["regional"].dropna().unique().tolist())
        sel_reg = columnas[2].multiselect(
            "Regional", regionales_disp,
            default=[r for r in guardados.get("regional") or [] if r in regionales_disp],
            placeholder="Todas las regionales", key=f"{pagina}_regional", on_change=_guardar,
            args=("regional", f"{pagina}_regional"))
        if sel_reg:
            filtrado = filtrado[filtrado["regional"].isin(sel_reg)]
            activos.append(f"{len(sel_reg)} regional(es)" if len(sel_reg) > 2 else ", ".join(sel_reg))

        calidades_disp = calidades_presentes(df)
        sel_cal = columnas[3].multiselect(
            "Calidad", calidades_disp, default=[c for c in guardados.get("calidad") or [] if c in calidades_disp],
            placeholder="Todas", key=f"{pagina}_calidad", on_change=_guardar, args=("calidad", f"{pagina}_calidad"))
        if sel_cal:
            filtrado = filtrado[filtrado["calidad"].isin(sel_cal)]
            activos.append("Calidad " + ", ".join(sel_cal))

        if incluir_tipo:
            tipos_disp = [t for t in TIPOS_REGISTRO if t in df["tipo_registro"].unique() and t != "Faltante"]
            sel_tipo = columnas[4].multiselect(
                "Tipo de registro", tipos_disp, default=[t for t in guardados.get("tipo") or [] if t in tipos_disp],
                placeholder="Todos", key=f"{pagina}_tipo", on_change=_guardar, args=("tipo", f"{pagina}_tipo"))
            if sel_tipo:
                filtrado = filtrado[filtrado["tipo_registro"].isin(sel_tipo)]
                activos.append(", ".join(sel_tipo))

        columnas[5].button("", icon=":material/filter_alt_off:", help="Restablecer filtros", key=f"{pagina}_reset",
                           on_click=_restablecer, args=(pagina, nombres), width="stretch")
    return filtrado, " · ".join(activos)
