"""Módulo 1 · Dashboard general: resumen del pronóstico, indicadores clave, evolución y calidad del dataset."""
from __future__ import annotations

import numpy as np
import pandas as pd
import streamlit as st

from components import charts
from components.filters import barra_filtros
from components.icons import icono
from components.kpi import KPI, tarjetas_kpi
from components.layout import (
    aviso_origen,
    bloque_html,
    cabecera_tarjeta,
    contenedor,
    e,
    encabezado_pagina,
    sin_datos,
    tarjeta,
)
from components.widgets import (
    ItemProgreso,
    ItemVariacion,
    avatar,
    etiqueta,
    ilustracion_heroe,
    lista_progreso,
    lista_variaciones,
    medidor_circular,
    mini_tarjetas,
    tarjeta_resumen,
    tabla_html,
)
from services import forecast, quality, state, stats_service
from services.temporal import serie_mensual
from utils.config import (
    COLOR_AZUL_KPI,
    COLOR_CALIDAD,
    COLOR_NARANJA,
    COLOR_PROVINCIA,
    COLOR_ROSA,
    COLOR_TIPO_REGISTRO,
    COLOR_TURQUESA,
    COLOR_VIOLETA,
    ESTADO_COLOR,
    MESES,
    PROVINCIA_POR_REGIONAL,
    PROVINCIAS,
)
from utils.formatters import fmt_fecha, fmt_int, fmt_num, fmt_pct, fmt_periodo

MODELOS_RAPIDOS = ("ultimo_valor", "lineal", "ridge", "estacional_ingenuo")
HORIZONTES = {"6 meses": 6, "12 meses": 12, "24 meses": 24}
HISTORIA = {"3 años": 36, "6 años": 72, "Todo": 10_000}
COLOR_SIN_PROVINCIA = "#8D8AA0"


def _texto(valor, defecto: str = "—") -> str:
    """Texto de una celda (los valores faltantes se muestran con el texto por defecto)."""
    return str(valor) if valor is not None and pd.notna(valor) and str(valor).strip() else defecto


# ---------------------------------------------------------------------------
# Cálculos
# ---------------------------------------------------------------------------
def _variacion_interanual(mensual: pd.DataFrame) -> float | None:
    """Variación del promedio de los últimos 12 meses frente a los 12 anteriores (%)."""
    valores = mensual.dropna(subset=["valor"])["valor"]
    if len(valores) < 24:
        return None
    reciente, previo = valores.iloc[-12:].mean(), valores.iloc[-24:-12].mean()
    return float((reciente / previo - 1) * 100) if previo else None


def _indice_estacional(validos: pd.DataFrame) -> pd.DataFrame:
    """Índice estacional por razón al promedio anual (solo años con los 12 meses observados)."""
    sub = validos.dropna(subset=["anio", "mes"]).groupby(["anio", "mes"])["precio_bs_lb"].mean().reset_index()
    if sub.empty:
        return pd.DataFrame(columns=["mes", "indice"])
    sub["indice"] = (sub["precio_bs_lb"] / sub.groupby("anio")["precio_bs_lb"].transform("mean") - 1) * 100
    completos = sub.groupby("anio")["mes"].transform("nunique") == 12
    if not completos.any():
        return pd.DataFrame(columns=["mes", "indice"])
    return sub[completos].groupby("mes")["indice"].mean().reset_index()


def _variaciones_regionales(validos: pd.DataFrame, n: int = 5) -> tuple[list[ItemVariacion], str]:
    """Regionales con mayor cambio del precio medio entre los dos últimos meses observados."""
    meses = sorted(validos["periodo"].dropna().unique())
    if len(meses) < 2:
        return [], ""
    m0, m1 = pd.Timestamp(meses[-2]), pd.Timestamp(meses[-1])
    tabla = (validos[validos["periodo"].isin([m0, m1])].groupby(["regional", "periodo"])["precio_bs_lb"].mean()
             .unstack().dropna())
    if tabla.empty or m0 not in tabla.columns or m1 not in tabla.columns:
        return [], ""
    tabla["var"] = (tabla[m1] / tabla[m0] - 1) * 100
    tabla = tabla.reindex(tabla["var"].abs().sort_values(ascending=False).index).head(n)
    items = []
    for regional, fila in tabla.iterrows():
        provincia = PROVINCIA_POR_REGIONAL.get(regional, "Sin provincia")
        items.append(ItemVariacion(
            nombre=str(regional), color=COLOR_PROVINCIA.get(provincia, COLOR_SIN_PROVINCIA), etiqueta_txt=provincia,
            subtitulo=f"{charts.etiqueta_mes(m1)}: {fmt_num(fila[m1], 2)} Bs/lb · antes {fmt_num(fila[m0], 2)}",
            variacion=float(fila["var"])))
    return items, f"{charts.etiqueta_mes(m0)} → {charts.etiqueta_mes(m1)}"


