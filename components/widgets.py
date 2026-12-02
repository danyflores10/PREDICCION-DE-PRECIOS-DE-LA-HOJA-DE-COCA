"""Componentes visuales de panel (HTML + SVG en línea) inspirados en plantillas de dashboards modernas.

* Ilustración del héroe (dibujo vectorial propio: barras, pronóstico y emblema de ADEPCOCA).
* Tarjeta de resumen con filas de indicadores.
* Listas de progreso, mini tarjetas con barra, medidor circular, tabla con avatares
  y lista de variaciones.

Todo texto variable se escapa con :func:`components.layout.e`. Ningún componente
inventa datos: reciben valores ya calculados por los servicios.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from components.icons import icono
from components.layout import bloque_html, e
from utils.config import COLOR_VIOLETA, ESTADO_COLOR, LOGO_ICON_SM_FILE
from utils.marca import data_uri
from utils.formatters import fmt_num

# ---------------------------------------------------------------------------
# Ilustración del héroe
# ---------------------------------------------------------------------------


def ilustracion_heroe() -> str:
    """Ilustración vectorial original: tarjeta con barras, línea de pronóstico y emblema de ADEPCOCA."""
    return f"""
<svg viewBox="0 0 360 250" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Ilustración de pronóstico de precios">
  <defs>
    <linearGradient id="acH1" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#8B5CF6"/><stop offset="1" stop-color="#6D28D9"/></linearGradient>
    <linearGradient id="acH2" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8B5CF6"/><stop offset="1" stop-color="#7C3AED" stop-opacity=".55"/></linearGradient>
    <linearGradient id="acH3" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#F59E0B"/><stop offset="1" stop-color="#F97316"/></linearGradient>
    <radialGradient id="acH4" cx=".5" cy=".5" r=".5"><stop offset="0" stop-color="#C084FC" stop-opacity=".55"/><stop offset="1" stop-color="#C084FC" stop-opacity="0"/></radialGradient>
    <linearGradient id="acH5" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#7C3AED" stop-opacity=".22"/><stop offset="1" stop-color="#7C3AED" stop-opacity="0"/></linearGradient>
  </defs>
  <circle cx="200" cy="124" r="118" fill="url(#acH4)"/>
  <rect x="56" y="40" width="236" height="164" rx="22" style="fill:var(--ac-card);stroke:var(--ac-borde-2)" stroke-width="1.5"/>
  <rect x="76" y="60" width="64" height="9" rx="4.5" fill="#7C3AED" opacity=".85"/>
  <rect x="76" y="76" width="40" height="7" rx="3.5" style="fill:var(--ac-borde-2)"/>
  <rect x="226" y="52" width="48" height="20" rx="10" fill="url(#acH1)"/>
  <path d="M237 63 l5 -5 l4 4 l7 -7" fill="none" stroke="#FFFFFF" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/>
  <line x1="76" y1="182" x2="274" y2="182" style="stroke:var(--ac-borde-2)" stroke-width="1.5"/>
  <rect x="84" y="146" width="20" height="36" rx="6" fill="#DDD6FE"/>
  <rect x="114" y="130" width="20" height="52" rx="6" fill="#C4B5FD"/>
  <rect x="144" y="138" width="20" height="44" rx="6" fill="#A78BFA"/>
  <rect x="174" y="118" width="20" height="64" rx="6" fill="url(#acH2)"/>
  <rect x="204" y="104" width="20" height="78" rx="6" fill="#7C3AED"/>
  <rect x="234" y="92" width="20" height="90" rx="6" fill="url(#acH1)" opacity=".35"/>
  <path d="M94 136 L124 120 L154 126 L184 106 L214 92" fill="none" stroke="url(#acH3)" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M214 92 L244 81" fill="none" stroke="#F97316" stroke-width="3.2" stroke-linecap="round" stroke-dasharray="6 6"/>
  <path d="M214 92 L244 74 L244 90 Z" fill="#F97316" opacity=".16"/>
  <circle cx="214" cy="92" r="6" style="fill:var(--ac-card)" stroke="#F97316" stroke-width="3"/>
  <circle cx="244" cy="81" r="6" style="fill:var(--ac-card)" stroke="#F97316" stroke-width="3" stroke-dasharray="3 3"/>
  <g transform="translate(286 186)">
    <circle r="37" fill="url(#acH1)"/>
    <circle r="33" fill="#FFFFFF"/>
    <image href="{data_uri(LOGO_ICON_SM_FILE)}" x="-21" y="-22" width="42" height="44"/>
  </g>
