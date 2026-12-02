"""Indicadores de calidad de datos: completitud, validez, unicidad y consistencia."""
from __future__ import annotations

import pandas as pd

CAMPOS_CLAVE = ["fecha", "regional", "calidad", "cantidad_lb", "precio_bs_lb"]
ETIQUETAS_CAMPOS = {
    "id_registro": "ID de registro", "fecha": "Fecha", "regional": "Regional", "provincia": "Provincia",
    "mercado": "Mercado", "calidad": "Calidad", "cantidad_lb": "Cantidad (lb)",
    "precio_bs_lb": "Precio (Bs/lb)", "monto_bs": "Monto (Bs)", "fuente": "Fuente",
}


def campos_presentes(df: pd.DataFrame, campos: list[str] | None = None) -> list[str]:
    """Campos clave que existen y contienen al menos un dato en el dataset."""
    campos = campos or CAMPOS_CLAVE
    return [c for c in campos if c in df.columns and df[c].notna().any()]


def resumen_calidad(df: pd.DataFrame) -> dict:
    """Calcula las dimensiones de calidad del dataset procesado (porcentajes 0-100).

    * Completitud: registros con todos los campos clave presentes.
    * Validez: registros aptos para análisis (fecha y precio válidos, no duplicados).
    * Unicidad: registros no duplicados.
    * Consistencia: registros que cumplen todas las reglas de consistencia.
    """
    n = len(df)
    if n == 0:
        return {"n": 0, "completitud": 0.0, "validez": 0.0, "unicidad": 0.0, "consistencia": 0.0,
                "indice_global": 0.0, "completos": 0, "validos": 0, "duplicados": 0,
                "inconsistentes": 0, "atipicos": 0, "pct_atipicos": 0.0}
    campos = campos_presentes(df)
    completos = int(df[campos].notna().all(axis=1).sum()) if campos else 0
    validos = int(df["es_valido"].sum())
    duplicados = int(df["es_duplicado"].sum())
    inconsistentes = int(df["inconsistencias"].notna().sum())
    atipicos = int(df["es_atipico"].sum())
    dims = {
        "completitud": completos / n * 100,
        "validez": validos / n * 100,
        "unicidad": (n - duplicados) / n * 100,
        "consistencia": (n - inconsistentes) / n * 100,
    }
    return {
        "n": n, **dims,
        "indice_global": sum(dims.values()) / len(dims),
        "completos": completos, "validos": validos, "duplicados": duplicados,
        "inconsistentes": inconsistentes, "atipicos": atipicos, "pct_atipicos": atipicos / n * 100,
        "campos_evaluados": campos,
    }


def nivel_calidad(porcentaje: float) -> tuple[str, str]:
    """Clasifica un porcentaje de calidad en (nivel, clave_de_estado)."""
    if porcentaje >= 98:
        return "Excelente", "bueno"
    if porcentaje >= 90:
        return "Aceptable", "advertencia"
    if porcentaje >= 75:
        return "Deficiente", "serio"
    return "Crítica", "critico"


def tabla_columnas(df: pd.DataFrame) -> pd.DataFrame:
    """Tipo de dato, nulos y valores únicos por columna."""
    n = max(len(df), 1)
    filas = []
    for col in df.columns:
        serie = df[col]
        nulos = int(serie.isna().sum())
        try:
            unicos = int(serie.nunique(dropna=True))
        except TypeError:
            unicos = int(serie.astype(str).nunique())
        filas.append({
            "Columna": col,
            "Tipo de dato": str(serie.dtype),
            "No nulos": n - nulos if len(df) else 0,
            "Nulos": nulos,
            "% nulos": round(nulos / n * 100, 2),
            "Valores únicos": unicos,
            "Ejemplo": str(serie.dropna().iloc[0])[:40] if serie.notna().any() else "—",
        })
    return pd.DataFrame(filas)


def faltantes_por_campo(df: pd.DataFrame, campos: list[str] | None = None) -> pd.DataFrame:
    """Porcentaje y cantidad de faltantes por campo de datos."""
    campos = [c for c in (campos or list(ETIQUETAS_CAMPOS)) if c in df.columns]
    n = max(len(df), 1)
    datos = [{"campo": c, "etiqueta": ETIQUETAS_CAMPOS.get(c, c), "faltantes": int(df[c].isna().sum()),
              "pct": df[c].isna().sum() / n * 100} for c in campos if df[c].notna().any()]
    if not datos:
        return pd.DataFrame(columns=["campo", "etiqueta", "faltantes", "pct"])
    return pd.DataFrame(datos).sort_values("pct", ascending=False).reset_index(drop=True)


def faltantes_por_anio(df: pd.DataFrame) -> pd.DataFrame:
    """Precios faltantes e imputados por año."""
    if df.empty or df["anio"].isna().all():
        return pd.DataFrame(columns=["anio", "registros", "faltantes", "imputados", "pct_faltantes"])
    g = df.dropna(subset=["anio"]).groupby("anio")
    tabla = pd.DataFrame({
        "registros": g.size(),
        "faltantes": g["estado_precio"].apply(lambda s: int((s == "Faltante").sum())),
        "imputados": g["estado_precio"].apply(lambda s: int((s == "Imputado").sum())),
    }).reset_index()
    tabla["pct_faltantes"] = tabla["faltantes"] / tabla["registros"] * 100
    tabla["anio"] = tabla["anio"].astype(int)
    return tabla


def conteo_tipo_registro(df: pd.DataFrame) -> pd.DataFrame:
    """Cantidad de registros por tipo (Real, Simulado, Imputado, Faltante)."""
    orden = ["Real", "Simulado", "Imputado", "Faltante"]
    conteo = df["tipo_registro"].value_counts()
    filas = [{"tipo": t, "registros": int(conteo.get(t, 0))} for t in orden]
    tabla = pd.DataFrame(filas)
    tabla["pct"] = tabla["registros"] / max(len(df), 1) * 100
    return tabla


def tabla_inconsistencias(reporte: dict) -> pd.DataFrame:
    """Tabla de reglas de consistencia evaluadas en el ETL."""
    reglas = reporte.get("inconsistencias", {})
    return pd.DataFrame([{"Regla": k, "Registros": v} for k, v in reglas.items()])
