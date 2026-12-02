"""Generación de reportes descargables: CSV, Excel con formato, PNG (Matplotlib/Seaborn) e informe HTML."""
from __future__ import annotations

import io
import zipfile
from datetime import datetime

import matplotlib

matplotlib.use("Agg")  # backend sin interfaz gráfica (servidor)
import matplotlib.pyplot as plt  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.figure import Figure  # noqa: E402
import seaborn as sns  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.utils import get_column_letter  # noqa: E402

from services import quality, stats_service, temporal  # noqa: E402
from utils.config import (  # noqa: E402
    APP_NAME,
    APP_VERSION,
    COLOR_CALIDAD,
    LOGO_FILE,
    COLOR_PRIMARIO,
    MESES_CORTOS,
    SECUENCIAL_CLARO,
    SERIES,
)
from utils.dictionary import diccionario_df  # noqa: E402
from utils.marca import data_uri  # noqa: E402

COLOR_ENCABEZADO = COLOR_PRIMARIO.replace("#", "")
BORDE = Side(style="thin", color="D5DBD8")


def csv_bytes(df: pd.DataFrame) -> bytes:
    """CSV en UTF-8 con BOM (compatible con Excel en español)."""
    return df.to_csv(index=False).encode("utf-8-sig")


def _nombre_hoja(nombre: str) -> str:
    invalidos = '[]:*?/\\'
    limpio = "".join("-" if c in invalidos else c for c in nombre)
    return limpio[:31]


def excel_bytes(hojas: dict[str, pd.DataFrame], titulo: str | None = None) -> bytes:
    """Escribe varias tablas en un libro de Excel con encabezados con formato institucional."""
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        for nombre, tabla in hojas.items():
            if tabla is None:
                continue
            tabla = tabla.copy()
            for col in tabla.columns:
                if pd.api.types.is_datetime64_any_dtype(tabla[col]):
                    tabla[col] = tabla[col].dt.tz_localize(None) if getattr(tabla[col].dt, "tz", None) else tabla[col]
            if tabla.empty:
                tabla = pd.DataFrame({"Información": ["Sin datos disponibles para esta sección."]})
            hoja = _nombre_hoja(nombre)
            fila_inicio = 2 if titulo else 0
            tabla.to_excel(writer, sheet_name=hoja, index=False, startrow=fila_inicio)
            ws = writer.sheets[hoja]
            if titulo:
                ws.cell(row=1, column=1, value=f"{titulo} — {nombre}").font = Font(bold=True, size=13,
                                                                                  color=COLOR_ENCABEZADO)
                ws.cell(row=2, column=1, value=f"Generado: {datetime.now():%d/%m/%Y %H:%M} · {APP_NAME} v{APP_VERSION}"
                        ).font = Font(italic=True, size=9, color="6B7671")
            fila_enc = fila_inicio + 1
            for j, col in enumerate(tabla.columns, start=1):
                celda = ws.cell(row=fila_enc, column=j)
                celda.font = Font(bold=True, color="FFFFFF")
                celda.fill = PatternFill("solid", fgColor=COLOR_ENCABEZADO)
                celda.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                celda.border = Border(top=BORDE, bottom=BORDE, left=BORDE, right=BORDE)
                muestra = tabla[col].astype(str).head(200)
                ancho = max([len(str(col))] + [len(v) for v in muestra]) + 2
                ws.column_dimensions[get_column_letter(j)].width = min(max(ancho, 10), 60)
                if pd.api.types.is_float_dtype(tabla[col]):
                    for fila in range(fila_enc + 1, fila_enc + 1 + len(tabla)):
                        ws.cell(row=fila, column=j).number_format = "#,##0.00"
                elif pd.api.types.is_datetime64_any_dtype(tabla[col]):
                    for fila in range(fila_enc + 1, fila_enc + 1 + len(tabla)):
                        ws.cell(row=fila, column=j).number_format = "DD/MM/YYYY"
            ws.freeze_panes = ws.cell(row=fila_enc + 1, column=1)
    return buffer.getvalue()