# ---------------------------------------------------------------------------
# Bloques de la página
# ---------------------------------------------------------------------------
def _heroe(validos: pd.DataFrame, mensual: pd.DataFrame, res: dict | None, horizonte: int) -> None:
    c_heroe, c_resumen = st.columns([1.9, 1], gap="medium")
    with c_heroe, contenedor("hero"):
        texto, arte = st.columns([1.5, 1], vertical_alignment="center")
        with texto:
            meses = int(mensual["valor"].notna().sum())
            bloque_html(f"""
<div class="ac-hero-title">Predicción del precio de la hoja de coca <span>con Machine Learning</span></div>
<div class="ac-hero-text">Pronóstico mensual por libra validado con backtesting temporal, intervalos de confianza al
80 % y 95 % y comparación frente a modelos de referencia.</div>
<div class="ac-hero-stats" style="margin:14px 0 14px">
  <div class="ac-hero-stat"><b>{fmt_int(meses)}</b>meses de historia</div>
  <div class="ac-hero-stat"><b>{fmt_int(validos['regional'].nunique())}</b>regionales</div>
  <div class="ac-hero-stat"><b>{len(forecast.MODELOS_PRONOSTICO)}</b>modelos comparables</div>
</div>""")
            b1, b2 = st.columns(2)
            with b1, st.container(key="ac_btnp_heroe"):
                st.page_link("views/prediccion.py", label="Generar pronóstico", icon=":material/trending_up:",
                             width="stretch")
            with b2, st.container(key="ac_btns_heroe"):
                st.page_link("views/laboratorio_ml.py", label="Laboratorio de ML", icon=":material/science:",
                             width="stretch")
        with arte:
            bloque_html(f'<div class="ac-hero-art">{ilustracion_heroe()}</div>')
    with c_resumen:
        if res and res.get("ok"):
            fc, hist = res["pronostico"], res["historico"]
            ultimo, primero, final = hist.iloc[-1], fc.iloc[0], fc.iloc[-1]
            cambio = (final["estimacion"] / ultimo["y"] - 1) * 100
            rmse = res["tabla"].set_index("modelo").loc[res["modelo"], "RMSE"]
            nombre = forecast.MODELOS_PRONOSTICO[res["modelo"]].replace("Referencia: ", "")
            tarjeta_resumen(
                "Resumen del pronóstico",
                [("calendar", f"Último observado · {charts.etiqueta_mes(ultimo['periodo'])}", f"{fmt_num(ultimo['y'], 2)} Bs/lb"),
                 ("trending_up", f"Próximo mes · {charts.etiqueta_mes(primero['periodo'])}",
                  f"{fmt_num(primero['estimacion'], 2)} Bs/lb"),
                 ("target", f"Al mes {horizonte} · {charts.etiqueta_mes(final['periodo'])}",
                  f"{fmt_num(final['estimacion'], 2)} Bs/lb"),
                 ("activity", "Variación esperada", f"{'+' if cambio >= 0 else ''}{fmt_num(cambio, 1)} %"),
                 ("gauge", "Error típico (RMSE)", f"{fmt_num(rmse, 2)} Bs/lb")],
                subtitulo=f"Modelo {nombre} · selección por menor error en el backtesting",
                nota="Estimación académica: no constituye una cotización oficial de ADEPCOCA.")
        else:
            mensaje = res.get("mensaje") if res else "No hay datos suficientes."
            tarjeta_resumen("Resumen del pronóstico", [("info", "Pronóstico no disponible", "—")],
                              subtitulo="Ajuste los filtros para incluir más meses", nota=mensaje)


