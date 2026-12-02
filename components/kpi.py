"""Tarjetas de indicadores clave (KPI).

Dos estilos:

* ``suave`` (por defecto): fondo con un degradado tenue del color de acento, icono en un
  círculo con arco inferior, valor destacado, insignia de variación y detalle.
* ``cabecera``: franja superior con degradado del color de acento (texto blanco con
  contraste ≥ 4,5:1) y cuerpo blanco con el valor.

Ambos admiten un minigráfico (sparkline) opcional con la tendencia reciente.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from components.icons import icono
from components.layout import bloque_html, e
from utils.config import COLOR_VIOLETA, GRADIENTES
from utils.formatters import fmt_num


@dataclass
class KPI:
    """Definición de una tarjeta KPI.

    ``delta`` es una variación porcentual con signo; ``sentido`` indica cómo colorearla:
    'neutro' (violeta, para precios: subir no es bueno ni malo), 'sube_bueno' o 'sube_malo'.
    """

    etiqueta: str
    valor: str
    detalle: str = ""
    icono: str = "bar_chart"
    acento: str = COLOR_VIOLETA
    unidad: str = ""
    delta: float | None = None
    delta_texto: str = ""
    sentido: str = "neutro"
    estilo: str = "suave"
    serie: list[float] | None = field(default=None, repr=False)


def insignia_delta(delta: float | None, sentido: str = "neutro") -> str:
    """Insignia con flecha y variación porcentual (el color depende del sentido del indicador)."""
    if delta is None or not np.isfinite(delta):
        return ""
    if abs(delta) < 0.05:
        clase, nombre_icono = "neutro", "minus"
    else:
        sube = delta > 0
        nombre_icono = "arrow_up_right" if sube else "arrow_down_right"
        if sentido == "sube_bueno":
            clase = "sube" if sube else "baja"
        elif sentido == "sube_malo":
            clase = "baja" if sube else "sube"
        else:
            clase = "neutro"
    signo = "+" if delta > 0 else ""
    return f'<span class="ac-delta {clase}">{icono(nombre_icono, 13)}{signo}{fmt_num(delta, 1)} %</span>'


def sparkline_svg(valores: list[float] | None, color: str = COLOR_VIOLETA, alto: int = 54) -> str:
    """Minigráfico de área (SVG en línea) con la serie reciente; el último punto se marca con un círculo."""
    if not valores:
        return ""
    v = np.asarray([x for x in valores if x is not None and np.isfinite(x)], dtype=float)
    if len(v) < 2:
        return ""
    ancho = 200.0
    minimo, maximo = float(v.min()), float(v.max())
    rango = maximo - minimo or 1.0
    xs = np.linspace(0, ancho, len(v))
    ys = alto - 6 - (v - minimo) / rango * (alto - 16)
    puntos = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    area = f"M0,{alto} L{puntos.replace(' ', ' L')} L{ancho},{alto} Z"
    gid = f"spk{abs(hash((tuple(np.round(v, 3)), color))) % 10**9}"
    return (f'<svg viewBox="0 0 {ancho:.0f} {alto}" preserveAspectRatio="none" aria-hidden="true">'
            f'<defs><linearGradient id="{gid}" x1="0" y1="0" x2="0" y2="1">'
            f'<stop offset="0" stop-color="{e(color)}" stop-opacity=".32"/>'
            f'<stop offset="1" stop-color="{e(color)}" stop-opacity="0"/></linearGradient></defs>'
            f'<path d="{area}" fill="url(#{gid})"/>'
            f'<polyline points="{puntos}" fill="none" stroke="{e(color)}" stroke-width="2" '
            f'stroke-linejoin="round" stroke-linecap="round" vector-effect="non-scaling-stroke"/>'
            f'</svg>')


def _valor(k: KPI) -> str:
    unidad = f"<small>{e(k.unidad)}</small>" if k.unidad else ""
    largo = " largo" if len(k.valor) > 12 and any(c.isalpha() for c in k.valor) else ""
    return f'<div class="ac-kpi-value{largo}">{e(k.valor)}{unidad}</div>'


def _tarjeta_suave(k: KPI) -> str:
    delta = insignia_delta(k.delta, k.sentido)
    detalle_txt = " · ".join(t for t in (k.delta_texto if delta else "", k.detalle) if t)
    detalle = f'<div class="ac-kpi-detail">{e(detalle_txt)}</div>' if detalle_txt else ""
    spark = sparkline_svg(k.serie, k.acento)
    spark_html = f'<div class="ac-kpi-spark">{spark}</div>' if spark else ""
    return (f'<div class="ac-kpi" style="--kpi-acento:{e(k.acento)}">'
            f'<div class="ac-kpi-head"><span class="ac-kpi-icon">{icono(k.icono, 20)}</span></div>'
            f'<div class="ac-kpi-label">{e(k.etiqueta)}</div>'
            f'<div class="ac-kpi-row">{_valor(k)}{delta}</div>{detalle}{spark_html}</div>')


def _tarjeta_cabecera(k: KPI) -> str:
    inicio, fin = GRADIENTES.get(k.acento.upper(), (k.acento, k.acento))
    delta = insignia_delta(k.delta, k.sentido)
    pie_txt = " · ".join(t for t in (k.delta_texto if delta else "", k.detalle) if t)
    pie = f'<div class="ac-kpi-foot">{delta}<span>{e(pie_txt)}</span></div>' if (delta or pie_txt) else ""
    spark = sparkline_svg(k.serie, k.acento)
    spark_html = f'<div class="ac-kpi-spark">{spark}</div>' if spark else ""
    return (f'<div class="ac-kpi-h" style="--kpi-grad:linear-gradient(135deg,{e(inicio)} 0%,{e(fin)} 100%)">'
            f'<div class="ac-kpi-h-top"><span class="ac-kpi-h-icon">{icono(k.icono, 20)}</span>'
            f'<span class="ac-kpi-h-title">{e(k.etiqueta)}</span></div>'
            f'<div class="ac-kpi-h-body">{_valor(k)}{pie}{spark_html}</div></div>')


def tarjeta_kpi_html(k: KPI) -> str:
    """Marcado HTML de una tarjeta según su estilo."""
    return _tarjeta_cabecera(k) if k.estilo == "cabecera" else _tarjeta_suave(k)


def columnas_kpi(n: int) -> int:
    """Número de columnas que reparte las tarjetas en filas completas (8 → 4 + 4, 6 → 3 + 3, 5 → 5)."""
    if n <= 5:
        return max(n, 1)
    for columnas in (4, 3, 5):
        if n % columnas == 0:
            return columnas
    return 4


def tarjetas_kpi(items: list[KPI], estilo: str | None = None) -> None:
    """Muestra una rejilla de tarjetas KPI (en pantallas pequeñas se reorganiza en menos columnas).

    ``estilo`` ('suave' o 'cabecera') reemplaza el estilo individual de cada tarjeta.
    """
    if not items:
        return
    if estilo:
        for k in items:
            k.estilo = estilo
    columnas = columnas_kpi(len(items))
    bloque_html(f'<div class="ac-kpi-grid" style="--kpi-cols:{columnas}">'
                f'{"".join(tarjeta_kpi_html(k) for k in items)}</div>')
