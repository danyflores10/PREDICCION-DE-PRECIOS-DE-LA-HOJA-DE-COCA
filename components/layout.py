"""Elementos de diseño compartidos: estilos, barra superior, encabezados, avisos y barra lateral.

Los bloques con iconos SVG se renderizan con ``st.markdown(..., unsafe_allow_html=True)``
porque ``st.html`` sanitiza con un perfil que elimina los SVG. Todo texto variable
(nombres de archivos, valores del dataset) se escapa con :func:`e` antes de insertarse.
"""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

from components.icons import icono
from utils.config import APP_DISCLAIMER, APP_NAME, APP_SUBTITLE, APP_VERSION, CSS_FILE, LOGO_ICON_SM_FILE
from utils.marca import css_logo_lateral, data_uri
from utils.formatters import fmt_fecha, fmt_int, fmt_pct

CLAVE_NAVEGACION = "_nav_actual"


def e(texto) -> str:
    """Escapa texto para insertarlo de forma segura en HTML."""
    return html.escape(str(texto)) if texto is not None else ""


def bloque_html(contenido: str) -> None:
    """Inserta un bloque HTML propio (compactado en una línea para que Markdown no lo altere)."""
    compacto = " ".join(linea.strip() for linea in contenido.splitlines() if linea.strip())
    st.markdown(compacto, unsafe_allow_html=True)


def cargar_estilos() -> None:
    """Inyecta la hoja de estilos personalizada."""
    try:
        css = CSS_FILE.read_text(encoding="utf-8")
    except OSError:
        css = ""
    st.html(f"<style>{css}{css_logo_lateral()}</style>")


def registrar_navegacion(seccion: str, pagina: str) -> None:
    """Guarda la sección y la página activas para construir las migas de pan del encabezado."""
    st.session_state[CLAVE_NAVEGACION] = {"seccion": seccion, "pagina": pagina}


def tarjeta(clave: str, borde: bool = True):
    """Contenedor con aspecto de tarjeta (fondo de superficie, borde suave y sombra)."""
    return st.container(border=borde, key=f"card_{clave}")


def contenedor(clave: str):
    """Contenedor sin estilo de tarjeta (clave «ac_*»), para composiciones propias como el héroe."""
    return st.container(key=f"ac_{clave}")


def encabezado_app(meta: dict | None, df: pd.DataFrame | None) -> None:
    """Barra superior con la marca del sistema y el estado del dataset activo."""
    chips = []
    if meta and df is not None and not df.empty:
        origenes = set(df["origen_dato"].dropna().unique())
        if origenes == {"Real"}:
            chips.append(f'<span class="ac-chip ac-chip-real">{icono("shield_check", 15)} Datos reales</span>')
        elif "Real" in origenes:
            chips.append(f'<span class="ac-chip ac-chip-sim">{icono("alert", 15)} Datos de origen mixto</span>')
        chips.append(f'<span class="ac-chip">{icono("database", 15)} {fmt_int(len(df))} registros</span>')
        if df["fecha"].notna().any():
            chips.append(f'<span class="ac-chip">{icono("calendar", 15)} '
                         f'{df["fecha"].min():%Y} – {df["fecha"].max():%Y}</span>')
    chips.append(f'<span class="ac-chip ac-chip-grad">{icono("workflow", 15)} v{e(APP_VERSION)} · CRISP-DM</span>')
    bloque_html(f"""
<div class="ac-topbar">
  <div class="ac-top-brand">
    <div class="ac-top-logo"><img src="{data_uri(LOGO_ICON_SM_FILE)}" alt="Logotipo de ADEPCOCA"></div>
    <div>
      <div class="ac-top-title">ADEPCOCA <span>Analytics</span></div>
      <div class="ac-top-sub">{e(APP_SUBTITLE)}</div>
    </div>
  </div>
  <div class="ac-top-actions">{''.join(chips)}</div>
</div>""")