def _kpis(df: pd.DataFrame, validos: pd.DataFrame, mensual: pd.DataFrame, res: dict | None) -> None:
    resumen = quality.resumen_calidad(df)
    con_fecha = df.dropna(subset=["fecha"])
    if con_fecha.empty or validos.empty:
        return
    fila_max = validos.loc[validos["precio_bs_lb"].idxmax()]
    fila_min = validos.loc[validos["precio_bs_lb"].idxmin()]
    interanual = _variacion_interanual(mensual)
    if res and res.get("ok"):
        proximo = res["pronostico"].iloc[0]
        ultimo = res["historico"].iloc[-1]
        cambio = (proximo["estimacion"] / ultimo["y"] - 1) * 100
        kpi_pron = KPI("Pronóstico próximo mes", fmt_num(proximo["estimacion"], 2),
                       f"{fmt_periodo(proximo['periodo'])} · IC 95 %: {fmt_num(proximo.get('li_95', np.nan), 1)}–"
                       f"{fmt_num(proximo.get('ls_95', np.nan), 1)}", "trending_up", COLOR_NARANJA, "Bs/lb",
                       delta=cambio, delta_texto="vs. último mes observado")
    else:
        kpi_pron = KPI("Pronóstico próximo mes", "—", "Se requieren al menos 36 meses con datos", "trending_up",
                       COLOR_NARANJA)
    tarjetas_kpi([
        KPI("Precio promedio", fmt_num(validos["precio_bs_lb"].mean(), 2),
            f"Mediana {fmt_num(validos['precio_bs_lb'].median(), 2)} · desv. {fmt_num(validos['precio_bs_lb'].std(), 2)}",
            "coins", COLOR_VIOLETA, "Bs/lb", delta=interanual, delta_texto="últimos 12 meses vs. 12 previos"),
        kpi_pron,
        KPI("Registros válidos", fmt_int(resumen["validos"]), f"{fmt_pct(resumen['validez'])} del total · "
            f"{fmt_int(resumen['duplicados'])} duplicados excluidos", "check_circle", COLOR_TURQUESA),
        KPI("Datos completos", fmt_pct(resumen["completitud"]), f"{fmt_int(resumen['completos'])} registros con todos "
            "los campos clave", "pie", COLOR_AZUL_KPI),
    ], estilo="cabecera")
    serie_reciente = mensual.dropna(subset=["valor"])["valor"].tail(60).tolist()
    tarjetas_kpi([
        KPI("Total de registros", fmt_int(len(df)), f"{fmt_int(df['regional'].nunique())} regionales · "
            f"{fmt_int(df['calidad'].nunique())} calidades", "database", COLOR_VIOLETA),
        KPI("Precio máximo histórico", fmt_num(fila_max["precio_bs_lb"], 2),
            f"{fmt_fecha(fila_max['fecha'])} · {fila_max['regional']}", "trending_up", COLOR_ROSA, "Bs/lb"),
        KPI("Precio mínimo histórico", fmt_num(fila_min["precio_bs_lb"], 2),
            f"{fmt_fecha(fila_min['fecha'])} · {fila_min['regional']}", "trending_down", COLOR_AZUL_KPI, "Bs/lb"),
        KPI("Periodo histórico", f"{con_fecha['fecha'].min():%Y} – {con_fecha['fecha'].max():%Y}",
            f"{fmt_int(con_fecha['periodo'].nunique())} meses · último registro {fmt_fecha(con_fecha['fecha'].max())}",
            "calendar", COLOR_TURQUESA, serie=serie_reciente),
    ])