def _hoja_resumen(df: pd.DataFrame, reporte: dict, meta: dict) -> pd.DataFrame:
    validos = df.loc[df["es_valido"]]
    filas = [
        ("Sistema", f"{APP_NAME} v{APP_VERSION}"),
        ("Dataset", meta.get("nombre", "—")),
        ("Origen declarado", ", ".join(f"{k}: {v:,}" for k, v in df["origen_dato"].value_counts().items())),
        ("Registros totales", f"{len(df):,}"),
        ("Registros válidos", f"{len(validos):,}"),
        ("Periodo", f"{df['fecha'].min():%d/%m/%Y} – {df['fecha'].max():%d/%m/%Y}" if df["fecha"].notna().any() else "—"),
        ("Precio medio (Bs/lb)", round(float(validos["precio_bs_lb"].mean()), 2) if len(validos) else "—"),
        ("Precio mínimo (Bs/lb)", round(float(validos["precio_bs_lb"].min()), 2) if len(validos) else "—"),
        ("Precio máximo (Bs/lb)", round(float(validos["precio_bs_lb"].max()), 2) if len(validos) else "—"),
        ("Duplicados identificados", reporte.get("duplicados", 0)),
        ("Atípicos identificados (IQR)", reporte.get("atipicos", 0)),
        ("Precios faltantes", reporte.get("faltantes_precio", 0)),
        ("Precios imputados", reporte.get("imputados", 0)),
        ("Fecha de procesamiento", reporte.get("fecha_proceso", "—")),
    ]
    return pd.DataFrame(filas, columns=["Indicador", "Valor"]).astype({"Valor": str})


def reporte_estadistico_excel(df: pd.DataFrame, reporte: dict, meta: dict) -> bytes:
    """Reporte estadístico completo en Excel (varias hojas)."""
    validos = df.loc[df["es_valido"]]
    anual = temporal.serie_anual(validos)
    mensual = temporal.serie_mensual(validos)
    mensual = temporal.medias_moviles(temporal.variaciones(mensual))
    hojas = {
        "Resumen": _hoja_resumen(df, reporte, meta),
        "Descriptiva": stats_service.tabla_descriptiva(validos, ["precio_bs_lb", "cantidad_lb", "monto_bs"]),
        "Frecuencias precio": stats_service.tabla_frecuencias(validos["precio_bs_lb"]),
        "Percentiles": stats_service.percentiles(validos["precio_bs_lb"]),
        "Anual": anual.rename(columns={"anio": "Año", "registros": "Registros", "meses_con_datos": "Meses con datos",
                                       "media": "Media", "mediana": "Mediana", "desviacion": "Desv. estándar",
                                       "minimo": "Mínimo", "maximo": "Máximo", "var_pct": "Variación %",
                                       "completo": "Año completo"}),
        "Mensual": mensual.rename(columns={"periodo": "Periodo", "valor": "Precio medio", "n_obs": "Observaciones",
                                           "var_mensual_pct": "Var. mensual %", "var_interanual_pct": "Var. interanual %",
                                           "mm_3": "Media móvil 3", "mm_6": "Media móvil 6", "mm_12": "Media móvil 12"}),
        "Año x mes": temporal.pivot_anio_mes(validos).rename(columns=dict(enumerate(MESES_CORTOS, start=1)))
        .reset_index().rename(columns={"anio": "Año"}),
        "Por regional": stats_service.estadisticas_por_grupo(validos, "regional"),
        "Por provincia": stats_service.estadisticas_por_grupo(validos, "provincia"),
        "Por calidad": stats_service.estadisticas_por_grupo(validos, "calidad"),
        "Por estación": temporal.comparacion_estaciones(validos),
    }
    matriz = stats_service.matriz_correlacion(validos, ["precio_bs_lb", "cantidad_lb", "monto_bs", "anio", "mes"])
    if not matriz.empty:
        hojas["Correlación Pearson"] = matriz.round(4).reset_index().rename(columns={"index": "Variable"})
    return excel_bytes(hojas, titulo="Reporte estadístico")


