"""Gráficos interactivos (Plotly) con el estilo violeta del sistema, adaptables al tema claro u oscuro.

Todos los gráficos incluyen unidades en los ejes, información emergente, zoom,
desplazamiento y descarga como imagen PNG (barra de herramientas de Plotly).
Reglas de diseño aplicadas: un solo eje Y por gráfico, rejilla de línea fina
continua, líneas de 2 px, marcadores ≥ 8 px con anillo del color de la superficie,
áreas con relleno tenue en degradado y etiquetas de valor solo donde aportan.
No se dibujan gráficos cuando no hay datos suficientes.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from components.layout import interpretacion
from services.stats_service import regresion_simple
from utils.config import (
    COLOR_MODELO,
    COLOR_NEUTRO,
    DIVERGENTE_MEDIO_CLARO,
    DIVERGENTE_MEDIO_OSCURO,
    DIVERGENTE_NEG,
    DIVERGENTE_POS,
    ESTADO_COLOR,
    MARCADOR_MODELO,
    MAX_PUNTOS_DISPERSION,
    MESES_CORTOS,
    ORDEN_MODELOS,
    SECUENCIAL_CLARO,
    SECUENCIAL_OSCURO,
    SEMILLA,
    SERIES,
    SUPERFICIE_CLARA,
    SUPERFICIE_OSCURA,
    TRAZO_MODELO,
)
from utils.formatters import fmt_num

FUENTE = "Inter, 'Segoe UI', system-ui, -apple-system, sans-serif"
GRID = "rgba(128,128,128,0.14)"
EJE = "rgba(128,128,128,0.40)"
DIA_MS = 86_400_000
FORMATO_FECHAS = [
    dict(dtickrange=[None, DIA_MS * 27], value="%d/%m/%Y"),
    dict(dtickrange=[DIA_MS * 27, "M12"], value="%m/%Y"),
    dict(dtickrange=["M12", None], value="%Y"),
]


def config_plotly(nombre_archivo: str) -> dict:
    """Configuración de la barra de herramientas (zoom, desplazamiento y descarga PNG)."""
    return {
        "displaylogo": False,
        "responsive": True,
        "scrollZoom": False,
        "modeBarButtonsToRemove": ["lasso2d", "select2d", "autoScale2d"],
        "toImageButtonOptions": {"format": "png", "filename": nombre_archivo, "scale": 2},
    }


def tema_oscuro() -> bool:
    """Indica si el tema activo de la aplicación es oscuro."""
    try:
        return st.context.theme.type == "dark"
    except Exception:  # fuera del entorno de Streamlit
        return False


def superficie() -> str:
    """Color de la superficie de las tarjetas (para separadores y anillos de 2 px)."""
    return SUPERFICIE_OSCURA if tema_oscuro() else SUPERFICIE_CLARA


def escala_secuencial() -> list[list]:
    """Escala de un solo tono (violeta) seleccionada para el tema activo."""
    pasos = SECUENCIAL_OSCURO if tema_oscuro() else SECUENCIAL_CLARO
    return [[i / (len(pasos) - 1), c] for i, c in enumerate(pasos)]


def escala_divergente() -> list[list]:
    """Escala divergente azul ↔ gris neutro ↔ rojo."""
    medio = DIVERGENTE_MEDIO_OSCURO if tema_oscuro() else DIVERGENTE_MEDIO_CLARO
    return [[0.0, DIVERGENTE_NEG], [0.5, medio], [1.0, DIVERGENTE_POS]]


def rgba(color_hex: str, alfa: float) -> str:
    """Convierte un color hexadecimal a rgba con transparencia."""
    c = color_hex.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return f"rgba({r},{g},{b},{alfa})"


def color_texto(fondo_hex: str) -> str:
    """Tinta legible para un texto dentro de un relleno: blanca o casi negra según el contraste WCAG."""
    c = fondo_hex.lstrip("#")
    canales = [int(c[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lineal = [v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in canales]
    luminancia = 0.2126 * lineal[0] + 0.7152 * lineal[1] + 0.0722 * lineal[2]
    contraste_blanco = 1.05 / (luminancia + 0.05)
    contraste_oscuro = (luminancia + 0.05) / (0.0125 + 0.05)
    return "#FFFFFF" if contraste_blanco >= contraste_oscuro else "#1E1B2E"


def etiqueta_mes(periodo) -> str:
    """Etiqueta 'Ene 2024' para un periodo mensual."""
    ts = pd.Timestamp(periodo)
    return f"{MESES_CORTOS[ts.month - 1]} {ts.year}"


def _filas_leyenda(fig: go.Figure, ancho_disponible: float = 470.0) -> int:
    """Estima cuántas filas ocupará la leyenda horizontal para reservar espacio sobre el gráfico."""
    nombres = [str(t.name) for t in fig.data if t.name and t.showlegend is not False]
    if not nombres:
        return 1
    ancho = sum(len(n) * 6.7 + 46 for n in nombres)
    return max(1, int(np.ceil(ancho / ancho_disponible)))


def estilo(fig: go.Figure, titulo: str | None, subtitulo: str | None = None, eje_x: str | None = None,
           eje_y: str | None = None, altura: int = 400, leyenda: bool = True, hover: str = "closest",
           fechas: bool = False) -> go.Figure:
    """Aplica el estilo común: título opcional, ejes con unidades, leyenda superior y rejilla discreta.

    Con ``titulo=None`` el gráfico no lleva título propio (se usa dentro de una tarjeta con cabecera).
    """
    margen_sup = 10
    titulo_cfg: dict = dict(text="")
    if titulo:
        texto = f"<b>{titulo}</b>"
        if subtitulo:
            texto += f"<br><span style='font-size:12px;font-weight:400;opacity:0.72'>{subtitulo}</span>"
        margen_sup = 46 + (18 if subtitulo else 0)
        titulo_cfg = dict(text=texto, x=0.012, xanchor="left", xref="container", y=1.0, yref="container",
                          yanchor="top", pad=dict(t=12), font=dict(size=15))
    if leyenda:
        margen_sup += 24 * _filas_leyenda(fig) + 8
    fig.update_layout(
        title=titulo_cfg,
        height=altura,
        margin=dict(l=8, r=12, t=margen_sup, b=8),
        font=dict(family=FUENTE, size=12),
        showlegend=leyenda,
        legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="left", x=0, title_text="",
                    font=dict(size=11.5), bgcolor="rgba(0,0,0,0)"),
        hovermode=hover,
        separators=",.",
        hoverlabel=dict(font_family=FUENTE, font_size=12, align="left"),
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        barcornerradius=6,
        bargap=0.30,
    )
    fig.update_xaxes(title_text=eje_x, showgrid=False, showline=True, linecolor=EJE, ticks="outside",
                     tickcolor=EJE, ticklen=4, zeroline=False, automargin=True)
    fig.update_yaxes(title_text=eje_y, showgrid=True, gridcolor=GRID, gridwidth=1, zeroline=False,
                     showline=False, automargin=True)
    if fechas:
        fig.update_xaxes(tickformatstops=FORMATO_FECHAS, hoverformat="%d/%m/%Y")
    return fig


def selector_rango(fig: go.Figure) -> None:
    """Botones de rango temporal (1, 3, 5 años o todo) en la esquina superior derecha."""
    fig.update_xaxes(rangeselector=dict(
        buttons=[dict(count=1, label="1 a", step="year", stepmode="backward"),
                 dict(count=3, label="3 a", step="year", stepmode="backward"),
                 dict(count=5, label="5 a", step="year", stepmode="backward"),
                 dict(step="all", label="Todo")],
        x=1, xanchor="right", y=1.01, yanchor="bottom", font=dict(size=11),
        bgcolor=rgba(SERIES[0], 0.08), activecolor=rgba(SERIES[0], 0.30), bordercolor=rgba(SERIES[0], 0.20),
        borderwidth=1))


def mostrar(fig: go.Figure | None, clave: str, texto: str | None = None,
            titulo_interp: str = "Interpretación estadística") -> None:
    """Renderiza el gráfico con la configuración común y, opcionalmente, su interpretación."""
    if fig is None:
        st.info("No hay información suficiente para construir este gráfico.", icon=":material/info:")
        return
    st.plotly_chart(fig, theme="streamlit", config=config_plotly(clave), key=f"g_{clave}", width="stretch")
    if texto:
        interpretacion(texto, titulo_interp)


def _area_degradada(fig: go.Figure, x, y, color: str, nombre: str, customdata=None, hovertemplate: str | None = None,
                    ancho: float = 2.2, alfa: float = 0.24) -> None:
    """Línea con relleno en degradado vertical hasta una base invisible próxima al mínimo (no fuerza el cero)."""
    valores = pd.to_numeric(pd.Series(y), errors="coerce")
    minimo, maximo = float(valores.min()), float(valores.max())
    base = minimo - 0.06 * ((maximo - minimo) or 1.0)
    fig.add_trace(go.Scatter(x=x, y=[base] * len(valores), mode="lines", line=dict(width=0), hoverinfo="skip",
                             showlegend=False, name=f"{nombre} (base)"))
    fig.add_trace(go.Scatter(
        x=x, y=valores, name=nombre, mode="lines", line=dict(color=color, width=ancho, shape="spline", smoothing=0.4),
        fill="tonexty", fillcolor=rgba(color, 0.10),
        fillgradient=dict(type="vertical", colorscale=[[0.0, rgba(color, 0.0)], [1.0, rgba(color, alfa)]]),
        customdata=customdata, hovertemplate=hovertemplate, connectgaps=False))


# ---------------------------------------------------------------------------
# Series temporales
# ---------------------------------------------------------------------------
def serie_temporal(serie: pd.DataFrame, titulo: str | None, eje_y: str = "Precio medio (Bs/lb)", unidad: str = "Bs/lb",
                   nombre: str = "Precio medio mensual", color: str = SERIES[0], subtitulo: str | None = None,
                   media_movil: int | None = 12, altura: int = 420, selector: bool = True) -> go.Figure | None:
    """Serie mensual con relleno en degradado, media móvil opcional y selector de rango."""
    if serie is None or serie.empty or serie["valor"].notna().sum() < 2:
        return None
    s = serie.copy()
    s["etiqueta"] = s["periodo"].map(etiqueta_mes)
    n_obs = s["n_obs"] if "n_obs" in s else pd.Series(np.nan, index=s.index)
    fig = go.Figure()
    _area_degradada(fig, s["periodo"], s["valor"], color, nombre,
                    customdata=[[etq, float(n)] for etq, n in zip(s["etiqueta"], n_obs)],
                    hovertemplate=f"<b>%{{customdata[0]}}</b><br>{nombre}: %{{y:,.2f}} {unidad}"
                                  "<br>Observaciones: %{customdata[1]:,.0f}<extra></extra>")
    if media_movil and s["valor"].notna().sum() >= media_movil:
        mm = s["valor"].rolling(media_movil, min_periods=media_movil).mean()
        fig.add_trace(go.Scatter(
            x=s["periodo"], y=mm, name=f"Media móvil {media_movil} meses", mode="lines",
            line=dict(color=SERIES[2], width=2), customdata=s["etiqueta"],
            hovertemplate=f"Media móvil {media_movil} m: %{{y:,.2f}} {unidad}<extra></extra>"))
    visibles = [t for t in fig.data if t.showlegend is not False]
    estilo(fig, titulo, subtitulo, "Periodo", eje_y, altura, leyenda=len(visibles) > 1, hover="x unified", fechas=True)
    if selector:
        selector_rango(fig)
    return fig


def lineas_por_grupo(df: pd.DataFrame, x: str, y: str, grupo: str, titulo: str | None, eje_x: str, eje_y: str,
                     unidad: str = "Bs/lb", colores: dict[str, str] | None = None, orden: list[str] | None = None,
                     subtitulo: str | None = None, fechas: bool = False, altura: int = 400,
                     ordenar: bool = True) -> go.Figure | None:
    """Varias series (una por grupo) con color fijo por entidad.

    Con ``ordenar=False`` se respeta el orden de las filas (útil para ejes categóricos como los meses).
    """
    if df is None or df.empty:
        return None
    grupos = orden or sorted(df[grupo].dropna().unique().tolist())
    fig = go.Figure()
    anillo = superficie()
    for i, g in enumerate(grupos):
        sub = df[df[grupo] == g]
        sub = sub.sort_values(x) if ordenar else sub
        if sub.empty:
            continue
        color = (colores or {}).get(g, SERIES[i % len(SERIES)])
        etiquetas = sub[x].map(etiqueta_mes) if fechas else sub[x].astype(str)
        fig.add_trace(go.Scatter(
            x=sub[x], y=sub[y], name=str(g), mode="lines+markers" if len(sub) <= 24 else "lines",
            line=dict(color=color, width=2), marker=dict(size=8, line=dict(width=2, color=anillo)),
            customdata=etiquetas,
            hovertemplate=f"<b>{g}</b> · %{{customdata}}<br>{eje_y}: %{{y:,.2f}}<extra></extra>"))
    estilo(fig, titulo, subtitulo, eje_x, eje_y, altura, leyenda=True, hover="closest", fechas=fechas)
    return fig


def estadisticas_anuales(anual: pd.DataFrame, titulo: str | None = "Comparación de estadísticas anuales",
                         unidad: str = "Bs/lb") -> go.Figure | None:
    """Media y mediana anual con banda P10–P90."""
    if anual is None or anual.empty:
        return None
    a = anual.sort_values("anio")
    x = a["anio"].astype(str)
    anillo = superficie()
    fig = go.Figure()
    if {"p10", "p90"}.issubset(a.columns):
        fig.add_trace(go.Scatter(x=x, y=a["p90"], mode="lines", line=dict(width=0), hoverinfo="skip",
                                 showlegend=False, name="P90"))
        fig.add_trace(go.Scatter(x=x, y=a["p10"], mode="lines", line=dict(width=0), fill="tonexty",
                                 fillcolor=rgba(SERIES[0], 0.12), name="Rango P10 – P90",
                                 customdata=a["p90"],
                                 hovertemplate=f"P10: %{{y:,.2f}} · P90: %{{customdata:,.2f}} {unidad}<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=a["media"], name="Media", mode="lines+markers",
                             line=dict(color=SERIES[0], width=2), marker=dict(size=8, line=dict(width=2, color=anillo)),
                             hovertemplate=f"Media: %{{y:,.2f}} {unidad}<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=a["mediana"], name="Mediana", mode="lines+markers",
                             line=dict(color=SERIES[1], width=2),
                             marker=dict(size=9, symbol="diamond", line=dict(width=2, color=anillo)),
                             hovertemplate=f"Mediana: %{{y:,.2f}} {unidad}<extra></extra>"))
    estilo(fig, titulo, "Media, mediana y rango entre los percentiles 10 y 90" if titulo else None, "Año",
           f"Precio ({unidad})", 400, hover="x unified")
    return fig


# ---------------------------------------------------------------------------
# Barras
# ---------------------------------------------------------------------------
def barras(df: pd.DataFrame, x: str, y: str, titulo: str | None, eje_x: str, eje_y: str, formato: str = ",.2f",
           unidad: str = "", color: str = SERIES[0], horizontal: bool = False, subtitulo: str | None = None,
           resaltar: str | None = None, texto: bool = False, altura: int = 400, opacidad: pd.Series | None = None,
           hover_extra: str = "") -> go.Figure | None:
    """Gráfico de barras de una sola serie (un color; opcionalmente se resalta una categoría)."""
    if df is None or df.empty:
        return None
    colores = [color if (resaltar is None or str(v) == str(resaltar)) else rgba(color, 0.35)
               for v in (df[y] if horizontal else df[x])]
    if opacidad is not None:
        colores = [rgba(color, float(o)) for o in opacidad]
    eje_cat, eje_val = (df[y], df[x]) if horizontal else (df[x], df[y])
    fig = go.Figure(go.Bar(
        x=eje_val if horizontal else eje_cat, y=eje_cat if horizontal else eje_val,
        orientation="h" if horizontal else "v", marker=dict(color=colores),
        text=[f"{fmt_num(v, 2 if 'f' in formato else 0)}" for v in eje_val] if texto else None,
        textposition="outside" if texto else None, cliponaxis=False,
        hovertemplate=(f"<b>%{{{'y' if horizontal else 'x'}}}</b><br>{eje_x if horizontal else eje_y}: "
                       f"%{{{'x' if horizontal else 'y'}:{formato}}} {unidad}{hover_extra}<extra></extra>")))
    estilo(fig, titulo, subtitulo, eje_x, eje_y, altura, leyenda=False)
    if horizontal:
        fig.update_yaxes(showgrid=False, type="category", autorange="reversed")
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
    else:
        fig.update_xaxes(type="category")
    return fig


def barras_agrupadas(df: pd.DataFrame, cat: str, valores: list[str], nombres: list[str], titulo: str | None,
                     eje_cat: str, eje_val: str, formato: str = ",.3f", horizontal: bool = True,
                     subtitulo: str | None = None, altura: int = 420) -> go.Figure | None:
    """Barras agrupadas (una serie por medida) con leyenda."""
    if df is None or df.empty:
        return None
    fig = go.Figure()
    for i, (col, nombre) in enumerate(zip(valores, nombres)):
        fig.add_trace(go.Bar(
            x=df[col] if horizontal else df[cat], y=df[cat] if horizontal else df[col], name=nombre,
            orientation="h" if horizontal else "v", marker_color=SERIES[i % len(SERIES)],
            hovertemplate=f"<b>%{{{'y' if horizontal else 'x'}}}</b><br>{nombre}: "
                          f"%{{{'x' if horizontal else 'y'}:{formato}}}<extra></extra>"))
    estilo(fig, titulo, subtitulo, eje_val if horizontal else eje_cat, eje_cat if horizontal else eje_val, altura)
    fig.update_layout(barmode="group", bargap=0.28, bargroupgap=0.08)
    if horizontal:
        fig.update_yaxes(showgrid=False, autorange="reversed")
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig


def barras_pista(df: pd.DataFrame, cat: str, columnas: list[str], nombres: list[str], colores: list[str],
                 titulo: str | None = None, eje_y: str = "", unidad: str = "Bs/lb", formato: str = ",.2f",
                 subtitulo: str | None = None, etiquetar_ultimo: bool = True, altura: int = 380,
                 eje_x: str | None = None, etiquetas_eje: list[str] | None = None) -> go.Figure | None:
    """Barras agrupadas sobre una «pista» tenue de altura completa; se etiqueta solo el último grupo."""
    if df is None or df.empty or not columnas:
        return None
    categorias = df[cat].astype(str).tolist()
    n = len(columnas)
    total = 0.78
    franja = total / n
    tope = float(np.nanmax(df[columnas].to_numpy(dtype=float))) * 1.14
    fig = go.Figure()
    for i, (col, nombre, color) in enumerate(zip(columnas, nombres, colores)):
        desplazamiento = -total / 2 + i * franja + franja * 0.07
        ancho = franja * 0.86
        fig.add_trace(go.Bar(x=categorias, y=[tope] * len(categorias), offset=desplazamiento, width=ancho,
                             marker=dict(color=rgba(color, 0.09)), hoverinfo="skip", showlegend=False,
                             name=f"{nombre} (pista)"))
        valores = pd.to_numeric(df[col], errors="coerce")
        textos = [""] * len(categorias)
        if etiquetar_ultimo and len(valores) and np.isfinite(valores.iloc[-1]):
            textos[-1] = fmt_num(valores.iloc[-1], 1)
        fig.add_trace(go.Bar(
            x=categorias, y=valores, offset=desplazamiento, width=ancho, name=nombre, marker=dict(color=color),
            text=textos, textposition="outside", textangle=0, textfont=dict(size=11), constraintext="none",
            cliponaxis=False, hovertemplate=f"{nombre}: %{{y:{formato}}} {unidad}<extra></extra>"))
    estilo(fig, titulo, subtitulo, eje_x, eje_y, altura, leyenda=True, hover="x unified")
    fig.update_layout(barmode="overlay")
    fig.update_xaxes(type="category", showline=False, ticks="", tickangle=0)
    if etiquetas_eje:
        fig.update_xaxes(tickmode="array", tickvals=categorias, ticktext=etiquetas_eje)
    fig.update_yaxes(range=[0, tope])
    return fig


def barras_progreso(df: pd.DataFrame, cat: str, valor: str, titulo: str | None = None, eje_x: str = "",
                    grupo: str | None = None, colores: dict[str, str] | None = None,
                    orden_grupos: list[str] | None = None, unidad: str = "Bs/lb", formato: str = ",.2f",
                    subtitulo: str | None = None, altura: int | None = None) -> go.Figure | None:
    """Barras horizontales sobre una pista tenue con el valor dentro de cada barra, coloreadas por grupo."""
    if df is None or df.empty:
        return None
    d = df.dropna(subset=[valor]).sort_values(valor, ascending=False)
    categorias = d[cat].astype(str).tolist()
    tope = float(d[valor].max()) * 1.08
    alto = altura or max(320, 30 * len(d) + 90)
    fig = go.Figure(go.Bar(y=categorias, x=[tope] * len(d), orientation="h", marker=dict(color="rgba(128,128,128,0.09)"),
                           hoverinfo="skip", showlegend=False, width=0.66, name="pista"))
    grupos = (orden_grupos or sorted(d[grupo].dropna().unique().tolist())) if grupo else [None]
    for i, g in enumerate(grupos):
        sub = d if g is None else d[d[grupo] == g]
        if sub.empty:
            continue
        color = (colores or {}).get(g, SERIES[i % len(SERIES)]) if g is not None else SERIES[0]
        fig.add_trace(go.Bar(
            y=sub[cat].astype(str), x=sub[valor], orientation="h", width=0.66, name=str(g) if g else valor,
            marker=dict(color=color), text=[fmt_num(v, 2) for v in sub[valor]], textposition="inside",
            insidetextanchor="end", textangle=0, textfont=dict(color=color_texto(color), size=11),
            showlegend=g is not None,
            hovertemplate=f"<b>%{{y}}</b>{' · ' + str(g) if g else ''}<br>%{{x:{formato}}} {unidad}<extra></extra>"))
    estilo(fig, titulo, subtitulo, eje_x, None, alto, leyenda=grupo is not None, hover="closest")
    fig.update_layout(barmode="overlay", uniformtext=dict(minsize=9, mode="hide"))
    fig.update_yaxes(type="category", categoryorder="array", categoryarray=categorias, autorange="reversed",
                     showgrid=False, ticks="")
    fig.update_xaxes(showgrid=True, gridcolor=GRID, range=[0, tope], showline=False)
    return fig


def indice_estacional(indices: pd.DataFrame, titulo: str | None = None, altura: int = 340) -> go.Figure | None:
    """Diferencia porcentual de cada mes respecto al promedio de su año (barras divergentes con base en cero)."""
    if indices is None or indices.empty:
        return None
    d = indices.sort_values("mes")
    colores = np.where(d["indice"] >= 0, DIVERGENTE_POS, DIVERGENTE_NEG)
    x = [MESES_CORTOS[int(m) - 1] for m in d["mes"]]
    fig = go.Figure(go.Bar(x=x, y=d["indice"], marker_color=colores, width=0.58,
                           hovertemplate="<b>%{x}</b><br>%{y:+,.2f} % respecto al promedio anual<extra></extra>"))
    estilo(fig, titulo, None, None, "Diferencia con el promedio anual (%)", altura, leyenda=False)
    fig.add_hline(y=0, line_width=1, line_color=EJE)
    fig.update_xaxes(type="category", showline=False, ticks="")
    return fig


def variaciones(serie: pd.DataFrame, columna: str, titulo: str | None, eje_x: str = "Periodo",
                fechas: bool = True, columna_x: str | None = None) -> go.Figure | None:
    """Barras de variación porcentual con color según el signo (divergente)."""
    if serie is None or serie.empty or serie[columna].notna().sum() == 0:
        return None
    s = serie.dropna(subset=[columna])
    colores = np.where(s[columna] >= 0, DIVERGENTE_POS, DIVERGENTE_NEG)
    col_x = columna_x or eje_x
    x = s["periodo"] if fechas else s[col_x]
    etiquetas = s["periodo"].map(etiqueta_mes) if fechas else s[col_x].astype(str)
    fig = go.Figure(go.Bar(x=x, y=s[columna], marker_color=colores, customdata=etiquetas,
                           hovertemplate="<b>%{customdata}</b><br>Variación: %{y:+,.2f} %<extra></extra>"))
    estilo(fig, titulo, "Barras rojas: aumento · Barras azules: disminución", eje_x, "Variación (%)", 380,
           leyenda=False, fechas=fechas)
    fig.add_hline(y=0, line_width=1, line_color=EJE)
    if not fechas:
        fig.update_xaxes(type="category")
    return fig


# ---------------------------------------------------------------------------
# Distribuciones
# ---------------------------------------------------------------------------
def histograma(serie: pd.Series, titulo: str | None, eje_x: str, unidad: str = "Bs/lb", bins: int | None = None,
               color: str = SERIES[0], subtitulo: str | None = None, altura: int = 400) -> go.Figure | None:
    """Histograma con líneas de media y mediana."""
    x = pd.to_numeric(serie, errors="coerce").dropna()
    if len(x) < 2:
        return None
    from services.stats_service import numero_clases_sturges

    k = bins or numero_clases_sturges(len(x))
    ancho = (x.max() - x.min()) / k if x.max() > x.min() else 1
    fig = go.Figure(go.Histogram(
        x=x, xbins=dict(start=float(x.min()), end=float(x.max()) + ancho * 1e-6, size=ancho),
        marker=dict(color=color, line=dict(width=0)), name="Frecuencia",
        hovertemplate=f"Intervalo: %{{x}} {unidad}<br>Frecuencia: %{{y:,}}<extra></extra>"))
    media, mediana = float(x.mean()), float(x.median())
    fig.add_vline(x=media, line=dict(color=SERIES[2], width=2))
    fig.add_vline(x=mediana, line=dict(color=SERIES[1], width=2, dash="dot"))
    fig.add_annotation(x=media, y=1, yref="paper", text=f"Media {fmt_num(media, 2)}", showarrow=False,
                       xanchor="left", yanchor="bottom", font=dict(size=11), xshift=4)
    fig.add_annotation(x=mediana, y=0.93, yref="paper", text=f"Mediana {fmt_num(mediana, 2)} (punteada)",
                       showarrow=False, xanchor="right", yanchor="bottom", font=dict(size=11), xshift=-4)
    estilo(fig, titulo, subtitulo or f"{k} clases (regla de Sturges) · n = {fmt_num(len(x), 0)}", eje_x,
           "Frecuencia (registros)", altura, leyenda=False)
    fig.update_layout(bargap=0.04, barcornerradius=3)
    return fig


def caja(df: pd.DataFrame, cat: str, valor: str, titulo: str | None, eje_cat: str, eje_val: str, unidad: str = "Bs/lb",
         orden: list[str] | None = None, colores: dict[str, str] | str | None = None, horizontal: bool = False,
         subtitulo: str | None = None, altura: int = 420, mostrar_media: bool = True) -> go.Figure | None:
    """Diagrama de caja por categoría (los atípicos se muestran como puntos)."""
    if df is None or df.empty or df[valor].notna().sum() < 5:
        return None
    categorias = orden or sorted(df[cat].dropna().unique().tolist())
    fig = go.Figure()
    for c in categorias:
        valores = df.loc[df[cat] == c, valor].dropna()
        if valores.empty:
            continue
        color = colores.get(c, SERIES[0]) if isinstance(colores, dict) else (colores or SERIES[0])
        kwargs = dict(x=valores, y=[str(c)] * len(valores)) if horizontal else dict(y=valores, x=[str(c)] * len(valores))
        fig.add_trace(go.Box(
            **kwargs, name=str(c), orientation="h" if horizontal else "v", boxmean=mostrar_media,
            marker=dict(color=color, size=4, opacity=0.55), line=dict(color=color, width=1.6),
            fillcolor=rgba(color, 0.20), boxpoints="outliers", showlegend=False,
            hoverinfo="x+y" if horizontal else "y"))
    estilo(fig, titulo, subtitulo or "Caja Q1–Q3, mediana, media (discontinua) y atípicos (puntos)",
           eje_val if horizontal else eje_cat, eje_cat if horizontal else eje_val, altura, leyenda=False)
    if horizontal:
        fig.update_yaxes(showgrid=False, autorange="reversed")
        fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig


def dona(etiquetas: list[str], valores: list[float], colores: list[str], centro_valor: str, centro_texto: str,
         titulo: str | None = None, altura: int = 340, unidad: str = "registros") -> go.Figure | None:
    """Gráfico de anillo (parte del todo, ≤ 6 segmentos) con el total en el centro y leyenda inferior."""
    if not valores or float(np.nansum(valores)) <= 0:
        return None
    fig = go.Figure(go.Pie(
        labels=etiquetas, values=valores, hole=0.66, sort=False, direction="clockwise",
        marker=dict(colors=colores, line=dict(color=superficie(), width=3)),
        texttemplate="%{percent:.1%}", textposition="outside", textfont=dict(size=12), automargin=True,
        hovertemplate=f"<b>%{{label}}</b><br>%{{value:,.0f}} {unidad}<br>%{{percent:.1%}}<extra></extra>"))
    fig.add_annotation(text=f"<b>{centro_valor}</b>", x=0.5, y=0.53, xref="paper", yref="paper", showarrow=False,
                       font=dict(size=24), yanchor="middle")
    fig.add_annotation(text=centro_texto, x=0.5, y=0.41, xref="paper", yref="paper", showarrow=False,
                       font=dict(size=12), yanchor="middle", opacity=0.75)
    estilo(fig, titulo, None, None, None, altura, leyenda=True)
    fig.update_layout(margin=dict(l=8, r=8, t=46 if titulo else 18, b=8),
                      legend=dict(orientation="h", yanchor="top", y=-0.04, xanchor="center", x=0.5))
    return fig


# ---------------------------------------------------------------------------
# Matrices y mapas de calor
# ---------------------------------------------------------------------------
def matriz_correlacion(matriz: pd.DataFrame, titulo: str | None, metodo: str = "Pearson",
                       etiquetas: dict[str, str] | None = None, altura: int = 440) -> go.Figure | None:
    """Mapa de calor divergente de una matriz de correlación (−1 a 1)."""
    if matriz is None or matriz.empty:
        return None
    nombres = [(etiquetas or {}).get(c, c) for c in matriz.columns]
    fig = go.Figure(go.Heatmap(
        z=matriz.to_numpy(), x=nombres, y=nombres, zmin=-1, zmax=1, colorscale=escala_divergente(),
        texttemplate="%{z:.2f}", textfont=dict(size=12), xgap=2, ygap=2,
        colorbar=dict(title=dict(text="r", side="right"), thickness=12, len=0.85),
        hovertemplate="<b>%{y}</b> vs <b>%{x}</b><br>Coeficiente: %{z:.3f}<extra></extra>"))
    estilo(fig, titulo, f"Coeficiente de {metodo} · azul: relación negativa · rojo: relación positiva",
           None, None, altura, leyenda=False)
    fig.update_xaxes(showline=False, ticks="", side="bottom")
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def mapa_calor(pivot: pd.DataFrame, titulo: str | None, unidad: str = "Bs/lb", eje_y: str = "Año",
               subtitulo: str | None = None, formato: str = ".1f") -> go.Figure | None:
    """Mapa de calor año × mes (escala secuencial de un solo tono)."""
    if pivot is None or pivot.empty:
        return None
    meses = [MESES_CORTOS[m - 1] for m in pivot.columns]
    filas = [str(i) for i in pivot.index]
    mostrar_texto = len(filas) <= 22
    fig = go.Figure(go.Heatmap(
        z=pivot.to_numpy(), x=meses, y=filas, colorscale=escala_secuencial(), xgap=2, ygap=2,
        texttemplate=f"%{{z:{formato}}}" if mostrar_texto else None, textfont=dict(size=10),
        colorbar=dict(title=dict(text=unidad, side="right"), thickness=12, len=0.9),
        hoverongaps=False,
        hovertemplate=f"<b>%{{x}} %{{y}}</b><br>Valor: %{{z:,.2f}} {unidad}<extra></extra>"))
    estilo(fig, titulo, subtitulo or "Celdas vacías: meses sin observaciones (no se rellenan)", "Mes", eje_y,
           max(380, 26 * len(filas) + 120), leyenda=False)
    fig.update_xaxes(showline=False, ticks="", side="top", title_standoff=6)
    fig.update_yaxes(showgrid=False, autorange="reversed", type="category")
    return fig


# ---------------------------------------------------------------------------
# Dispersión
# ---------------------------------------------------------------------------
def dispersion(df: pd.DataFrame, x: str, y: str, titulo: str | None, eje_x: str, eje_y: str,
               color_col: str | None = None, colores: dict[str, str] | None = None, orden: list[str] | None = None,
               tendencia: bool = True, subtitulo: str | None = None, altura: int = 440,
               max_puntos: int = MAX_PUNTOS_DISPERSION) -> tuple[go.Figure | None, dict]:
    """Diagrama de dispersión con línea de tendencia (mínimos cuadrados). Muestra si hay demasiados puntos."""
    datos = df[[c for c in {x, y, color_col} if c]].dropna(subset=[x, y])
    if len(datos) < 3:
        return None, {}
    total = len(datos)
    muestra = datos.sample(max_puntos, random_state=SEMILLA) if total > max_puntos else datos
    anillo = rgba(superficie(), 0.75)
    fig = go.Figure()
    if color_col and muestra[color_col].nunique() <= 6:
        grupos = orden or sorted(muestra[color_col].dropna().unique().tolist())
        for i, g in enumerate(grupos):
            sub = muestra[muestra[color_col] == g]
            color = (colores or {}).get(g, SERIES[i % len(SERIES)])
            fig.add_trace(go.Scattergl(
                x=sub[x], y=sub[y], mode="markers", name=str(g),
                marker=dict(size=8, color=rgba(color, 0.62), line=dict(width=1, color=anillo)),
                hovertemplate=f"<b>{g}</b><br>{eje_x}: %{{x:,.2f}}<br>{eje_y}: %{{y:,.2f}}<extra></extra>"))
    else:
        fig.add_trace(go.Scattergl(
            x=muestra[x], y=muestra[y], mode="markers", name="Observaciones",
            marker=dict(size=8, color=rgba(SERIES[0], 0.5), line=dict(width=1, color=anillo)),
            hovertemplate=f"{eje_x}: %{{x:,.2f}}<br>{eje_y}: %{{y:,.2f}}<extra></extra>"))
    ajuste = regresion_simple(datos[x], datos[y]) if tendencia else {}
    if ajuste:
        xs = np.linspace(datos[x].min(), datos[x].max(), 50)
        fig.add_trace(go.Scatter(
            x=xs, y=ajuste["intercepto"] + ajuste["pendiente"] * xs, mode="lines", name="Tendencia lineal (MCO)",
            line=dict(color=SERIES[2], width=2.4),
            hovertemplate=(f"ŷ = {fmt_num(ajuste['intercepto'], 3)} + {fmt_num(ajuste['pendiente'], 4)}·x"
                           f"<br>R² = {fmt_num(ajuste['r2'], 3)}<extra></extra>")))
    nota = subtitulo or ""
    if total > max_puntos:
        nota = (nota + " · " if nota else "") + (f"Se muestran {fmt_num(max_puntos, 0)} de {fmt_num(total, 0)} puntos "
                                                 "(muestra aleatoria); la tendencia usa todos")
    estilo(fig, titulo, nota or None, eje_x, eje_y, altura, leyenda=True)
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig, ajuste


# ---------------------------------------------------------------------------
# Calidad de datos
# ---------------------------------------------------------------------------
def calidad_dimensiones(resumen: dict, altura: int = 300) -> go.Figure | None:
    """Barras horizontales de las dimensiones de calidad (0-100 %) con nivel textual."""
    if not resumen or resumen.get("n", 0) == 0:
        return None
    from services.quality import nivel_calidad

    dims = ["Completitud", "Validez", "Unicidad", "Consistencia"]
    valores = [resumen["completitud"], resumen["validez"], resumen["unicidad"], resumen["consistencia"]]
    niveles = [nivel_calidad(v) for v in valores]
    colores = [ESTADO_COLOR[n[1]] for n in niveles]
    fig = go.Figure(go.Bar(
        x=valores, y=dims, orientation="h", marker_color=colores, width=0.6,
        text=[f"{fmt_num(v, 1)} % · {n[0]}" for v, n in zip(valores, niveles)], textposition="inside",
        insidetextanchor="end", textfont=dict(color=[color_texto(c) for c in colores], size=12),
        hovertemplate="<b>%{y}</b><br>%{x:,.2f} %<extra></extra>"))
    estilo(fig, "Calidad del dataset", "Registros que cumplen cada dimensión", "Porcentaje (%)",
           None, altura, leyenda=False)
    fig.update_xaxes(range=[0, 100], showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def faltantes(tabla: pd.DataFrame, titulo: str | None = "Datos faltantes por campo", altura: int = 340) -> go.Figure | None:
    """Porcentaje de valores faltantes por campo, con el conteo en la etiqueta."""
    if tabla is None or tabla.empty:
        return None
    fig = go.Figure(go.Bar(
        x=tabla["pct"], y=tabla["etiqueta"], orientation="h", marker_color=SERIES[3], width=0.6,
        text=[f"{fmt_num(p, 2)} % ({fmt_num(n, 0)})" for p, n in zip(tabla["pct"], tabla["faltantes"])],
        textposition="outside", cliponaxis=False,
        hovertemplate="<b>%{y}</b><br>Faltantes: %{x:,.3f} %<extra></extra>"))
    estilo(fig, titulo, "Porcentaje de registros sin valor (los faltantes no se rellenan automáticamente)",
           "Faltantes (%)", None, altura, leyenda=False)
    maximo = max(float(tabla["pct"].max()) * 1.35, 1)
    fig.update_xaxes(range=[0, maximo], showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


# ---------------------------------------------------------------------------
# Análisis temporal avanzado
# ---------------------------------------------------------------------------
def medias_moviles(serie: pd.DataFrame, ventanas: list[int], titulo: str | None = "Medias móviles descriptivas",
                   unidad: str = "Bs/lb") -> go.Figure | None:
    """Serie observada (tenue) y medias móviles seleccionadas."""
    if serie is None or serie.empty or serie["valor"].notna().sum() < 3:
        return None
    s = serie.copy()
    etiquetas = s["periodo"].map(etiqueta_mes)
    fig = go.Figure(go.Scatter(x=s["periodo"], y=s["valor"], name="Precio medio mensual", mode="lines",
                               line=dict(color=COLOR_NEUTRO, width=1.4), customdata=etiquetas,
                               hovertemplate=f"<b>%{{customdata}}</b><br>Observado: %{{y:,.2f}} {unidad}<extra></extra>"))
    for i, v in enumerate(ventanas):
        col = f"mm_{v}"
        if col not in s or s[col].notna().sum() == 0:
            continue
        fig.add_trace(go.Scatter(x=s["periodo"], y=s[col], name=f"Media móvil {v} meses", mode="lines",
                                 line=dict(color=SERIES[i % len(SERIES)], width=2.2), customdata=etiquetas,
                                 hovertemplate=f"MM {v}: %{{y:,.2f}} {unidad}<extra></extra>"))
    estilo(fig, titulo, "Promedios de ventanas completas; no se calculan sobre meses sin datos", "Periodo",
           f"Precio ({unidad})", 420, hover="x unified", fechas=True)
    return fig


def descomposicion(componentes: pd.DataFrame, multiplicativo: bool, unidad: str = "Bs/lb") -> go.Figure | None:
    """Descomposición en paneles: observado, tendencia, estacionalidad y residuo."""
    if componentes is None or componentes.empty:
        return None
    titulos = ["Serie observada", "Tendencia", "Componente estacional", "Residuo (componente irregular)"]
    fig = make_subplots(rows=4, cols=1, shared_xaxes=True, vertical_spacing=0.06, subplot_titles=titulos)
    colores = [COLOR_NEUTRO, SERIES[0], SERIES[1], SERIES[2]]
    unidades = [unidad, unidad, "factor" if multiplicativo else unidad, "factor" if multiplicativo else unidad]
    etiquetas = componentes["periodo"].map(etiqueta_mes)
    for i, col in enumerate(["observado", "tendencia", "estacional", "residuo"], start=1):
        if col == "residuo":
            fig.add_trace(go.Scatter(x=componentes["periodo"], y=componentes[col], mode="markers",
                                     marker=dict(size=5, color=colores[i - 1]), name=titulos[i - 1],
                                     customdata=etiquetas,
                                     hovertemplate=f"<b>%{{customdata}}</b><br>%{{y:,.3f}} {unidades[i - 1]}<extra></extra>"),
                          row=i, col=1)
            base = 1 if multiplicativo else 0
            fig.add_hline(y=base, line_width=1, line_color=EJE, row=i, col=1)
        else:
            fig.add_trace(go.Scatter(x=componentes["periodo"], y=componentes[col], mode="lines",
                                     line=dict(color=colores[i - 1], width=2), name=titulos[i - 1],
                                     customdata=etiquetas,
                                     hovertemplate=f"<b>%{{customdata}}</b><br>%{{y:,.3f}} {unidades[i - 1]}<extra></extra>"),
                          row=i, col=1)
    estilo(fig, "Descomposición de la serie temporal", "Modelo " + ("multiplicativo" if multiplicativo else "aditivo"),
           None, None, 760, leyenda=False, fechas=True)
    fig.update_annotations(font=dict(size=12), xanchor="left", x=0)
    return fig


# ---------------------------------------------------------------------------
# Pronóstico
# ---------------------------------------------------------------------------
LEYENDA_PRONOSTICO = [("Observado", SERIES[0], "cuadro"), ("Backtesting", SERIES[1], "discontinua"),
                      ("Estimación", SERIES[2], "punto"), ("IC 80 % / 95 %", SERIES[2], "banda")]


def pronostico(historico: pd.DataFrame, futuro: pd.DataFrame, titulo: str | None, unidad: str = "Bs/lb",
               meses_historia: int = 72, backtest: pd.DataFrame | None = None,
               modelo_backtest: str | None = None, altura: int = 460, selector: bool = True,
               leyenda: bool = True) -> go.Figure | None:
    """Histórico (área en degradado), estimación futura con marcadores y bandas de incertidumbre (80 % y 95 %)."""
    if historico is None or historico.empty or futuro is None or futuro.empty:
        return None
    h = historico.sort_values("periodo").tail(meses_historia)
    color_obs, color_est, color_bt = SERIES[0], SERIES[2], SERIES[1]
    anillo = superficie()
    fig = go.Figure()
    _area_degradada(fig, h["periodo"], h["y"], color_obs, "Observado", customdata=h["periodo"].map(etiqueta_mes),
                    hovertemplate=f"<b>%{{customdata}}</b><br>Observado: %{{y:,.2f}} {unidad}<extra></extra>")
    if {"li_95", "ls_95"}.issubset(futuro.columns):
        for li, ls, alfa, nombre in (("li_95", "ls_95", 0.10, "Intervalo 95 %"), ("li_80", "ls_80", 0.20, "Intervalo 80 %")):
            fig.add_trace(go.Scatter(x=futuro["periodo"], y=futuro[ls], mode="lines", line=dict(width=0),
                                     showlegend=False, hoverinfo="skip", name=f"{nombre} (sup.)"))
            fig.add_trace(go.Scatter(x=futuro["periodo"], y=futuro[li], mode="lines", line=dict(width=0),
                                     fill="tonexty", fillcolor=rgba(color_est, alfa), name=nombre,
                                     customdata=futuro[ls],
                                     hovertemplate=f"{nombre}: %{{y:,.2f}} – %{{customdata:,.2f}} {unidad}<extra></extra>"))
    if backtest is not None and modelo_backtest in backtest.columns:
        fig.add_trace(go.Scatter(x=backtest["periodo"], y=backtest[modelo_backtest], name="Ajuste en backtesting",
                                 mode="lines", line=dict(color=color_bt, width=2, dash="dot"),
                                 hovertemplate=f"Backtesting: %{{y:,.2f}} {unidad}<extra></extra>"))
    union = pd.concat([h[["periodo", "y"]].tail(1).rename(columns={"y": "estimacion"}),
                       futuro[["periodo", "estimacion"]]])
    fig.add_trace(go.Scatter(x=union["periodo"], y=union["estimacion"], name="Estimación", mode="lines+markers",
                             line=dict(color=color_est, width=2.4, dash="dash"),
                             marker=dict(size=8, color=color_est, line=dict(width=2, color=anillo)),
                             customdata=union["periodo"].map(etiqueta_mes),
                             hovertemplate=f"<b>%{{customdata}}</b><br>Estimación: %{{y:,.2f}} {unidad}<extra></extra>"))
    inicio = pd.Timestamp(h["periodo"].iloc[-1])
    fig.add_vline(x=inicio, line=dict(color=EJE, width=1, dash="dot"))
    fig.add_annotation(x=inicio.strftime("%Y-%m-%d"), y=0.99, yref="paper", text="Inicio del pronóstico",
                       showarrow=False, xanchor="left", yanchor="top", xshift=6, font=dict(size=11), opacity=0.8)
    estilo(fig, titulo, "Línea discontinua: estimación · bandas: intervalos aproximados" if titulo else None,
           "Periodo", f"Precio medio ({unidad})", altura, leyenda=leyenda, hover="x unified", fechas=True)
    if selector:
        selector_rango(fig)
    return fig


def intervalos_pronostico(futuro: pd.DataFrame, unidad: str = "Bs/lb", titulo: str | None = None,
                          altura: int = 360) -> go.Figure | None:
    """Barras flotantes con los intervalos al 80 % y 95 % de cada mes y la línea de la estimación puntual.

    Las barras representan rangos (base = límite inferior), por lo que el eje no necesita partir de cero.
    """
    if futuro is None or futuro.empty or not {"li_80", "ls_80", "li_95", "ls_95"}.issubset(futuro.columns):
        return None
    f = futuro.copy()
    x = f["periodo"].map(etiqueta_mes)
    marcas = [f"{MESES_CORTOS[pd.Timestamp(p).month - 1]}<br>{pd.Timestamp(p):%Y}" for p in f["periodo"]]
    anillo = superficie()
    fig = go.Figure()
    fig.add_trace(go.Bar(x=x, y=f["ls_95"] - f["li_95"], base=f["li_95"], name="Intervalo 95 %", width=0.58,
                         marker=dict(color=rgba(SERIES[0], 0.16)), customdata=np.column_stack([f["li_95"], f["ls_95"]]),
                         hovertemplate=f"Intervalo 95 %: %{{customdata[0]:,.2f}} – %{{customdata[1]:,.2f}} {unidad}<extra></extra>"))
    fig.add_trace(go.Bar(x=x, y=f["ls_80"] - f["li_80"], base=f["li_80"], name="Intervalo 80 %", width=0.58,
                         marker=dict(color=rgba(SERIES[0], 0.62)), customdata=np.column_stack([f["li_80"], f["ls_80"]]),
                         hovertemplate=f"Intervalo 80 %: %{{customdata[0]:,.2f}} – %{{customdata[1]:,.2f}} {unidad}<extra></extra>"))
    fig.add_trace(go.Scatter(x=x, y=f["estimacion"], name="Estimación", mode="lines+markers",
                             line=dict(color=SERIES[2], width=2.4, shape="spline", smoothing=0.5),
                             marker=dict(size=9, color=SERIES[2], line=dict(width=2, color=anillo)),
                             hovertemplate=f"Estimación: %{{y:,.2f}} {unidad}<extra></extra>"))
    estilo(fig, titulo, None, None, f"Precio estimado ({unidad})", altura, leyenda=True, hover="x unified")
    fig.update_layout(barmode="overlay", barcornerradius=8)
    fig.update_xaxes(type="category", showline=False, ticks="", tickangle=0, tickfont=dict(size=11),
                     tickmode="array", tickvals=list(x), ticktext=marcas)
    return fig


# ---------------------------------------------------------------------------
# Laboratorio de Machine Learning
# ---------------------------------------------------------------------------
def _ordenar_modelos(modelos: dict[str, str]) -> list[tuple[str, str]]:
    """Ordena los modelos según el orden fijo de dibujo (estable aunque cambie el ranking)."""
    posicion = {m: i for i, m in enumerate(ORDEN_MODELOS)}
    return sorted(modelos.items(), key=lambda par: posicion.get(par[0], len(posicion)))


def observado_vs_estimado(pred: pd.DataFrame, modelos: dict[str, str], titulo: str | None,
                          unidad: str = "Bs/lb") -> go.Figure | None:
    """Serie del conjunto de prueba: valores observados frente a estimados por cada modelo."""
    if pred is None or pred.empty:
        return None
    agregada = pred.groupby("periodo")[["y"] + list(modelos)].mean().reset_index()
    etiquetas = agregada["periodo"].map(etiqueta_mes)
    anillo = superficie()
    fig = go.Figure(go.Scatter(x=agregada["periodo"], y=agregada["y"], name="Observado", mode="lines+markers",
                               line=dict(color=COLOR_NEUTRO, width=3), marker=dict(size=8, line=dict(width=2, color=anillo)),
                               customdata=etiquetas,
                               hovertemplate=f"<b>%{{customdata}}</b><br>Observado: %{{y:,.2f}} {unidad}<extra></extra>"))
    for i, (clave, nombre) in enumerate(_ordenar_modelos(modelos)):
        fig.add_trace(go.Scatter(x=agregada["periodo"], y=agregada[clave], name=nombre, mode="lines",
                                 line=dict(color=COLOR_MODELO.get(clave, SERIES[i % len(SERIES)]), width=2,
                                           dash=TRAZO_MODELO.get(clave, "solid")),
                                 hovertemplate=f"{nombre}: %{{y:,.2f}} {unidad}<extra></extra>"))
    estilo(fig, titulo, "Periodo de prueba (posterior al entrenamiento)", "Periodo", f"Precio medio ({unidad})", 440,
           hover="x unified", fechas=True)
    return fig


def real_vs_estimado(pred: pd.DataFrame, modelo: str, nombre: str, unidad: str = "Bs/lb") -> go.Figure | None:
    """Dispersión de valores observados frente a estimados con la recta ideal y = x."""
    if pred is None or pred.empty or modelo not in pred:
        return None
    minimo = float(min(pred["y"].min(), pred[modelo].min()))
    maximo = float(max(pred["y"].max(), pred[modelo].max()))
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=[minimo, maximo], y=[minimo, maximo], mode="lines", name="Ajuste perfecto (y = x)",
                             line=dict(color=EJE, width=1.5), hoverinfo="skip"))
    fig.add_trace(go.Scattergl(
        x=pred["y"], y=pred[modelo], mode="markers", name=nombre,
        marker=dict(size=8, color=rgba(SERIES[0], 0.6), line=dict(width=1, color=rgba(superficie(), 0.8))),
        customdata=np.column_stack([pred["grupo"].astype(str), pred["periodo"].map(etiqueta_mes)]),
        hovertemplate=(f"<b>%{{customdata[0]}}</b> · %{{customdata[1]}}<br>Observado: %{{x:,.2f}} {unidad}"
                       f"<br>Estimado: %{{y:,.2f}} {unidad}<extra></extra>")))
    estilo(fig, f"Observado vs. estimado — {nombre}", "Cuanto más cerca de la diagonal, mejor la estimación",
           f"Observado ({unidad})", f"Estimado ({unidad})", 420)
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    return fig


def residuos_caja(pred: pd.DataFrame, modelos: dict[str, str], unidad: str = "Bs/lb") -> go.Figure | None:
    """Distribución de residuos (observado − estimado) por modelo."""
    if pred is None or pred.empty:
        return None
    fig = go.Figure()
    for i, (clave, nombre) in enumerate(_ordenar_modelos(modelos)):
        residuo = pred["y"] - pred[clave]
        color = COLOR_MODELO.get(clave, SERIES[i % len(SERIES)])
        fig.add_trace(go.Box(x=residuo, name=nombre, orientation="h", boxmean="sd", marker=dict(color=color, size=4),
                             line=dict(color=color, width=1.6), fillcolor=rgba(color, 0.20), boxpoints="outliers",
                             hovertemplate=f"<b>{nombre}</b><br>Residuo: %{{x:,.3f}} {unidad}<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=EJE, width=1))
    estilo(fig, "Distribución de residuos por modelo", "Residuo = observado − estimado · rombo: media ± desv. estándar",
           f"Residuo ({unidad})", None, 380, leyenda=False)
    fig.update_xaxes(showgrid=True, gridcolor=GRID)
    fig.update_yaxes(showgrid=False, autorange="reversed")
    return fig


def histograma_residuos(residuos: np.ndarray, nombre: str, unidad: str = "Bs/lb",
                        titulo: str | None = "auto") -> go.Figure | None:
    """Histograma de los residuos de un modelo."""
    r = pd.Series(residuos).dropna()
    if len(r) < 5:
        return None
    fig = go.Figure(go.Histogram(x=r, nbinsx=30, marker_color=SERIES[1], name="Residuos",
                                 hovertemplate=f"Residuo: %{{x}} {unidad}<br>Frecuencia: %{{y}}<extra></extra>"))
    fig.add_vline(x=0, line=dict(color=EJE, width=1))
    titulo_final = f"Histograma de residuos — {nombre}" if titulo == "auto" else titulo
    estilo(fig, titulo_final,
           f"Media {fmt_num(r.mean(), 3)} · desv. estándar {fmt_num(r.std(), 3)} {unidad}" if titulo_final else None,
           f"Residuo ({unidad})", "Frecuencia", 360, leyenda=False)
    fig.update_layout(bargap=0.06, barcornerradius=3)
    return fig


def pliegues_cv(tabla_cv: pd.DataFrame) -> go.Figure | None:
    """RMSE de validación por pliegue temporal y modelo."""
    if tabla_cv is None or tabla_cv.empty:
        return None
    fig = go.Figure()
    grupos = dict(tuple(tabla_cv.groupby("modelo", sort=False)))
    nombres = {clave: sub["Modelo"].iloc[0] for clave, sub in grupos.items()}
    anillo = superficie()
    for i, (clave, modelo) in enumerate(_ordenar_modelos(nombres)):
        sub = grupos[clave]
        fig.add_trace(go.Scatter(x=sub["Pliegue"], y=sub["RMSE"], name=modelo, mode="lines+markers",
                                 line=dict(color=COLOR_MODELO.get(clave, SERIES[i % len(SERIES)]), width=2,
                                           dash=TRAZO_MODELO.get(clave, "solid")),
                                 marker=dict(size=9, symbol=MARCADOR_MODELO.get(clave, "circle"),
                                             line=dict(width=2, color=anillo)),
                                 customdata=sub["Meses de entrenamiento"],
                                 hovertemplate=(f"<b>{modelo}</b><br>Pliegue %{{x}} · %{{customdata}} meses de "
                                                "entrenamiento<br>RMSE: %{y:,.3f}<extra></extra>")))
    estilo(fig, "Validación cruzada temporal (ventana expansiva)", "Cada pliegue entrena con más historia y valida "
           "en los meses siguientes", "Pliegue", "RMSE (Bs/lb)", 380)
    fig.update_xaxes(dtick=1)
    return fig


def importancias(tabla: pd.DataFrame, nombre: str, maximo: int = 12) -> go.Figure | None:
    """Importancia relativa de las variables explicativas de un modelo."""
    if tabla is None or tabla.empty:
        return None
    t = tabla.head(maximo).copy()
    t["importancia_rel"] = t["importancia"] / t["importancia"].sum() * 100 if t["importancia"].sum() else 0
    return barras(t, "importancia_rel", "variable", f"Importancia de variables — {nombre}", "Importancia relativa (%)",
                  "", formato=",.1f", unidad="%", color=SERIES[0], horizontal=True,
                  subtitulo="Proporción del total de las variables mostradas", altura=380)