def _grafico_pronostico(res: dict | None, mensual: pd.DataFrame, subt: str) -> None:
    with tarjeta("dash_pronostico"):
        izq, der = st.columns([1.6, 1], vertical_alignment="center")
        with izq:
            if res and res.get("ok"):
                nombre = forecast.MODELOS_PRONOSTICO[res["modelo"]].replace("Referencia: ", "")
                cabecera_tarjeta("Evolución y pronóstico del precio por libra", f"{subt} · modelo {nombre}",
                                 "line_chart")
            else:
                cabecera_tarjeta("Evolución histórica del precio por libra", subt, "line_chart")
        with der, st.container(horizontal_alignment="right", key="ac_ctrl_horizonte"):
            st.segmented_control("Horizonte del pronóstico", list(HORIZONTES), key="dash_horizonte",
                                 default="12 meses", required=True, label_visibility="collapsed",
                                 help="Meses que se proyectan hacia adelante")
        if not (res and res.get("ok")):
            charts.mostrar(charts.serie_temporal(mensual, None, altura=430), "dash_serie")
            return
        izq, der = st.columns([2.4, 1], vertical_alignment="center")
        with izq:
            leyenda = "".join(f'<span class="ac-legend-item"><i class="{forma}" style="--c:{color}"></i>{e(nombre)}</span>'
                              for nombre, color, forma in charts.LEYENDA_PRONOSTICO)
            bloque_html(f'<div class="ac-legend">{leyenda}</div>')
        with der, st.container(horizontal_alignment="right", key="ac_ctrl_historia"):
            vista = st.segmented_control("Historia visible", list(HISTORIA), key="dash_historia", default="6 años",
                                         required=True, label_visibility="collapsed",
                                         help="Años de historia observada que se muestran antes del pronóstico")
        fig = charts.pronostico(res["historico"], res["pronostico"], None, meses_historia=HISTORIA.get(vista, 72),
                                backtest=res["backtest"], modelo_backtest=res["modelo"], altura=420,
                                selector=False, leyenda=False)
        charts.mostrar(fig, "dash_pronostico", forecast.interpretar_pronostico(res), "Interpretación del pronóstico")


def _medidor(res: dict | None) -> None:
    with tarjeta("dash_precision"):
        cabecera_tarjeta("Precisión del modelo", "100 − MAPE del backtesting (un mes adelante)", "target")
        if not (res and res.get("ok")):
            st.caption("Disponible cuando la selección tiene al menos 36 meses con datos.")
            return
        tabla = res["tabla"].set_index("modelo")
        fila = tabla.loc[res["modelo"]]
        precision = max(0.0, 100 - float(fila["MAPE (%)"]))
        medidor_circular(precision, "Precisión", fmt_pct(precision), "dash_precision",
                         leyenda=f"Modelo: {forecast.MODELOS_PRONOSTICO[res['modelo']]}")
        ref = tabla.loc["ultimo_valor"] if "ultimo_valor" in tabla.index else None
        items = []
        for metrica, unidad in (("RMSE", "Bs/lb"), ("MAE", "Bs/lb"), ("MAPE (%)", "%")):
            valor = float(fila[metrica])
            if ref is not None and float(ref[metrica]) > 0:
                relativo = valor / float(ref[metrica]) * 100
                nota = f"Referencia ingenua: {fmt_num(ref[metrica], 2)} ({fmt_num(relativo - 100, 0)} %)"
            else:
                relativo, nota = 100.0, ""
            items.append((metrica.replace(" (%)", ""), f"{fmt_num(valor, 2)} {unidad}", relativo, COLOR_VIOLETA, nota))
        mini_tarjetas(items, columnas=1)
        st.caption("Barra: error del modelo como porcentaje del error de la referencia ingenua (más corta = mejor).")


def _intervalos(res: dict | None) -> None:
    with tarjeta("dash_intervalos"):
        cabecera_tarjeta("Pronóstico mensual e intervalos de confianza",
                         "Barra clara: intervalo al 95 % · barra intensa: 80 % · línea: estimación puntual",
                         "calendar_range")
        if res and res.get("ok"):
            fc = res["pronostico"]
            ancho_ini = fc.iloc[0]["ls_95"] - fc.iloc[0]["li_95"]
            ancho_fin = fc.iloc[-1]["ls_95"] - fc.iloc[-1]["li_95"]
            charts.mostrar(charts.intervalos_pronostico(fc, altura=360), "dash_intervalos",
                           f"La amplitud del intervalo al 95 % crece de {fmt_num(ancho_ini, 2)} Bs/lb en el primer mes a "
                           f"{fmt_num(ancho_fin, 2)} Bs/lb al final del horizonte: cada mes proyectado usa estimaciones "
                           "previas, por lo que la incertidumbre se acumula.", "Lectura del gráfico")
        else:
            st.caption("Sin pronóstico para la selección actual.")