</svg>"""


# ---------------------------------------------------------------------------
# Tarjeta de resumen
# ---------------------------------------------------------------------------
def tarjeta_resumen(titulo: str, filas: list[tuple[str, str, str]], subtitulo: str | None = None,
                    nota: str | None = None, nombre_icono: str = "line_chart") -> None:
    """Tarjeta de resumen: cabecera con icono y filas (icono, etiqueta, valor) separadas por líneas finas."""
    filas_html = "".join(
        f'<div class="ac-quick-row"><span class="ac-quick-lbl">{icono(ic, 16)}<span>{e(etq)}</span></span>'
        f'<b>{e(val)}</b></div>' for ic, etq, val in filas)
    sub = f'<div class="ac-quick-sub">{e(subtitulo)}</div>' if subtitulo else ""
    nota_html = f'<div class="ac-quick-note">{icono("info", 14)}<span>{e(nota)}</span></div>' if nota else ""
    bloque_html(f"""
<div class="ac-quick">
  <div class="ac-quick-head">
    <span class="ac-quick-icon">{icono(nombre_icono, 20)}</span>
    <div><div class="ac-quick-title">{e(titulo)}</div>{sub}</div>
  </div>
  <div class="ac-quick-list">{filas_html}</div>
  {nota_html}
</div>""")


# ---------------------------------------------------------------------------
# Listas de progreso y mini tarjetas
# ---------------------------------------------------------------------------
@dataclass
class ItemProgreso:
    """Fila de una lista de progreso: nombre, porcentaje (0-100), texto de la insignia y nota."""

    nombre: str
    porcentaje: float
    insignia: str
    nota: str = ""
    color: str = COLOR_VIOLETA
    destacado: bool = False
    nombre_icono: str | None = None
    icono_nota: str | None = None


def lista_progreso(items: list[ItemProgreso]) -> None:
    """Lista de tarjetas con nombre, insignia, barra de progreso y nota explicativa."""
    if not items:
        return
    filas = []
    for it in items:
        pct = max(0.0, min(100.0, float(it.porcentaje)))
        ic = icono(it.nombre_icono, 16) if it.nombre_icono else ""
        nota_ic = icono(it.icono_nota, 14) if it.icono_nota else ""
        nota = f'<div class="ac-prog-note">{nota_ic}{e(it.nota)}</div>' if it.nota else ""
        filas.append(
            f'<div class="ac-prog-item{" destacado" if it.destacado else ""}" style="--c:{e(it.color)}">'
            f'<div class="ac-prog-top"><span class="ac-prog-name">{ic}{e(it.nombre)}</span>'
            f'<span class="ac-prog-badge">{e(it.insignia)}</span></div>'
            f'<div class="ac-track" role="img" aria-label="{e(it.nombre)}: {e(it.insignia)}">'
            f'<span style="--pct:{pct:.1f}%"></span></div>{nota}</div>')
    bloque_html(f'<div class="ac-prog">{"".join(filas)}</div>')


def mini_tarjetas(items: list[tuple[str, str, float, str, str]], columnas: int = 2) -> None:
    """Rejilla de mini tarjetas (etiqueta, valor, porcentaje de la barra, color, nota)."""
    if not items:
        return
    tarjetas = []
    for etiqueta, valor, pct, color, nota in items:
        pct = max(0.0, min(100.0, float(pct)))
        nota_html = f'<div class="ac-mini-note">{e(nota)}</div>' if nota else ""
        tarjetas.append(
            f'<div class="ac-mini" style="--c:{e(color)}"><div class="ac-mini-top"><span>{e(etiqueta)}</span>'
            f'<b>{e(valor)}</b></div><div class="ac-track"><span style="--pct:{pct:.1f}%"></span></div>{nota_html}</div>')
    bloque_html(f'<div class="ac-mini-grid" style="--cols:{int(columnas)}">{"".join(tarjetas)}</div>')


# ---------------------------------------------------------------------------
# Medidor circular
# ---------------------------------------------------------------------------
def color_medidor(porcentaje: float, umbral_bueno: float = 90.0, umbral_medio: float = 75.0) -> str:
    """Color del medidor según la severidad: acento, advertencia o crítico."""
    if porcentaje >= umbral_bueno:
        return COLOR_VIOLETA
    if porcentaje >= umbral_medio:
        return ESTADO_COLOR["advertencia"]
    return ESTADO_COLOR["critico"]


def medidor_circular(porcentaje: float, etiqueta: str, valor_txt: str, clave: str,
                     color: str | None = None, leyenda: str | None = None) -> None:
    """Medidor de arco (270°) con el valor en el centro; la pista es un tono claro del mismo color."""
    pct = max(0.0, min(100.0, float(porcentaje)))
    color = color or color_medidor(pct)
    radio = 80.0
    circ = 2 * math.pi * radio
    arco = circ * 0.75
    valor = arco * pct / 100
    gid = f"acRing{abs(hash(clave)) % 10**8}"
    leyenda_html = f'<div class="ac-ring-legend">{e(leyenda)}</div>' if leyenda else ""
    bloque_html(f"""