def encabezado_pagina(titulo: str, descripcion: str, nombre_icono: str = "bar_chart",
                      chips: list[tuple[str, str]] | None = None) -> None:
    """Migas de pan, título de la página con icono y descripción breve.

    ``chips`` admite pares (icono, texto) que se muestran a la derecha (por ejemplo, el periodo).
    """
    nav = st.session_state.get(CLAVE_NAVEGACION) or {}
    migas = [f'{icono("home", 14)} Inicio']
    if nav.get("seccion"):
        migas.append(e(nav["seccion"]))
    migas.append(f"<b>{e(titulo)}</b>")
    separador = icono("chevron_right", 13)
    lateral = ""
    if chips:
        lateral = '<div class="ac-page-side">' + "".join(
            f'<span class="ac-chip">{icono(ic, 15)} {e(txt)}</span>' for ic, txt in chips) + "</div>"
    bloque_html(f"""
<div class="ac-page-head">
  <div>
    <div class="ac-breadcrumb">{separador.join(migas)}</div>
    <div class="ac-page-title">
      <div class="ac-page-icon">{icono(nombre_icono, 24)}</div>
      <div><div class="ac-page-h">{e(titulo)}</div><div class="ac-page-p">{e(descripcion)}</div></div>
    </div>
  </div>
  {lateral}
</div>""")


def seccion(titulo: str, nota: str | None = None, nombre_icono: str | None = None) -> None:
    """Encabezado de sección con icono."""
    icono_html = f'<span class="ac-section-icon">{icono(nombre_icono, 17)}</span>' if nombre_icono else ""
    nota_html = f'<span class="ac-section-nota">{e(nota)}</span>' if nota else ""
    bloque_html(f'<div class="ac-section">{icono_html}<span class="ac-section-h">{e(titulo)}</span>{nota_html}</div>')


def cabecera_tarjeta(titulo: str, subtitulo: str | None = None, nombre_icono: str | None = None,
                     leyenda: list[tuple[str, str, str]] | None = None, insignia: str | None = None) -> None:
    """Cabecera de una tarjeta de gráfico: icono, título, subtítulo, leyenda e insignia opcional.

    ``leyenda`` es una lista de (nombre, color, forma) con forma 'cuadro', 'punto', 'linea',
    'discontinua' o 'banda'. La leyenda reproduce la forma de la marca del gráfico.
    """
    icono_html = f'<span class="ac-ch-icon">{icono(nombre_icono, 20)}</span>' if nombre_icono else ""
    sub_html = f'<div class="ac-ch-sub">{e(subtitulo)}</div>' if subtitulo else ""
    derecha = []
    if leyenda:
        items = "".join(f'<span class="ac-legend-item"><i class="{e(forma)}" style="--c:{e(color)}"></i>{e(nombre)}</span>'
                        for nombre, color, forma in leyenda)
        derecha.append(f'<div class="ac-legend">{items}</div>')
    if insignia:
        derecha.append(f'<span class="ac-insignia">{e(insignia)}</span>')
    derecha_html = f'<div class="ac-ch-right">{"".join(derecha)}</div>' if derecha else ""
    bloque_html(f"""
<div class="ac-ch">
  <div class="ac-ch-left">{icono_html}<div><div class="ac-ch-title">{e(titulo)}</div>{sub_html}</div></div>
  {derecha_html}
</div>""")


def interpretacion(texto: str, titulo: str = "Interpretación estadística") -> None:
    """Caja con la interpretación estadística de un resultado."""
    if not texto:
        return
    bloque_html(f"""
<div class="ac-interp">
  <span class="ac-interp-icon">{icono("lightbulb", 16)}</span>
  <div><span class="ac-interp-title">{e(titulo)}</span>{e(texto)}</div>
</div>""")


def banner(texto: str, tipo: str = "sim", titulo: str | None = None, nombre_icono: str | None = None) -> None:
    """Aviso destacado. Tipos: 'sim' (advertencia), 'real' (verificado) y 'edu' (informativo)."""
    icono_por_tipo = {"sim": "flask", "real": "shield_check", "edu": "school"}
    titulo_html = f'<span class="ac-banner-title">{e(titulo)}</span>' if titulo else ""
    bloque_html(f"""
<div class="ac-banner {e(tipo)}">
  <span class="ac-banner-icon">{icono(nombre_icono or icono_por_tipo.get(tipo, "info"), 19)}</span>
  <div>{titulo_html}{e(texto)}</div>
</div>""")