def _provincias(validos: pd.DataFrame) -> None:
    with tarjeta("dash_provincias"):
        izq, der = st.columns([1.6, 1], vertical_alignment="center")
        with izq:
            cabecera_tarjeta("Precio medio por provincia", "Promedio de los registros válidos", "bar_chart")
        with der, st.container(horizontal_alignment="right", key="ac_ctrl_provincia"):
            vista = st.segmented_control("Agrupación", ["Anual", "Trimestral"], default="Anual", required=True,
                                         key="dash_vista_prov", label_visibility="collapsed")
        provincias = [p for p in PROVINCIAS if p in validos["provincia"].unique()]
        if not provincias:
            st.caption("Sin provincias en la selección.")
            return
        base = validos.dropna(subset=["anio"])
        if vista == "Trimestral":
            base = base.dropna(subset=["trimestre"]).assign(
                grupo=lambda d: "T" + d["trimestre"].astype(int).astype(str) + " " + d["anio"].astype(int).astype(str),
                orden=lambda d: d["anio"].astype(int) * 10 + d["trimestre"].astype(int))
            n = 8
        else:
            base = base.assign(grupo=lambda d: d["anio"].astype(int).astype(str), orden=lambda d: d["anio"].astype(int))
            n = 7
        tabla = base.groupby(["orden", "grupo", "provincia"])["precio_bs_lb"].mean().unstack("provincia").reset_index()
        tabla = tabla.sort_values("orden").tail(n)
        provincias = [p for p in provincias if p in tabla.columns]
        fig = charts.barras_pista(tabla, "grupo", provincias, provincias, [COLOR_PROVINCIA[p] for p in provincias],
                                  eje_y="Precio medio (Bs/lb)", altura=360, etiquetar_ultimo=False)
        ultimo = tabla.iloc[-1]
        valores = {p: ultimo[p] for p in provincias if pd.notna(ultimo[p])}
        texto = None
        if len(valores) > 1:
            mayor, menor = max(valores, key=valores.get), min(valores, key=valores.get)
            texto = (f"En {ultimo['grupo']} el precio medio más alto corresponde a {mayor} ({fmt_num(valores[mayor], 2)} "
                     f"Bs/lb) y el más bajo a {menor} ({fmt_num(valores[menor], 2)} Bs/lb). Las barras de un mismo "
                     "periodo comparten la pista de fondo para facilitar la comparación.")
        charts.mostrar(fig, "dash_provincias", texto)


def _ranking_regional(validos: pd.DataFrame) -> None:
    with tarjeta("dash_regional"):
        cabecera_tarjeta("Ranking de precio medio por regional", "Ordenado de mayor a menor · color por provincia",
                         "map_pin")
        por_reg = stats_service.estadisticas_por_grupo(validos, "regional")
        if por_reg.empty:
            st.caption("Sin datos.")
            return
        por_reg["provincia"] = por_reg["regional"].map(PROVINCIA_POR_REGIONAL).fillna("Sin provincia")
        orden = [p for p in PROVINCIAS if p in por_reg["provincia"].unique()] + (
            ["Sin provincia"] if (por_reg["provincia"] == "Sin provincia").any() else [])
        colores = {**COLOR_PROVINCIA, "Sin provincia": COLOR_SIN_PROVINCIA}
        fig = charts.barras_progreso(por_reg, "regional", "media", eje_x="Precio medio (Bs/lb)", grupo="provincia",
                                     colores=colores, orden_grupos=orden)
        charts.mostrar(fig, "dash_regional", stats_service.interpretar_grupos(
            por_reg.sort_values("media", ascending=False), "regional") if len(por_reg) > 1 else None)