def reporte_calidad_excel(df: pd.DataFrame, reporte: dict) -> bytes:
    """Reporte de calidad de datos y bitácora del ETL."""
    resumen = quality.resumen_calidad(df)
    dims = pd.DataFrame([
        {"Dimensión": "Completitud", "Porcentaje": resumen["completitud"]},
        {"Dimensión": "Validez", "Porcentaje": resumen["validez"]},
        {"Dimensión": "Unicidad", "Porcentaje": resumen["unicidad"]},
        {"Dimensión": "Consistencia", "Porcentaje": resumen["consistencia"]},
        {"Dimensión": "Índice global", "Porcentaje": resumen["indice_global"]},
    ])
    from services.etl import comparativo_antes_despues

    limites = reporte.get("limites_iqr")
    hojas = {
        "Dimensiones": dims,
        "Antes y después": comparativo_antes_despues(reporte),
        "Bitácora ETL": pd.DataFrame(reporte.get("pasos", [])),
        "Columnas": quality.tabla_columnas(df),
        "Faltantes por campo": quality.faltantes_por_campo(df),
        "Faltantes por año": quality.faltantes_por_anio(df),
        "Consistencia": quality.tabla_inconsistencias(reporte),
        "Límites IQR": limites if isinstance(limites, pd.DataFrame) else pd.DataFrame(),
        "Atípicos": df.loc[df["es_atipico"], ["fecha", "regional", "calidad", "cantidad_lb", "precio_bs_lb"]],
        "Duplicados": df.loc[df["es_duplicado"]].drop(columns=["periodo"], errors="ignore"),
        "Homologaciones": pd.DataFrame([{"Valor original": k, "Valor homologado": v}
                                        for k, v in reporte.get("correcciones_regional", {}).items()]),
    }
    return excel_bytes(hojas, titulo="Reporte de calidad de datos")


def diccionario_excel() -> bytes:
    """Diccionario de variables (precios y clima)."""
    return excel_bytes({"Precios": diccionario_df("precios"), "Clima": diccionario_df("clima")},
                       titulo="Diccionario de variables")


def resultados_ml_excel(resultados: dict, contexto: dict) -> bytes:
    """Resultados del laboratorio educativo de Machine Learning."""
    from services.ml_lab import tabla_comparativa

    importancias = []
    for modelo, tabla in resultados.get("importancias", {}).items():
        importancias.append(tabla.assign(modelo=modelo))
    hojas = {
        "Contexto": pd.DataFrame([{"Parámetro": k, "Valor": str(v)} for k, v in contexto.items()]),
        "Comparación": tabla_comparativa(resultados),
        "Métricas": resultados["metricas"],
        "Validación cruzada": resultados["cv"],
        "Predicciones prueba": resultados["predicciones"],
        "Importancia variables": pd.concat(importancias, ignore_index=True) if importancias else pd.DataFrame(),
    }
    return excel_bytes(hojas, titulo="Laboratorio educativo de ML")


def pronostico_excel(resultado: dict, contexto: dict) -> bytes:
    """Resultados del pronóstico académico."""
    hojas = {
        "Contexto": pd.DataFrame([{"Parámetro": k, "Valor": str(v)} for k, v in contexto.items()]),
        "Pronóstico": resultado["pronostico"],
        "Backtesting": resultado["tabla"],
        "Predicciones backtesting": resultado["backtest"],
        "Histórico": resultado["historico"],
    }
    return excel_bytes(hojas, titulo="Pronóstico académico de precios")


# ---------------------------------------------------------------------------
# Gráficos estáticos (Matplotlib / Seaborn) para documentos e informes
# ---------------------------------------------------------------------------
def _estilo_mpl() -> None:
    sns.set_theme(style="whitegrid", context="notebook", font_scale=0.95)
    plt.rcParams.update({"axes.spines.top": False, "axes.spines.right": False, "axes.titleweight": "bold",
                         "axes.titlesize": 12, "figure.dpi": 110, "grid.color": "#ECE9F4", "axes.edgecolor": "#C9C3DD"})


def _nueva_figura(figsize: tuple[float, float]):
    """Crea una figura sin usar el estado global de pyplot (seguro en hilos del servidor)."""
    fig = Figure(figsize=figsize, dpi=110)
    return fig, fig.subplots()


def _guardar(fig, zf: zipfile.ZipFile, nombre: str) -> None:
    buffer = io.BytesIO()
    fig.savefig(buffer, format="png", dpi=150, bbox_inches="tight")
    zf.writestr(nombre, buffer.getvalue())