<div class="ac-ring" role="img" aria-label="{e(etiqueta)}: {e(valor_txt)}">
  <svg viewBox="0 0 200 200">
    <defs><linearGradient id="{gid}" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="{e(color)}"/><stop offset="1" stop-color="#C026D3"/></linearGradient></defs>
    <circle class="ac-ring-track" cx="100" cy="100" r="{radio}" stroke-dasharray="{arco:.2f} {circ:.2f}"
      transform="rotate(135 100 100)"/>
    <circle class="ac-ring-val" cx="100" cy="100" r="{radio}" stroke="url(#{gid})"
      stroke-dasharray="{valor:.2f} {circ:.2f}" style="--len:{valor:.2f}px" stroke-dashoffset="0"
      transform="rotate(135 100 100)"/>
  </svg>
  <div class="ac-ring-center"><b>{e(valor_txt)}</b><span>{e(etiqueta)}</span></div>
</div>{leyenda_html}""")


# ---------------------------------------------------------------------------
# Tabla con avatares
# ---------------------------------------------------------------------------
def iniciales(nombre: str) -> str:
    """Iniciales de un nombre (máximo dos letras): «Trinidad Pampa» → «TP», «Coroico» → «CO»."""
    palabras = [p for p in str(nombre).replace("–", " ").replace("-", " ").split() if p[:1].isalpha()]
    if not palabras:
        return "—"
    if len(palabras) == 1:
        return palabras[0][:2].upper()
    return (palabras[0][0] + palabras[1][0]).upper()


def avatar(nombre: str, color: str) -> str:
    """Círculo con las iniciales coloreado según la entidad."""
    return f'<span class="ac-avatar" style="--c:{e(color)}" aria-hidden="true">{e(iniciales(nombre))}</span>'


def etiqueta(texto: str, color: str, punto: bool = False) -> str:
    """Etiqueta con borde de color (el texto mantiene un tono legible derivado del color)."""
    marca = '<i></i>' if punto else ""
    return f'<span class="ac-tag" style="--c:{e(color)}">{marca}{e(texto)}</span>'


def tabla_html(columnas: list[tuple[str, str]], filas: list[list[str]]) -> None:
    """Tabla HTML con estilo. ``columnas`` = (título, clase) con clase '' o 'num'; las celdas ya vienen escapadas."""
    cabecera = "".join(f'<th class="{e(clase)}">{e(titulo)}</th>' for titulo, clase in columnas)
    cuerpo = "".join("<tr>" + "".join(f'<td class="{e(columnas[i][1])}">{celda}</td>' for i, celda in enumerate(fila))
                     + "</tr>" for fila in filas)
    bloque_html(f'<div class="ac-table-wrap"><table class="ac-table"><thead><tr>{cabecera}</tr></thead>'
                f'<tbody>{cuerpo}</tbody></table></div>')


# ---------------------------------------------------------------------------
# Lista de variaciones
# ---------------------------------------------------------------------------
@dataclass
class ItemVariacion:
    """Elemento de la lista de variaciones (por ejemplo, el cambio mensual del precio de una regional)."""

    nombre: str
    color: str
    etiqueta_txt: str
    subtitulo: str
    variacion: float


def lista_variaciones(items: list[ItemVariacion]) -> None:
    """Lista con avatar, nombre, etiqueta y la variación porcentual con flecha (rojo: aumento, azul: disminución)."""
    if not items:
        return
    filas = []
    for it in items:
        if abs(it.variacion) < 0.05:
            clase, ic = "igual", "minus"
        elif it.variacion > 0:
            clase, ic = "sube", "arrow_up_right"
        else:
            clase, ic = "baja", "arrow_down_right"
        signo = "+" if it.variacion > 0 else ""
        filas.append(
            f'<div class="ac-lista-item">{avatar(it.nombre, it.color)}'
            f'<div class="ac-lista-body"><div class="ac-lista-title">{e(it.nombre)} {etiqueta(it.etiqueta_txt, it.color)}</div>'
            f'<div class="ac-lista-sub">{e(it.subtitulo)}</div></div>'
            f'<div class="ac-lista-val">{signo}{e(fmt_num(it.variacion, 1))} %'
            f'<span class="ac-circ {clase}">{icono(ic, 16)}</span></div></div>')
    bloque_html(f'<div class="ac-lista">{"".join(filas)}</div>')