def _composicion(df: pd.DataFrame, validos: pd.DataFrame) -> None:
    with tarjeta("dash_composicion"):
        cabecera_tarjeta("Registros por provincia", "Participación de cada provincia en la selección", "pie")
        conteo = df["provincia"].fillna("Sin provincia").value_counts()
        orden = [p for p in PROVINCIAS if p in conteo.index] + [p for p in conteo.index if p not in PROVINCIAS]
        colores = [COLOR_PROVINCIA.get(p, COLOR_SIN_PROVINCIA) for p in orden]
        charts.mostrar(charts.dona(orden, [int(conteo[p]) for p in orden], colores, fmt_int(int(conteo.sum())),
                                   "registros", altura=300), "dash_dona")
        bloque_html('<div class="ac-ch-title" style="font-size:.95rem;margin:6px 0 10px">Precio medio por calidad</div>')
        por_cal = stats_service.estadisticas_por_grupo(validos, "calidad")
        if por_cal.empty:
            return
        maximo = float(por_cal["media"].max()) or 1.0
        orden_cal = [c for c in COLOR_CALIDAD if c in por_cal["calidad"].values] + [
            c for c in por_cal["calidad"] if c not in COLOR_CALIDAD]
        por_cal = por_cal.set_index("calidad").loc[orden_cal].reset_index()
        mini_tarjetas([(str(f["calidad"]), f"{fmt_num(f['media'], 2)} Bs/lb", f["media"] / maximo * 100,
                        COLOR_CALIDAD.get(f["calidad"], COLOR_VIOLETA), f"{fmt_int(f['registros'])} registros")
                       for _, f in por_cal.iterrows()], columnas=2)


def _ultimos_registros(df: pd.DataFrame) -> None:
    with tarjeta("dash_ultimos"):
        cabecera_tarjeta("Últimos registros", "Ordenados por fecha descendente", "table")
        ultimos = df.sort_values("fecha", ascending=False, na_position="last").head(10)
        filas = []
        for _, f in ultimos.iterrows():
            regional = _texto(f.get("regional"))
            provincia = _texto(f.get("provincia"), "Sin provincia")
            color_prov = COLOR_PROVINCIA.get(provincia, COLOR_SIN_PROVINCIA)
            calidad = _texto(f.get("calidad"))
            tipo = _texto(f.get("tipo_registro"))
            atipico = f.get("es_atipico")
            marca = etiqueta("Atípico", ESTADO_COLOR["advertencia"]) if pd.notna(atipico) and bool(atipico) else ""
            filas.append([
                f'<div class="ac-persona">{avatar(regional, color_prov)}<div><b>{e(regional)}</b>'
                f'<small>{e(provincia)}</small></div></div>',
                e(fmt_fecha(f["fecha"])),
                etiqueta(calidad, COLOR_CALIDAD.get(calidad, COLOR_VIOLETA)) if calidad != "—" else "—",
                e(fmt_num(f["cantidad_lb"], 0)),
                f'<span class="ac-precio">{marca}<b>{e(fmt_num(f["precio_bs_lb"], 2))}</b></span>',
                etiqueta(tipo, COLOR_TIPO_REGISTRO.get(tipo, COLOR_VIOLETA), punto=True),
            ])
        tabla_html([("Regional", ""), ("Fecha", ""), ("Calidad", ""), ("Cantidad (lb)", "num"),
                    ("Precio (Bs/lb)", "num"), ("Tipo", "")], filas)
        st.caption("Los precios atípicos (IQR) se marcan junto al valor. Vista completa, búsqueda y descarga en "
                   "«Gestión del dataset».")


def _variaciones(validos: pd.DataFrame) -> None:
    with tarjeta("dash_variaciones"):
        items, periodo = _variaciones_regionales(validos)
        cabecera_tarjeta("Mayores variaciones del último mes", periodo or "Cambio del precio medio por regional",
                         "activity")
        if not items:
            st.caption("Se necesitan al menos dos meses con datos.")
            return
        lista_variaciones(items)
        st.caption("Flecha roja: aumento · flecha azul: disminución del precio medio mensual de la regional.")


def _estacionalidad(validos: pd.DataFrame) -> None:
    with tarjeta("dash_estacional"):
        cabecera_tarjeta("Patrón estacional del precio",
                         "Rojo: meses por encima del promedio anual · azul: por debajo", "sun")
        indices = _indice_estacional(validos)
        if indices.empty:
            st.caption("Se requiere al menos un año completo (12 meses) para estimar el patrón estacional.")
            return
        alto, bajo = indices.loc[indices["indice"].idxmax()], indices.loc[indices["indice"].idxmin()]
        texto =(f"En promedio, {MESES[int(alto['mes']) - 1].lower()} es el mes más caro ({'+' if alto['indice'] >= 0 else ''}"
                 f"{fmt_num(alto['indice'], 1)} % sobre el promedio de su año) y {MESES[int(bajo['mes']) - 1].lower()} el "
                 f"más barato ({fmt_num(bajo['indice'], 1)} %). Los modelos de pronóstico capturan este patrón con las "
                 "variables seno y coseno del mes y el rezago de 12 meses.")
        charts.mostrar(charts.indice_estacional(indices, altura=330), "dash_estacional", texto)


