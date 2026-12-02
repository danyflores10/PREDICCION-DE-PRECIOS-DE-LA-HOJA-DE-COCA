"""Módulo 9 · Metodología CRISP-DM aplicada al proyecto."""
from __future__ import annotations

import math

import streamlit as st

from components.layout import bloque_html, e, encabezado_pagina, interpretacion, seccion, tarjeta_html
from services import quality, state
from services.ml_lab import MODELOS
from services.forecast import MODELOS_PRONOSTICO
from utils.config import APP_VERSION
from utils.formatters import fmt_int, fmt_num, fmt_pct

FASES = [
    ("Comprensión del negocio", "Definir qué se quiere saber del mercado de la hoja de coca y cómo se medirá el éxito."),
    ("Comprensión de los datos", "Conocer el origen, la estructura, la cobertura y la calidad de los registros."),
    ("Preparación de los datos", "Construir un dataset limpio, trazable y apto para el análisis estadístico."),
    ("Modelado", "Aplicar técnicas estadísticas y de aprendizaje automático para describir y estimar precios."),
    ("Evaluación", "Verificar si los resultados responden a los objetivos con métricas y validación adecuadas."),
    ("Despliegue", "Poner los resultados a disposición de los usuarios mediante un sistema web y reportes."),
]
ACTIVIDADES = [
    ["Identificar actores: ADEPCOCA, productores de las 17 regionales, investigadores.",
     "Formular preguntas: ¿cómo evolucionó el precio por libra?, ¿existe estacionalidad?, ¿se relaciona con el clima?",
     "Definir criterios de éxito: indicadores verificables y errores de estimación menores que la referencia ingenua."],
    ["Importar archivos CSV/Excel y reconocer columnas con nombres distintos.",
     "Describir variables, tipos de datos, periodo, frecuencia y cobertura por regional.",
     "Detectar faltantes, duplicados, inconsistencias y valores atípicos."],
    ["Normalizar nombres, convertir fechas y validar tipos.",
     "Homologar regionales y calidades; estandarizar a Bs/lb y libras.",
     "Marcar duplicados y atípicos (IQR) sin eliminarlos; imputación solo opcional y documentada."],
    ["Estadística descriptiva, pruebas de normalidad y de Kruskal-Wallis.",
     "Descomposición estacional (STL), medias móviles y correlaciones de Pearson y Spearman.",
     "Regresión lineal, Ridge, Random Forest y Gradient Boosting en pipelines sin fuga de datos."],
    ["División cronológica entrenamiento/prueba y validación cruzada temporal.",
     "Métricas MAE, MSE, RMSE y R²; comparación con el último valor observado.",
     "Diagnóstico de sobreajuste y análisis de residuos; revisión de limitaciones."],
    ["Aplicación web modular en Streamlit con navegación por módulos.",
     "Reportes en CSV, Excel, PNG y HTML; modelos guardados con joblib.",
     "Manual de instalación, pruebas automatizadas e instrucciones de despliegue."],
]


def _diagrama() -> str:
    """Diagrama SVG del ciclo CRISP-DM (seis fases alrededor de los datos)."""
    cx, cy, r = 280, 215, 160
    nodos, flechas = [], []
    for i, (nombre, _) in enumerate(FASES):
        ang = math.radians(-90 + 60 * i)
        x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
        palabras = nombre.split(" ")
        linea1 = " ".join(palabras[:2]) if len(palabras) > 2 else nombre
        linea2 = " ".join(palabras[2:]) if len(palabras) > 2 else ""
        texto = (f'<text x="{x:.1f}" y="{y - (4 if linea2 else -4):.1f}" text-anchor="middle" font-size="12.5" '
                 f'font-weight="700" fill="#FFFFFF">{i + 1}. {e(linea1)}</text>')
        if linea2:
            texto += (f'<text x="{x:.1f}" y="{y + 12:.1f}" text-anchor="middle" font-size="12" fill="#FFFFFF" '
                      f'opacity="0.92">{e(linea2)}</text>')
        color = "url(#crispA)" if i % 2 == 0 else "url(#crispB)"
        nodos.append(f'<rect x="{x - 84:.1f}" y="{y - 25:.1f}" width="168" height="50" rx="14" fill="{color}" '
                     f'stroke="#A78BFA" stroke-width="1.2"/>{texto}')
        ang_f = math.radians(-60 + 60 * i)
        fx, fy = cx + r * math.cos(ang_f), cy + r * math.sin(ang_f)
        rot = math.degrees(ang_f) + 90
        flechas.append(f'<path d="M -7 -6 L 7 0 L -7 6 Z" fill="#A855F7" '
                       f'transform="translate({fx:.1f},{fy:.1f}) rotate({rot:.1f})"/>')
    return (f'<svg viewBox="0 0 560 430" width="100%" style="max-width:620px;display:block;margin:auto" role="img" '
            f'aria-label="Ciclo CRISP-DM" font-family="Inter, Segoe UI, sans-serif">'
            f'<defs><linearGradient id="crispA" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#7C3AED"/>'
            f'<stop offset="1" stop-color="#5B21B6"/></linearGradient>'
            f'<linearGradient id="crispB" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#9333EA"/>'
            f'<stop offset="1" stop-color="#A21CAF"/></linearGradient></defs>'
            f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="none" stroke="#A855F7" stroke-opacity="0.45" stroke-width="3"/>'
            f'<circle cx="{cx}" cy="{cy}" r="58" fill="#7C3AED" fill-opacity="0.12" stroke="#A855F7" stroke-width="1.5"/>'
            f'<text x="{cx}" y="{cy - 3}" text-anchor="middle" font-size="15" font-weight="800" fill="#8B5CF6">DATOS</text>'
            f'<text x="{cx}" y="{cy + 16}" text-anchor="middle" font-size="11" fill="#8B5CF6">registros de precios</text>'
            f'{"".join(flechas)}{"".join(nodos)}</svg>')