def aviso_origen(df: pd.DataFrame | None) -> None:
    """Avisa cuando el dataset activo incluye registros declarados como reales (solos o junto con otros)."""
    if df is None or df.empty:
        return
    conteo = df["origen_dato"].value_counts()
    reales = int(conteo.get("Real", 0))
    otros = int(conteo.sum()) - reales
    if reales and otros:
        banner(f"El dataset combina {fmt_int(reales)} registros declarados como reales y {fmt_int(otros)} de otro "
               "origen. Para no mezclarlos, utilice el filtro «Tipo de registro» y analice cada grupo por separado.",
               "sim", "Registros de distinto origen en el mismo dataset", "alert")
    elif reales:
        banner("Los registros fueron declarados como reales por el usuario al importarlos. Verifique siempre la "
               "fuente y la fecha de corte antes de citar los resultados.", "real", "Registros declarados como reales")


def barra_lateral(meta: dict | None, df: pd.DataFrame | None) -> None:
    """Tarjeta del dataset activo en la barra lateral (con barra de registros válidos)."""
    with st.sidebar:
        if meta and df is not None and not df.empty:
            validos = int(df["es_valido"].sum())
            pct_validos = validos / len(df) * 100 if len(df) else 0.0
            nombre = meta.get("nombre", "—")
            filas = [
                ("Registros", fmt_int(len(df))),
                ("Válidos", fmt_int(validos)),
                ("Periodo", f"{df['fecha'].min():%m/%Y} – {df['fecha'].max():%m/%Y}" if df["fecha"].notna().any() else "—"),
                ("Cargado", fmt_fecha(meta.get("fecha_carga"), con_hora=True)),
            ]
            filas_html = "".join(f'<div class="ac-side-row"><span>{e(k)}</span><span title="{e(v)}">{e(v)}</span></div>'
                                 for k, v in filas)
            bloque_html(f"""
<div class="ac-side-card">
  <div class="ac-side-head">
    <span class="ac-side-icon">{icono("database", 19)}</span>
    <div style="min-width:0"><div class="ac-side-kicker">Dataset activo</div>
      <div class="ac-side-name" title="{e(nombre)}">{e(nombre)}</div></div>
  </div>
  <div class="ac-side-pct"><span>Registros válidos</span><b>{e(fmt_pct(pct_validos))}</b></div>
  <div class="ac-stripes" role="img" aria-label="Registros válidos: {e(fmt_pct(pct_validos))}">
    <span style="--pct:{pct_validos:.1f}%"></span></div>
  <div class="ac-side-rows">{filas_html}</div>
</div>""")
            with st.container(key="ac_btns_lateral"):
                st.page_link("views/dataset.py", label="Cambiar dataset", icon=":material/swap_horiz:",
                             width="stretch")
            bloque_html(f"""
<div class="ac-side-foot">
  <b>Modo claro u oscuro:</b> menú ⋮ (esquina superior derecha) › Settings › App theme.<br>
  {e(APP_NAME)} v{e(APP_VERSION)} · Metodología CRISP-DM
</div>""")


def pie_pagina() -> None:
    """Pie de página con aviso académico."""
    bloque_html(f"""
<div class="ac-footer">
  <span><b>{e(APP_NAME)}</b> v{e(APP_VERSION)} · Python · Streamlit · Plotly · Scikit-learn</span>
  <span>{e(APP_DISCLAIMER)}</span>
</div>""")


def tarjeta_html(titulo: str, cuerpo_html: str, numero: str | None = None, nombre_icono: str | None = None) -> str:
    """Marcado de una tarjeta informativa (para componer rejillas con :func:`bloque_html`)."""
    cabeza = ""
    if numero:
        cabeza = f'<span class="ac-card-num">{e(numero)}</span>'
    elif nombre_icono:
        cabeza = f'<span class="ac-kpi-icon">{icono(nombre_icono, 18)}</span>'
    return (f'<div class="ac-card"><div class="ac-card-head">{cabeza}<span class="ac-card-h">{e(titulo)}</span></div>'
            f'{cuerpo_html}</div>')


def parrafo(texto: str) -> str:
    """Párrafo para el cuerpo de una tarjeta (texto escapado)."""
    return f'<div class="ac-p">{e(texto)}</div>'


def sin_datos(mensaje: str = "No hay datos para la selección actual. Ajuste los filtros.") -> None:
    """Mensaje estándar cuando no hay información suficiente (nunca se inventan resultados)."""
    st.info(mensaje, icon=":material/info:")