def _calidad(df: pd.DataFrame) -> None:
    with tarjeta("dash_calidad"):
        resumen = quality.resumen_calidad(df)
        nivel_global, _ = quality.nivel_calidad(resumen["indice_global"])
        cabecera_tarjeta("Calidad del dataset", "Registros que cumplen cada dimensión", "shield_check",
                         insignia=f"Índice global {fmt_pct(resumen['indice_global'])} · {nivel_global}")
        dimensiones = [
            ("Completitud", resumen["completitud"], f"{fmt_int(resumen['completos'])} registros con todos los campos clave",
             "check_circle"),
            ("Validez", resumen["validez"], f"{fmt_int(resumen['validos'])} registros válidos para el análisis", "target"),
            ("Unicidad", resumen["unicidad"], f"{fmt_int(resumen['duplicados'])} duplicados exactos excluidos", "copy"),
            ("Consistencia", resumen["consistencia"], f"{fmt_int(resumen['inconsistentes'])} registros con "
             "inconsistencias", "layers"),
        ]
        items = []
        for nombre, valor, nota, ic in dimensiones:
            nivel, clave = quality.nivel_calidad(valor)
            items.append(ItemProgreso(nombre, valor, f"{fmt_pct(valor)} · {nivel}", nota, ESTADO_COLOR[clave],
                                      nombre_icono=ic))
        lista_progreso(items)
        st.caption(f"{fmt_int(resumen['atipicos'])} atípicos identificados por IQR ({fmt_pct(resumen['pct_atipicos'], 2)}), "
                   "conservados en el análisis.")


# ---------------------------------------------------------------------------
# Página
# ---------------------------------------------------------------------------
def render() -> None:
    estado = state.coca()
    chips = None
    if estado and estado["proc"]["fecha"].notna().any():
        fechas = estado["proc"]["fecha"]
        chips = [("calendar", f"{fmt_fecha(fechas.min())} – {fmt_fecha(fechas.max())}")]
    encabezado_pagina("Dashboard general", "Resumen del pronóstico y visión consolidada de los precios por libra de "
                      "hoja de coca en las 17 regionales.", "gauge", chips)
    if not estado:
        sin_datos("No hay un dataset activo. Cargue uno en «Gestión del dataset».")
        return
    df_total = estado["proc"]
    aviso_origen(df_total)
    df, filtros_txt = barra_filtros(df_total, "dash")
    if df.empty:
        sin_datos()
        return
    validos = df.loc[df["es_valido"]]
    if validos.empty:
        sin_datos("La selección no contiene registros válidos de precio.")
        return
    subt = f"Filtros: {filtros_txt}" if filtros_txt else "Todas las regionales y calidades"
    mensual = serie_mensual(validos)
    horizonte = HORIZONTES.get(st.session_state.get("dash_horizonte") or "12 meses", 12)
    panel = forecast.serie_objetivo(df)
    res = state.pronostico_cache(panel, MODELOS_RAPIDOS, horizonte) if not panel.empty else None

    _heroe(validos, mensual, res, horizonte)
    _kpis(df, validos, mensual, res)

    c1, c2 = st.columns([2.25, 1], gap="medium")
    with c1:
        _grafico_pronostico(res, mensual, subt)
    with c2:
        _medidor(res)

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        _intervalos(res)
    with c2:
        _provincias(validos)

    c1, c2 = st.columns([1.35, 1], gap="medium")
    with c1:
        _ranking_regional(validos)
    with c2:
        _composicion(df, validos)

    c1, c2 = st.columns([1.75, 1], gap="medium")
    with c1:
        _ultimos_registros(df)
    with c2:
        _variaciones(validos)

    c1, c2 = st.columns(2, gap="medium")
    with c1:
        _estacionalidad(validos)
    with c2:
        _calidad(df)


render()