def _resultados() -> list[str]:
    estado = state.coca()
    if not estado:
        return ["Sin dataset activo."] * 6
    df, rep, meta = estado["proc"], estado["reporte"], estado["meta"]
    res = quality.resumen_calidad(df)
    origen = ", ".join(df["origen_dato"].dropna().unique())
    ml = st.session_state.get("ml")
    fc = st.session_state.get("pronostico")
    modelado = []
    if ml:
        modelado.append(f"Laboratorio ({'café sintético' if ml['fuente'] == 'cafe' else 'hoja de coca'}): mejor modelo "
                        f"{MODELOS[ml['resultado']['mejor']]}.")
    if fc:
        modelado.append(f"Pronóstico: {MODELOS_PRONOSTICO[fc['resultado']['modelo']]} para {fc['descripcion']}.")
    evaluacion = []
    if ml:
        m = ml["resultado"]["metricas"]
        fila = m[(m["modelo"] == ml["resultado"]["mejor"]) & (m["Conjunto"] == "Prueba")].iloc[0]
        evaluacion.append(f"Laboratorio: RMSE {fmt_num(fila['RMSE'], 3)} y R² {fmt_num(fila['R²'], 3)} en prueba "
                          f"({fila['Diagnóstico'].lower()}).")
    if fc:
        t = fc["resultado"]["tabla"].set_index("modelo").loc[fc["resultado"]["modelo"]]
        evaluacion.append(f"Pronóstico: RMSE de backtesting {fmt_num(t['RMSE'], 2)} Bs/lb.")
    return [
        "Objetivo, preguntas de investigación y criterios de éxito documentados en «Información del sistema». "
        "Alcance: 17 regionales de Nor Yungas, Sud Yungas e Inquisivi; precio por libra en bolivianos.",
        f"Dataset «{meta['nombre']}»: {fmt_int(rep['antes']['filas'])} registros y {rep['antes']['columnas']} columnas "
        f"({origen}); periodo {df['fecha'].min():%m/%Y} – {df['fecha'].max():%m/%Y}; completitud "
        f"{fmt_pct(res['completitud'])}.",
        f"{fmt_int(rep['validos'])} registros válidos; {fmt_int(rep['duplicados'])} duplicados y {fmt_int(rep['atipicos'])} "
        f"atípicos marcados; {fmt_int(rep['faltantes_precio'])} precios faltantes; {fmt_int(rep['imputados'])} imputados; "
        f"{len(rep['correcciones_regional'])} variantes de regionales homologadas.",
        " ".join(modelado) or "Ejecute el «Laboratorio de ML» o la «Predicción de precios» para registrar resultados.",
        " ".join(evaluacion) or "Las métricas aparecerán aquí después de entrenar los modelos.",
        f"Sistema ADEPCOCA Analytics v{APP_VERSION} en Streamlit con 11 módulos, reportes descargables y pruebas "
        "unitarias. Ejecución: python -m streamlit run app.py.",
    ]


def render() -> None:
    encabezado_pagina("Metodología CRISP-DM", "Cross-Industry Standard Process for Data Mining: seis fases iterativas "
                      "que estructuran el proyecto de Ciencia de Datos.", "workflow")
    c1, c2 = st.columns([1.15, 1])
    with c1, st.container(border=True):
        bloque_html(f'<div class="ac-diagrama">{_diagrama()}</div>')
    with c2:
        interpretacion("CRISP-DM es un proceso cíclico: los hallazgos de cada fase pueden obligar a volver a fases "
                       "anteriores. Por ejemplo, la evaluación de un modelo puede revelar problemas de calidad que "
                       "requieren repetir la preparación de los datos.", "Por qué un ciclo")
        seccion("Correspondencia con los módulos del sistema", None, "layers")
        st.markdown(
            "| Fase | Módulos |\n|---|---|\n"
            "| 1. Comprensión del negocio | Información del sistema |\n"
            "| 2. Comprensión de los datos | Gestión del dataset · Dashboard |\n"
            "| 3. Preparación de los datos | Preparación y limpieza |\n"
            "| 4. Modelado | EDA · Análisis temporal · Clima · Predicción · Laboratorio de ML |\n"
            "| 5. Evaluación | Métricas, validación temporal y residuos |\n"
            "| 6. Despliegue | Aplicación web · Reportes |")
    seccion("Fases, actividades y resultados", "Los resultados se actualizan con el estado actual del sistema", "award")
    resultados = _resultados()
    tarjetas = []
    for i, ((nombre, proposito), actividades, resultado) in enumerate(zip(FASES, ACTIVIDADES, resultados), start=1):
        cuerpo = (f'<div class="ac-card-label">Propósito</div><div class="ac-p">{e(proposito)}</div>'
                  f'<div class="ac-card-label">Actividades</div><ul>{"".join(f"<li>{e(a)}</li>" for a in actividades)}</ul>'
                  f'<div class="ac-card-label">Resultados</div><div class="ac-p">{e(resultado)}</div>')
        tarjetas.append(tarjeta_html(nombre, cuerpo, numero=str(i)))
    bloque_html(f'<div class="ac-grid-3">{"".join(tarjetas)}</div>')


render()