def graficos_png_zip(df: pd.DataFrame) -> bytes:
    """Genera un ZIP con los gráficos estadísticos principales en PNG (alta resolución)."""
    _estilo_mpl()
    validos = df.loc[df["es_valido"]]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
        mensual = temporal.medias_moviles(temporal.serie_mensual(validos), (12,))
        if not mensual.empty:
            fig, ax = _nueva_figura(figsize=(10, 4.2))
            ax.plot(mensual["periodo"], mensual["valor"], color=SERIES[0], lw=1.6, label="Precio medio mensual")
            ax.plot(mensual["periodo"], mensual["mm_12"], color=SERIES[1], lw=2, label="Media móvil 12 meses")
            ax.set(title="Serie temporal del precio medio mensual", xlabel="Periodo", ylabel="Precio (Bs/lb)")
            ax.legend(frameon=False)
            _guardar(fig, zf, "01_serie_temporal.png")
        anual = temporal.serie_anual(validos)
        if not anual.empty:
            fig, ax = _nueva_figura(figsize=(10, 4.2))
            ax.bar(anual["anio"].astype(str), anual["media"], color=SERIES[0], width=0.7)
            ax.set(title="Precio medio anual", xlabel="Año", ylabel="Precio medio (Bs/lb)")
            ax.tick_params(axis="x", rotation=45)
            _guardar(fig, zf, "02_barras_anual.png")
        if len(validos):
            fig, ax = _nueva_figura(figsize=(8, 4.2))
            sns.histplot(validos["precio_bs_lb"], bins=stats_service.numero_clases_sturges(len(validos)), kde=True,
                         color=SERIES[0], ax=ax, edgecolor="white")
            ax.axvline(validos["precio_bs_lb"].mean(), color=SERIES[2], lw=1.5, label="Media")
            ax.axvline(validos["precio_bs_lb"].median(), color=SERIES[1], lw=1.5, ls="-.", label="Mediana")
            ax.set(title="Distribución del precio", xlabel="Precio (Bs/lb)", ylabel="Frecuencia")
            ax.legend(frameon=False)
            _guardar(fig, zf, "03_histograma.png")
        if validos["calidad"].notna().any():
            orden = [c for c in COLOR_CALIDAD if c in validos["calidad"].unique()]
            fig, ax = _nueva_figura(figsize=(8, 4.2))
            sns.boxplot(data=validos, x="calidad", y="precio_bs_lb", order=orden or None,
                        palette=[COLOR_CALIDAD.get(c, SERIES[0]) for c in orden] or None, ax=ax, fliersize=1.5,
                        hue="calidad" if orden else None, legend=False)
            ax.set(title="Precio por calidad", xlabel="Calidad", ylabel="Precio (Bs/lb)")
            _guardar(fig, zf, "04_boxplot_calidad.png")
        if validos["regional"].notna().any():
            orden = validos.groupby("regional")["precio_bs_lb"].median().sort_values().index.tolist()
            fig, ax = _nueva_figura(figsize=(9, 6.5))
            sns.boxplot(data=validos, y="regional", x="precio_bs_lb", order=orden, color=SERIES[0], ax=ax,
                        fliersize=1.2)
            ax.set(title="Precio por regional", xlabel="Precio (Bs/lb)", ylabel="")
            _guardar(fig, zf, "05_boxplot_regional.png")
        pivot = temporal.pivot_anio_mes(validos)
        if not pivot.empty:
            fig, ax = _nueva_figura(figsize=(10, 6))
            sns.heatmap(pivot, cmap=sns.blend_palette(SECUENCIAL_CLARO, as_cmap=True), annot=True, fmt=".1f",
                        annot_kws={"size": 7}, cbar_kws={"label": "Bs/lb"}, xticklabels=MESES_CORTOS, ax=ax,
                        linewidths=0.5, linecolor="white")
            ax.set(title="Precio medio por año y mes", xlabel="Mes", ylabel="Año")
            _guardar(fig, zf, "06_mapa_calor_anio_mes.png")
        matriz = stats_service.matriz_correlacion(validos, ["precio_bs_lb", "cantidad_lb", "monto_bs", "anio", "mes"])
        if not matriz.empty:
            fig, ax = _nueva_figura(figsize=(6.5, 5.2))
            sns.heatmap(matriz, annot=True, fmt=".2f", cmap="RdBu_r", vmin=-1, vmax=1, ax=ax, square=True,
                        linewidths=0.5, linecolor="white")
            ax.set(title="Matriz de correlación (Pearson)")
            _guardar(fig, zf, "07_matriz_correlacion.png")
        estaciones = temporal.comparacion_estaciones(validos)
        if not estaciones.empty:
            fig, ax = _nueva_figura(figsize=(8, 4.2))
            sub = temporal.datos_subanuales(validos)
            sns.boxplot(data=sub, x="estacion", y="precio_bs_lb", order=estaciones["estacion"].tolist(),
                        color=SERIES[1], ax=ax, fliersize=1.2)
            ax.set(title="Precio por estación del año", xlabel="Estación", ylabel="Precio (Bs/lb)")
            _guardar(fig, zf, "08_boxplot_estaciones.png")
        res = quality.resumen_calidad(df)
        fig, ax = _nueva_figura(figsize=(8, 3.6))
        dims = ["Completitud", "Validez", "Unicidad", "Consistencia"]
        valores = [res["completitud"], res["validez"], res["unicidad"], res["consistencia"]]
        ax.barh(dims, valores, color=SERIES[0], height=0.55)
        ax.set(xlim=(0, 100), title="Dimensiones de calidad de datos", xlabel="Porcentaje (%)")
        for i, v in enumerate(valores):
            ax.text(min(v, 99) - 1, i, f"{v:.1f} %", va="center", ha="right", color="white", fontsize=9)
        _guardar(fig, zf, "09_calidad_datos.png")
        falt = quality.faltantes_por_campo(df)
        if not falt.empty:
            fig, ax = _nueva_figura(figsize=(8, 3.8))
            ax.barh(falt["etiqueta"], falt["pct"], color=SERIES[5], height=0.55)
            ax.set(title="Datos faltantes por campo", xlabel="Faltantes (%)")
            ax.invert_yaxis()
            _guardar(fig, zf, "10_datos_faltantes.png")
        zf.writestr("LEEME.txt", (
            f"Gráficos generados por {APP_NAME} v{APP_VERSION} el {datetime.now():%d/%m/%Y %H:%M}.\n"
            f"Registros válidos utilizados: {len(validos):,}.\n"
            f"Origen de los datos: {', '.join(df['origen_dato'].dropna().unique())}.\n"))
    return buffer.getvalue()


