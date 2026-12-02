"""Proceso ETL de preparación y limpieza de los registros de precios.

Principios metodológicos aplicados:

* Los valores atípicos se IDENTIFICAN mediante el rango intercuartílico (IQR),
  pero nunca se eliminan: pueden corresponder a variaciones históricas reales.
* Los valores faltantes NO se inventan. La imputación es opcional, se documenta
  y cada registro imputado queda marcado (``estado_precio = "Imputado"``).
* Los duplicados se marcan; su eliminación es opcional y queda registrada.
* Cada paso queda en una bitácora para el reporte "antes y después".
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from datetime import datetime
from difflib import get_close_matches

import numpy as np
import pandas as pd

from services.column_mapper import inferir_moneda, inferir_unidad_peso
from utils.config import (
    CALIDADES,
    EPOCA_POR_MES,
    ESTACION_POR_MES,
    ESTADO_FALTANTE,
    ESTADO_IMPUTADO,
    ESTADO_OBSERVADO,
    LIBRAS_POR_UNIDAD,
    MESES,
    ORIGEN_REAL,
    ORIGEN_SIMULADO,
    PROVINCIA_POR_REGIONAL,
    PROVINCIAS,
    RANGO_PRECIO_REFERENCIA,
    REGIONAL_NOMBRES,
    TIPO_CAMBIO_BS_USD,
)
from utils.formatters import a_snake_case, normalizar_texto

METODOS_IMPUTACION = {
    "ninguna": "Sin imputación (los faltantes se conservan como faltantes)",
    "mediana_regional_mensual": "Mediana del mismo mes, regional y calidad",
    "interpolacion_lineal": "Interpolación lineal temporal dentro de cada regional y calidad",
}
AGRUPACIONES_IQR = {
    "anio": "Por año (recomendado en series con tendencia)",
    "anio_calidad": "Por año y calidad",
    "global": "Global (todo el periodo)",
}
SINONIMOS_CALIDAD = {
    "Especial": ["especial", "extra", "premium", "selecta", "seleccionada", "primera especial"],
    "Primera": ["primera", "1ra", "1a", "primera calidad", "1"],
    "Segunda": ["segunda", "2da", "2a", "segunda calidad", "2"],
    "Tercera": ["tercera", "3ra", "3a", "tercera calidad", "3"],
}
COLUMNAS_SALIDA = [
    "id_registro", "fecha", "granularidad", "periodo", "anio", "mes", "mes_nombre", "trimestre",
    "estacion", "epoca", "regional", "provincia", "mercado", "calidad", "cantidad_lb",
    "precio_bs_lb", "monto_bs", "origen_dato", "estado_precio", "metodo_imputacion",
    "tipo_registro", "es_duplicado", "es_atipico", "fuera_rango_ref", "inconsistencias",
    "es_valido", "fuente",
]


class ErrorETL(Exception):
    """Error controlado del proceso ETL (por ejemplo, faltan columnas obligatorias)."""


@dataclass
class OpcionesETL:
    """Opciones configurables del proceso ETL."""

    unidad_precio: str = "auto"
    unidad_cantidad: str = "auto"
    moneda: str = "auto"
    tipo_cambio: float = TIPO_CAMBIO_BS_USD
    origen_por_defecto: str = ORIGEN_REAL
    eliminar_duplicados: bool = False
    imputacion: str = "ninguna"
    iqr_k: float = 1.5
    iqr_agrupacion: str = "anio"
    rango_ref_min: float = RANGO_PRECIO_REFERENCIA[0]
    rango_ref_max: float = RANGO_PRECIO_REFERENCIA[1]

    def a_dict(self) -> dict:
        return asdict(self)


# ---------------------------------------------------------------------------
# Conversión de tipos
# ---------------------------------------------------------------------------
def _convertir_numero_texto(valor) -> float:
    """Convierte un texto numérico en float aceptando formatos 1.234,56 / 1,234.56 / 45,5."""
    if valor is None:
        return np.nan
    if isinstance(valor, (int, float, np.integer, np.floating)):
        return float(valor)
    t = str(valor).strip()
    if t == "" or t.lower() in {"nan", "na", "n/a", "null", "none", "-", "s/d", "sd", "s/n"}:
        return np.nan
    t = re.sub(r"(?i)(bs\.?|bob|usd|\$us|us\$|\$|lb|kg)", "", t).replace(" ", "").replace(" ", "")
    if not t:
        return np.nan
    if "," in t and "." in t:
        if t.rfind(",") > t.rfind("."):
            t = t.replace(".", "").replace(",", ".")
        else:
            t = t.replace(",", "")
    elif "," in t:
        partes = t.split(",")
        if len(partes) == 2 and len(partes[1]) != 3:
            t = t.replace(",", ".")
        elif len(partes) > 2 or (len(partes) == 2 and len(partes[1]) == 3 and len(partes[0]) <= 3):
            t = t.replace(",", "")
        else:
            t = t.replace(",", ".")
    try:
        return float(t)
    except ValueError:
        return np.nan


def a_numerico(serie: pd.Series) -> pd.Series:
    """Convierte una serie a numérica tolerando separadores decimales y símbolos monetarios."""
    if pd.api.types.is_numeric_dtype(serie):
        return serie.astype(float)
    unicos = pd.Series(serie.dropna().unique())
    mapa = {v: _convertir_numero_texto(v) for v in unicos}
    return serie.map(mapa).astype(float)


def _detectar_granularidad_texto(valor) -> str | None:
    if valor is None or (isinstance(valor, float) and np.isnan(valor)):
        return None
    t = str(valor).strip()
    if re.fullmatch(r"\d{4}(\.0)?", t):
        return "Anual"
    if re.fullmatch(r"\d{4}[-/.]\d{1,2}|\d{1,2}[-/.]\d{4}", t):
        return "Mensual"
    return "Diaria"


def convertir_fechas(fecha: pd.Series | None, anio: pd.Series | None = None,
                     mes: pd.Series | None = None) -> tuple[pd.Series, pd.Series, int]:
    """Convierte fechas heterogéneas y determina la granularidad de cada registro.

    Devuelve ``(fecha, granularidad, n_invalidas)``. Si no hay columna de fecha se
    construye a partir de año y mes. Los registros sólo con año se marcan "Anual".
    """
    n = len(fecha) if fecha is not None else len(anio)
    indice = fecha.index if fecha is not None else anio.index
    resultado = pd.Series(pd.NaT, index=indice, dtype="datetime64[ns]")
    granularidad = pd.Series(None, index=indice, dtype=object)

    if fecha is not None:
        if pd.api.types.is_datetime64_any_dtype(fecha):
            resultado = pd.to_datetime(fecha, errors="coerce")
            granularidad[:] = "Diaria"
        elif pd.api.types.is_numeric_dtype(fecha):
            valores = fecha.astype(float)
            es_anio = valores.between(1900, 2100)
            es_serial = valores.between(20000, 80000)  # número de serie de Excel
            resultado[es_anio] = pd.to_datetime(valores[es_anio].astype("Int64").astype(str) + "-01-01",
                                                errors="coerce")
            granularidad[es_anio] = "Anual"
            resultado[es_serial] = pd.to_datetime("1899-12-30") + pd.to_timedelta(valores[es_serial], unit="D")
            granularidad[es_serial] = "Diaria"
        else:
            texto = fecha.astype("string").str.strip()
            texto = texto.mask(texto.eq(""))
            gran_txt = texto.map(_detectar_granularidad_texto, na_action="ignore").astype(object)
            iso = texto.str.match(r"^\d{4}[-/.]\d{1,2}([-/.]\d{1,2})?").fillna(False).astype(bool)
            anual = gran_txt.eq("Anual").fillna(False).astype(bool)
            # 1) Formato ISO (año primero): conversión vectorizada y respaldo flexible
            sub_iso = texto[iso & ~anual].str.replace(r"[/.]", "-", regex=True)
            if len(sub_iso):
                parse_iso = pd.to_datetime(sub_iso, errors="coerce", format="ISO8601")
                pendientes = parse_iso.isna() & sub_iso.notna()
                if pendientes.any():
                    parse_iso[pendientes] = pd.to_datetime(sub_iso[pendientes], errors="coerce",
                                                           format="mixed", yearfirst=True)
                resultado[parse_iso.index] = parse_iso
            # 2) Formatos latinos día/mes/año
            otros = ~iso & ~anual & texto.notna()
            if otros.any():
                sub_lat = texto[otros]
                parse_lat = pd.to_datetime(sub_lat, errors="coerce", format="%d/%m/%Y")
                pendientes = parse_lat.isna()
                if pendientes.any():
                    parse_lat[pendientes] = pd.to_datetime(sub_lat[pendientes], errors="coerce",
                                                           format="mixed", dayfirst=True)
                resultado[parse_lat.index] = parse_lat
            # 3) Registros que solo contienen el año
            if anual.any():
                resultado[anual] = pd.to_datetime(texto[anual].str[:4] + "-01-01", errors="coerce")
            granularidad = gran_txt
        # Si todas las fechas son el día 1 y existe más de un mes, la serie es mensual
        validas = resultado.dropna()
        if len(validas) and (granularidad.dropna() == "Diaria").all():
            if (validas.dt.day == 1).all() and validas.dt.month.nunique() > 1:
                granularidad[granularidad == "Diaria"] = "Mensual"
            elif (validas.dt.day == 1).all() and (validas.dt.month == 1).all():
                granularidad[granularidad == "Diaria"] = "Anual"
    else:
        anios = pd.to_numeric(anio, errors="coerce")
        meses = pd.to_numeric(mes, errors="coerce") if mes is not None else pd.Series(np.nan, index=indice)
        con_mes = meses.between(1, 12)
        base = anios.astype("Int64").astype(str)
        resultado = pd.to_datetime(
            np.where(con_mes, base + "-" + meses.fillna(1).astype(int).astype(str).str.zfill(2) + "-01",
                     base + "-01-01"), errors="coerce")
        resultado = pd.Series(resultado, index=indice)
        granularidad = pd.Series(np.where(con_mes, "Mensual", "Anual"), index=indice, dtype=object)

    resultado = pd.to_datetime(resultado, errors="coerce")
    granularidad[resultado.isna()] = None
    n_invalidas = int(resultado.isna().sum())
    return resultado, granularidad, n_invalidas


# ---------------------------------------------------------------------------
# Homologación de texto
# ---------------------------------------------------------------------------
def _mapear_unicos(serie: pd.Series, funcion) -> pd.Series:
    """Aplica una función solo sobre los valores únicos (eficiente en datasets grandes)."""
    unicos = pd.unique(serie.dropna())
    return serie.map({u: funcion(u) for u in unicos}).astype(object)


def _limpiar_valor(valor) -> str | None:
    texto = re.sub(r"\s+", " ", str(valor)).strip()
    return None if texto in ("", "nan", "None", "NaN", "<NA>") else texto


def _limpiar_texto(serie: pd.Series) -> pd.Series:
    """Elimina espacios sobrantes y convierte cadenas vacías en faltantes."""
    return _mapear_unicos(serie, _limpiar_valor)


limpiar_texto = _limpiar_texto


def homologar_regional(serie: pd.Series) -> tuple[pd.Series, dict[str, str], list[str]]:
    """Homologa los nombres de regionales con el catálogo oficial.

    Devuelve la serie homologada, el diccionario de correcciones aplicadas y la
    lista de valores no reconocidos (que se conservan sin modificar).
    """
    limpia = _limpiar_texto(serie)
    catalogo = {normalizar_texto(r): r for r in REGIONAL_NOMBRES}
    claves = list(catalogo.keys())
    mapa: dict[str, str] = {}
    no_reconocidas: list[str] = []
    for valor in limpia.dropna().unique():
        norm = normalizar_texto(valor)
        if norm in catalogo:
            mapa[valor] = catalogo[norm]
            continue
        cercano = get_close_matches(norm, claves, n=1, cutoff=0.86)
        if cercano:
            mapa[valor] = catalogo[cercano[0]]
        else:
            mapa[valor] = str(valor).strip().title()
            no_reconocidas.append(str(valor))
    homologada = limpia.map(mapa)
    correcciones = {k: v for k, v in mapa.items() if k != v and k not in no_reconocidas}
    return homologada, correcciones, sorted(set(no_reconocidas))


def homologar_calidad(serie: pd.Series) -> tuple[pd.Series, dict[str, str]]:
    """Homologa la calidad comercial (Especial, Primera, Segunda, Tercera)."""
    limpia = _limpiar_texto(serie)
    inverso = {normalizar_texto(s): cal for cal, lista in SINONIMOS_CALIDAD.items() for s in lista}
    mapa = {}
    for valor in limpia.dropna().unique():
        norm = normalizar_texto(valor)
        mapa[valor] = inverso.get(norm, str(valor).strip().capitalize())
    homologada = limpia.map(mapa)
    return homologada, {k: v for k, v in mapa.items() if k != v}


def homologar_provincia(serie: pd.Series) -> pd.Series:
    limpia = _limpiar_texto(serie)
    catalogo = {normalizar_texto(p): p for p in PROVINCIAS}
    return _mapear_unicos(limpia, lambda v: catalogo.get(normalizar_texto(v), str(v).title()))


def _origen_de_texto(valor, por_defecto: str) -> str:
    norm = normalizar_texto(valor)
    if re.search(r"simul|sintet|ficticio|demo|generad", norm):
        return ORIGEN_SIMULADO
    if re.search(r"real|oficial|observ|registr|verific", norm):
        return ORIGEN_REAL
    return por_defecto


def clasificar_origen(serie: pd.Series | None, por_defecto: str, n: int, indice) -> pd.Series:
    """Clasifica el origen del dato en Real o Simulado a partir de una columna declarada."""
    if serie is None:
        return pd.Series(por_defecto, index=indice, dtype=object)
    salida = _mapear_unicos(serie, lambda v: _origen_de_texto(v, por_defecto))
    return salida.fillna(por_defecto).astype(object)


# ---------------------------------------------------------------------------
# Perfil de calidad (para el reporte antes/después)
# ---------------------------------------------------------------------------
def perfil_dataset(df: pd.DataFrame, columnas: list[str] | None = None) -> dict:
    """Resume el estado de un dataset: tamaño, nulos, duplicados y tipos de datos.

    Si se indican ``columnas``, los nulos y duplicados se calculan solo sobre ellas
    (útil para excluir columnas de control que están vacías por diseño).
    """
    columnas_visibles = [c for c in (columnas or df.columns) if c in df.columns and not str(c).startswith("_")]
    nulos = df[columnas_visibles].isna().sum()
    return {
        "filas": int(len(df)),
        "columnas": int(len(columnas_visibles)),
        "celdas_nulas": int(nulos[columnas_visibles].sum()) if columnas_visibles else 0,
        "pct_celdas_nulas": float(nulos[columnas_visibles].sum() / max(df[columnas_visibles].size, 1) * 100)
        if columnas_visibles else 0.0,
        "duplicados_exactos": int(df[columnas_visibles].duplicated().sum()) if len(df) else 0,
        "memoria_mb": float(df.memory_usage(deep=True).sum() / 1024 ** 2),
        "nulos_por_columna": {str(k): int(v) for k, v in nulos.items() if k in columnas_visibles},
        "tipos": {str(k): str(v) for k, v in df.dtypes.items() if k in columnas_visibles},
    }


# ---------------------------------------------------------------------------
# Atípicos e imputación
# ---------------------------------------------------------------------------
def marcar_atipicos_iqr(df: pd.DataFrame, columna: str = "precio_bs_lb", k: float = 1.5,
                        agrupacion: str = "anio", mascara: pd.Series | None = None) -> tuple[pd.Series, pd.DataFrame]:
    """Marca valores atípicos con el criterio IQR (Tukey). No elimina registros.

    Devuelve la serie booleana de atípicos y la tabla de límites por grupo.
    """
    mascara = mascara if mascara is not None else df[columna].notna()
    base = df.loc[mascara & df[columna].notna()]
    grupos = {"anio": ["anio"], "anio_calidad": ["anio", "calidad"], "global": []}.get(agrupacion, ["anio"])
    grupos = [g for g in grupos if g in df.columns]
    es_atipico = pd.Series(False, index=df.index)
    if base.empty:
        return es_atipico, pd.DataFrame()
    if grupos:
        q = base.groupby(grupos, dropna=False)[columna].quantile([0.25, 0.75]).unstack()
        q.columns = ["q1", "q3"]
        q["n"] = base.groupby(grupos, dropna=False)[columna].size()
    else:
        q = pd.DataFrame({"q1": [base[columna].quantile(0.25)], "q3": [base[columna].quantile(0.75)],
                          "n": [len(base)]}, index=pd.Index(["Global"], name="grupo"))
    q["iqr"] = q["q3"] - q["q1"]
    q["limite_inferior"] = q["q1"] - k * q["iqr"]
    q["limite_superior"] = q["q3"] + k * q["iqr"]
    if grupos:
        limites = base[grupos].join(q[["limite_inferior", "limite_superior"]], on=grupos)
    else:
        limites = pd.DataFrame({"limite_inferior": q["limite_inferior"].iloc[0],
                                "limite_superior": q["limite_superior"].iloc[0]}, index=base.index)
    fuera = (base[columna] < limites["limite_inferior"]) | (base[columna] > limites["limite_superior"])
    es_atipico.loc[fuera.index] = fuera.to_numpy()
    tabla = q.reset_index()
    conteo = (fuera.groupby([base[g] for g in grupos], dropna=False).sum() if grupos
              else pd.Series([int(fuera.sum())]))
    tabla["n_atipicos"] = conteo.to_numpy() if len(conteo) == len(tabla) else np.nan
    return es_atipico, tabla


def imputar_precios(df: pd.DataFrame, metodo: str) -> tuple[pd.Series, pd.Series, int]:
    """Imputa precios faltantes de forma opcional y documentada.

    Solo se imputan registros con fecha válida. Devuelve el precio resultante,
    la máscara de registros imputados y el número de imputaciones.
    """
    precio = df["precio_bs_lb"].copy()
    faltante = precio.isna() & df["fecha"].notna()
    imputado = pd.Series(False, index=df.index)
    if metodo == "ninguna" or not faltante.any():
        return precio, imputado, 0
    claves = [c for c in ["regional", "calidad"] if c in df.columns and df[c].notna().any()]
    observado = df["estado_precio"].eq(ESTADO_OBSERVADO) & precio.gt(0)
    if metodo == "mediana_regional_mensual":
        grupos = claves + ["periodo"]
        medianas = df.loc[observado].groupby(grupos, dropna=False)["precio_bs_lb"].median()
        valores = df.loc[faltante, grupos].join(medianas.rename("_med"), on=grupos)["_med"]
        precio.loc[valores.index] = valores
    elif metodo == "interpolacion_lineal":
        orden = df.loc[df["fecha"].notna() & (observado | faltante)].sort_values("fecha", kind="stable")
        orden = orden.assign(_p=orden["precio_bs_lb"], _g=0)
        claves_grupo = claves or ["_g"]
        partes = []
        for _, grupo in orden.groupby(claves_grupo, dropna=False, sort=False):
            serie = pd.Series(grupo["_p"].to_numpy(), index=pd.DatetimeIndex(grupo["fecha"]))
            interpolada = serie.interpolate(method="time", limit_area="inside")
            partes.append(pd.Series(interpolada.to_numpy(), index=grupo.index))
        if partes:
            interp = pd.concat(partes)
            precio.loc[faltante] = interp.reindex(precio.index)[faltante]
    imputado = faltante & precio.notna()
    precio.loc[imputado] = precio.loc[imputado].round(2)
    return precio, imputado, int(imputado.sum())


# ---------------------------------------------------------------------------
# Proceso principal
# ---------------------------------------------------------------------------
def ejecutar_etl(df_raw: pd.DataFrame, mapeo: dict[str, str | None], opciones: dict | None = None) -> tuple[pd.DataFrame, dict]:
    """Ejecuta el proceso ETL completo y devuelve ``(dataset_procesado, reporte)``.

    Parámetros
    ----------
    df_raw:
        Dataset original tal como fue leído.
    mapeo:
        Diccionario ``{campo_estándar: columna_original}``.
    opciones:
        Diccionario con los campos de :class:`OpcionesETL`.
    """
    op = OpcionesETL(**(opciones or {}))
    if df_raw is None or df_raw.empty:
        raise ErrorETL("El dataset está vacío.")
    mapeo = {k: v for k, v in mapeo.items() if v and v in df_raw.columns}
    if "precio" not in mapeo:
        raise ErrorETL("No se asignó la columna de precio. Revise la asignación de columnas.")
    if "fecha" not in mapeo and "anio" not in mapeo:
        raise ErrorETL("No se asignó una columna de fecha ni de año. Revise la asignación de columnas.")

    pasos: list[dict] = []

    def registrar(etapa: str, detalle: str, afectados: int = 0) -> None:
        pasos.append({"Paso": len(pasos) + 1, "Etapa": etapa, "Detalle": detalle, "Registros afectados": int(afectados)})

    antes = perfil_dataset(df_raw)
    n = len(df_raw)

    # 1. Normalización de nombres de columnas
    normalizados = {c: a_snake_case(c) for c in df_raw.columns}
    cambios = sum(1 for k, v in normalizados.items() if k != v)
    registrar("Normalización de nombres de columnas",
              f"{cambios} de {len(normalizados)} encabezados normalizados a formato snake_case sin acentos.", 0)

    # 2. Asignación de campos estándar
    out = pd.DataFrame(index=df_raw.index)
    for campo, col in mapeo.items():
        out[campo] = df_raw[col]
    registrar("Asignación de columnas", "Campos estándar asignados: " +
              ", ".join(f"{k} ← '{v}'" for k, v in mapeo.items()) + ".", 0)

    # 3. Estandarización de texto y homologación con catálogos
    correcciones_regional: dict[str, str] = {}
    no_reconocidas: list[str] = []
    if "regional" in out:
        original = out["regional"].astype("string")
        out["regional"], correcciones_regional, no_reconocidas = homologar_regional(out["regional"])
        afectados = int((original.fillna("") != out["regional"].astype("string").fillna("")).sum())
        registrar("Homologación de regionales",
                  f"{len(correcciones_regional)} variantes de escritura homologadas con el catálogo de 17 regionales; "
                  f"{len(no_reconocidas)} valores no reconocidos se conservan.", afectados)
    correcciones_calidad: dict[str, str] = {}
    if "calidad" in out:
        original = out["calidad"].astype("string")
        out["calidad"], correcciones_calidad = homologar_calidad(out["calidad"])
        afectados = int((original.fillna("") != out["calidad"].astype("string").fillna("")).sum())
        registrar("Homologación de calidad", f"{len(correcciones_calidad)} variantes de calidad estandarizadas.", afectados)
    for campo in ["mercado", "fuente", "id_registro"]:
        if campo in out:
            out[campo] = _limpiar_texto(out[campo])
    if "provincia" in out:
        out["provincia"] = homologar_provincia(out["provincia"])

    # 4. Conversión de fechas
    fecha, granularidad, n_fechas_inv = convertir_fechas(out.get("fecha"), out.get("anio"), out.get("mes"))
    out["fecha"] = fecha
    out["granularidad"] = granularidad
    registrar("Conversión de fechas",
              f"Fechas convertidas a formato estándar. {n_fechas_inv} fechas vacías o inválidas identificadas.",
              n_fechas_inv)

    # 5. Validación de tipos numéricos
    precio_original = out["precio"]
    precio = a_numerico(precio_original)
    n_precio_no_num = int((precio_original.notna() & precio.isna()).sum())
    cantidad = a_numerico(out["cantidad"]) if "cantidad" in out else pd.Series(np.nan, index=out.index)
    monto = a_numerico(out["monto"]) if "monto" in out else pd.Series(np.nan, index=out.index)
    n_cant_no_num = int((out["cantidad"].notna() & cantidad.isna()).sum()) if "cantidad" in out else 0
    registrar("Validación de tipos de datos",
              f"Precio, cantidad y monto convertidos a numérico. {n_precio_no_num} precios y "
              f"{n_cant_no_num} cantidades no numéricas convertidos en faltantes.", n_precio_no_num + n_cant_no_num)

    # 6. Estandarización de unidades monetarias y de peso
    unidad_precio = op.unidad_precio if op.unidad_precio != "auto" else (inferir_unidad_peso(mapeo.get("precio")) or "lb")
    unidad_cant = op.unidad_cantidad if op.unidad_cantidad != "auto" else (
        inferir_unidad_peso(mapeo.get("cantidad")) or unidad_precio)
    moneda = op.moneda if op.moneda != "auto" else (
        inferir_moneda(mapeo.get("precio")) or inferir_moneda(mapeo.get("monto")) or "Bs")
    factor_precio = LIBRAS_POR_UNIDAD.get(unidad_precio, 1.0)
    factor_cant = LIBRAS_POR_UNIDAD.get(unidad_cant, 1.0)
    factor_moneda = op.tipo_cambio if moneda == "USD" else 1.0
    precio = precio * factor_moneda / factor_precio
    cantidad = cantidad * factor_cant
    monto = monto * factor_moneda
    registrar("Estandarización de unidades",
              f"Precio original en {moneda}/{unidad_precio} convertido a Bs/lb (factor {factor_moneda / factor_precio:.6g}); "
              f"cantidad en {unidad_cant} convertida a lb (factor {factor_cant:.6g}).",
              n if (factor_precio != 1 or factor_moneda != 1 or factor_cant != 1) else 0)

    # 7. Provincia desde el catálogo cuando no existe
    if "provincia" not in out:
        out["provincia"] = out["regional"].map(PROVINCIA_POR_REGIONAL) if "regional" in out else None
        derivadas = int(out["provincia"].notna().sum()) if "regional" in out else 0
        registrar("Provincia derivada del catálogo",
                  "La provincia no venía en el archivo: se derivó del catálogo oficial de regionales.", derivadas)
    elif "regional" in out:
        faltan = out["provincia"].isna() & out["regional"].map(PROVINCIA_POR_REGIONAL).notna()
        out.loc[faltan, "provincia"] = out.loc[faltan, "regional"].map(PROVINCIA_POR_REGIONAL)
        if faltan.any():
            registrar("Provincia completada desde el catálogo",
                      "Provincias vacías completadas a partir de la regional (dato de catálogo, no imputación).",
                      int(faltan.sum()))

    proc = pd.DataFrame({
        "id_registro": out.get("id_registro"),
        "fecha": out["fecha"],
        "granularidad": out["granularidad"],
        "regional": out.get("regional"),
        "provincia": out.get("provincia"),
        "mercado": out.get("mercado"),
        "calidad": out.get("calidad"),
        "cantidad_lb": cantidad.round(4),
        "precio_bs_lb": precio.round(4),
        "monto_bs": monto.round(2),
        "fuente": out.get("fuente"),
    }, index=out.index)

    # 8. Origen del dato (Real / Simulado)
    proc["origen_dato"] = clasificar_origen(out.get("tipo_registro"), op.origen_por_defecto, n, out.index)
    conteo_origen = proc["origen_dato"].value_counts().to_dict()
    registrar("Clasificación del origen del dato",
              "Origen declarado: " + ", ".join(f"{k}: {v:,}" for k, v in conteo_origen.items()) + ".", 0)

    # 9. Duplicados (se marcan; se eliminan solo si el usuario lo decide)
    claves_dup = [c for c in proc.columns if proc[c].notna().any()]
    proc["es_duplicado"] = proc.duplicated(subset=claves_dup, keep="first")
    n_dup = int(proc["es_duplicado"].sum())
    if op.eliminar_duplicados and n_dup:
        proc = proc.loc[~proc["es_duplicado"]].copy()
        registrar("Duplicados", f"{n_dup} registros duplicados exactos eliminados por decisión del usuario.", n_dup)
    else:
        registrar("Duplicados", f"{n_dup} registros duplicados exactos identificados y marcados (no eliminados).", n_dup)

    # 10. Derivadas temporales
    proc["periodo"] = proc["fecha"].dt.to_period("M").dt.to_timestamp()
    proc["anio"] = proc["fecha"].dt.year.astype("Int64")
    proc["mes"] = proc["fecha"].dt.month.astype("Int64")
    es_anual = proc["granularidad"].eq("Anual").fillna(False).astype(bool)
    if es_anual.any():
        proc.loc[es_anual, "mes"] = pd.NA
        proc.loc[es_anual, "periodo"] = pd.NaT
    proc["mes_nombre"] = proc["mes"].map({i + 1: m for i, m in enumerate(MESES)}).astype(object)
    proc["trimestre"] = ((proc["mes"] - 1) // 3 + 1).astype("Int64")
    proc["estacion"] = proc["mes"].map(ESTACION_POR_MES).astype(object)
    proc["epoca"] = proc["mes"].map(EPOCA_POR_MES).astype(object)

    # 11. Valores faltantes (estado del precio)
    proc["estado_precio"] = np.where(proc["precio_bs_lb"].notna(), ESTADO_OBSERVADO, ESTADO_FALTANTE)
    n_falt = int((proc["estado_precio"] == ESTADO_FALTANTE).sum())
    nulos_clave = {c: int(proc[c].isna().sum()) for c in ["fecha", "regional", "calidad", "cantidad_lb", "precio_bs_lb"]
                   if c in proc}
    registrar("Identificación de valores faltantes",
              "Faltantes por campo: " + ", ".join(f"{k}: {v:,}" for k, v in nulos_clave.items()) +
              ". No se inventan valores.", n_falt)

    # 12. Validación de consistencia (solo marca, no elimina)
    hoy = pd.Timestamp(datetime.now().date())
    reglas = {
        "Fecha vacía o inválida": proc["fecha"].isna(),
        "Fecha futura": proc["fecha"] > hoy,
        "Precio no positivo": proc["precio_bs_lb"].le(0),
        "Cantidad no positiva": proc["cantidad_lb"].le(0),
        "Regional no reconocida": proc["regional"].notna() & ~proc["regional"].isin(REGIONAL_NOMBRES)
        if proc["regional"].notna().any() else pd.Series(False, index=proc.index),
        "Provincia no coincide con el catálogo": (
            proc["regional"].map(PROVINCIA_POR_REGIONAL).notna()
            & proc["provincia"].notna()
            & (proc["regional"].map(PROVINCIA_POR_REGIONAL) != proc["provincia"])),
        "Monto distinto de cantidad × precio": (
            proc["monto_bs"].notna() & proc["cantidad_lb"].notna() & proc["precio_bs_lb"].notna()
            & ((proc["monto_bs"] - proc["cantidad_lb"] * proc["precio_bs_lb"]).abs()
               > np.maximum(1.0, 0.01 * proc["monto_bs"].abs()))),
    }
    texto = pd.Series("", index=proc.index, dtype=object)
    conteo_reglas = {}
    for nombre, mascara in reglas.items():
        mascara = mascara.fillna(False).astype(bool)
        conteo_reglas[nombre] = int(mascara.sum())
        if mascara.any():
            texto[mascara] = texto[mascara] + np.where(texto[mascara] == "", "", "; ") + nombre
    proc["inconsistencias"] = texto.replace("", None)
    registrar("Validación de consistencia",
              "Reglas evaluadas: " + "; ".join(f"{k} ({v:,})" for k, v in conteo_reglas.items()) + ".",
              int(proc["inconsistencias"].notna().sum()))

    # 13. Imputación opcional y documentada
    proc["metodo_imputacion"] = None
    precio_imp, mask_imp, n_imp = imputar_precios(proc, op.imputacion)
    if n_imp:
        proc["precio_bs_lb"] = precio_imp
        proc.loc[mask_imp, "estado_precio"] = ESTADO_IMPUTADO
        proc.loc[mask_imp, "metodo_imputacion"] = METODOS_IMPUTACION[op.imputacion]
    registrar("Imputación (opcional)",
              f"Método: {METODOS_IMPUTACION.get(op.imputacion, op.imputacion)}. "
              f"{n_imp:,} precios imputados y marcados como 'Imputado'.", n_imp)

    # 14. Monto derivado cuando falta
    monto_derivable = proc["monto_bs"].isna() & proc["cantidad_lb"].notna() & proc["precio_bs_lb"].notna() \
        & proc["estado_precio"].eq(ESTADO_OBSERVADO)
    proc.loc[monto_derivable, "monto_bs"] = (proc.loc[monto_derivable, "cantidad_lb"]
                                             * proc.loc[monto_derivable, "precio_bs_lb"]).round(2)
    if monto_derivable.any():
        registrar("Monto derivado", "Monto calculado como cantidad × precio donde no estaba registrado.",
                  int(monto_derivable.sum()))

    # 15. Validez del registro y tipo de registro
    proc["es_valido"] = proc["fecha"].notna() & proc["precio_bs_lb"].gt(0) & ~proc["es_duplicado"] \
        & ~(proc["fecha"] > hoy)
    tipo = proc["origen_dato"].astype(object).copy()
    tipo[proc["estado_precio"].eq(ESTADO_IMPUTADO)] = "Imputado"
    tipo[proc["estado_precio"].eq(ESTADO_FALTANTE)] = "Faltante"
    proc["tipo_registro"] = tipo

    # 16. Atípicos por IQR (solo marca)
    proc["es_atipico"], limites = marcar_atipicos_iqr(proc, "precio_bs_lb", op.iqr_k, op.iqr_agrupacion,
                                                      proc["es_valido"])
    n_atip = int(proc["es_atipico"].sum())
    registrar("Identificación de valores atípicos (IQR)",
              f"Criterio de Tukey con k = {op.iqr_k} ({AGRUPACIONES_IQR.get(op.iqr_agrupacion, op.iqr_agrupacion)}). "
              f"{n_atip:,} registros marcados; no se eliminan porque pueden reflejar variaciones reales.", n_atip)
    proc["fuera_rango_ref"] = proc["precio_bs_lb"].notna() & ~proc["precio_bs_lb"].between(op.rango_ref_min,
                                                                                            op.rango_ref_max)
    registrar("Rango de referencia",
              f"{int(proc['fuera_rango_ref'].sum()):,} precios fuera del rango {op.rango_ref_min:g}–{op.rango_ref_max:g} "
              "Bs/lb (solo se marcan).", int(proc["fuera_rango_ref"].sum()))

    # Orden y tipos finales
    for col in COLUMNAS_SALIDA:
        if col not in proc:
            proc[col] = None
    proc = proc[COLUMNAS_SALIDA].sort_values(["fecha", "regional"], na_position="last", kind="stable")
    proc = proc.reset_index(drop=True)
    for col in ["regional", "provincia", "calidad", "estacion", "epoca", "mes_nombre", "granularidad",
                "origen_dato", "estado_precio", "tipo_registro"]:
        proc[col] = proc[col].astype(object)

    columnas_datos = [c for c in ["id_registro", "fecha", "regional", "provincia", "mercado", "calidad",
                                  "cantidad_lb", "precio_bs_lb", "monto_bs", "fuente"] if proc[c].notna().any()]
    despues = perfil_dataset(proc, columnas_datos)
    despues["columnas"] = int(proc.shape[1])
    validos = proc.loc[proc["es_valido"], "precio_bs_lb"]
    reporte = {
        "antes": antes,
        "despues": despues,
        "pasos": pasos,
        "mapeo": mapeo,
        "opciones": op.a_dict(),
        "unidades": {"precio": unidad_precio, "cantidad": unidad_cant, "moneda": moneda},
        "fechas_invalidas": n_fechas_inv,
        "precios_no_numericos": n_precio_no_num,
        "duplicados": n_dup,
        "duplicados_eliminados": n_dup if op.eliminar_duplicados else 0,
        "faltantes_precio": int((proc["estado_precio"] == ESTADO_FALTANTE).sum()),
        "imputados": n_imp,
        "atipicos": n_atip,
        "fuera_rango_ref": int(proc["fuera_rango_ref"].sum()),
        "limites_iqr": limites,
        "inconsistencias": conteo_reglas,
        "correcciones_regional": correcciones_regional,
        "correcciones_calidad": correcciones_calidad,
        "regionales_no_reconocidas": no_reconocidas,
        "granularidad": proc["granularidad"].fillna("Sin fecha").value_counts().to_dict(),
        "validos": int(proc["es_valido"].sum()),
        "precio_validos": {
            "media": float(validos.mean()) if len(validos) else None,
            "min": float(validos.min()) if len(validos) else None,
            "max": float(validos.max()) if len(validos) else None,
        },
        "fecha_proceso": datetime.now().isoformat(timespec="seconds"),
    }
    return proc, reporte


def comparativo_antes_despues(reporte: dict) -> pd.DataFrame:
    """Tabla comparativa de indicadores antes y después del procesamiento."""
    a, d = reporte["antes"], reporte["despues"]
    dup_despues = (f"{reporte['duplicados_eliminados']} eliminados" if reporte["duplicados_eliminados"]
                   else f"{reporte['duplicados']} marcados")
    filas = [
        ("Registros", a["filas"], d["filas"]),
        ("Columnas", a["columnas"], d["columnas"]),
        ("Celdas nulas", a["celdas_nulas"], d["celdas_nulas"]),
        ("Duplicados exactos", a["duplicados_exactos"], dup_despues),
        ("Fechas inválidas", "—", reporte["fechas_invalidas"]),
        ("Precios faltantes", a["nulos_por_columna"].get(reporte["mapeo"].get("precio"), 0), reporte["faltantes_precio"]),
        ("Precios imputados", 0, reporte["imputados"]),
        ("Atípicos identificados (IQR)", "—", reporte["atipicos"]),
        ("Registros válidos para análisis", "—", reporte["validos"]),
        ("Memoria (MB)", round(a["memoria_mb"], 2), round(d["memoria_mb"], 2)),
    ]
    def formato(valor) -> str:
        if isinstance(valor, (int, np.integer)):
            return f"{int(valor):,}".replace(",", ".")
        if isinstance(valor, float):
            return f"{valor:,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
        return str(valor)

    tabla = pd.DataFrame(filas, columns=["Indicador", "Antes", "Después"])
    tabla["Antes"] = tabla["Antes"].map(formato)
    tabla["Después"] = tabla["Después"].map(formato)
    return tabla


def datos_validos(df: pd.DataFrame, incluir_imputados: bool = True) -> pd.DataFrame:
    """Filtra los registros válidos para análisis estadístico."""
    if df is None or df.empty:
        return df
    mascara = df["es_valido"].astype(bool)
    if not incluir_imputados:
        mascara &= df["estado_precio"].ne(ESTADO_IMPUTADO)
    return df.loc[mascara]


def calidades_presentes(df: pd.DataFrame) -> list[str]:
    """Devuelve las calidades presentes respetando el orden ordinal del catálogo."""
    presentes = [c for c in df["calidad"].dropna().unique()]
    ordenadas = [c for c in CALIDADES if c in presentes]
    return ordenadas + sorted(c for c in presentes if c not in CALIDADES)