def informe_html(titulo: str, meta: dict, kpis: list[tuple[str, str]], secciones: list[dict]) -> str:
    """Informe HTML autocontenido con gráficos interactivos Plotly e interpretaciones."""
    partes = []
    incluir_js = True
    for sec in secciones:
        fig_html = ""
        if sec.get("figura") is not None:
            fig_html = sec["figura"].to_html(full_html=False, include_plotlyjs=incluir_js,
                                             config={"displaylogo": False, "responsive": True})
            incluir_js = False
        partes.append(
            f"<section><h2>{sec['titulo']}</h2>{fig_html}"
            f"<p class='interp'>{sec.get('interpretacion', '')}</p></section>")
    tarjetas = "".join(f"<div class='kpi'><span>{k}</span><strong>{v}</strong></div>" for k, v in kpis)
    logo = data_uri(LOGO_FILE)
    logo_html = f'<img class="logo" src="{logo}" alt="ADEPCOCA">' if logo else ""
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{titulo}</title>
<style>
body{{font-family:Inter,'Segoe UI',system-ui,sans-serif;margin:0;background:#F6F5FB;color:#1E1B2E}}
header{{background:linear-gradient(135deg,#6D28D9,#9333EA 55%,#C026D3);color:#fff;padding:24px 32px 28px}}
header .logo{{display:block;height:48px;width:auto;margin-bottom:18px;background:#fff;padding:10px 16px;border-radius:14px;box-shadow:0 8px 24px rgba(30,10,70,.22)}}
header h1{{margin:0;font-size:1.6rem}} header p{{margin:6px 0 0;opacity:.88}}
main{{max-width:1100px;margin:0 auto;padding:24px 16px}}
.kpis{{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin-bottom:20px}}
.kpi{{background:#fff;border:1px solid #ECE9F4;border-radius:14px;padding:14px 16px;box-shadow:0 8px 24px rgba(40,24,90,.06)}}
.kpi span{{display:block;font-size:.75rem;text-transform:uppercase;letter-spacing:.04em;color:#6B6880}}
.kpi strong{{font-size:1.3rem}}
section{{background:#fff;border:1px solid #ECE9F4;border-radius:16px;padding:18px;margin-bottom:18px;box-shadow:0 8px 24px rgba(40,24,90,.05)}}
section h2{{font-size:1.1rem;margin:0 0 8px;color:#6D28D9}}
.interp{{border-left:3px solid #7C3AED;padding:8px 12px;background:#F4F0FF;border-radius:8px;font-size:.92rem}}
footer{{text-align:center;font-size:.8rem;color:#6B6880;padding:20px}}
</style></head><body>
<header>{logo_html}<h1>{titulo}</h1><p>{meta.get('nombre', '')} · Generado el {datetime.now():%d/%m/%Y %H:%M}</p></header>
<main><div class="kpis">{tarjetas}</div>{''.join(partes)}</main>
<footer>{APP_NAME} v{APP_VERSION} · Proyecto académico de Ciencia de Datos · Metodología CRISP-DM</footer>
</body></html>"""
