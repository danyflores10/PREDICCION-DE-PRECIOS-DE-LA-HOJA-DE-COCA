"""Gestión del estado de la sesión (st.session_state) y caché de operaciones costosas (st.cache_data).

Estructura del estado:

* ``coca``: dataset de precios activo → ``{raw, proc, reporte, mapeo, opciones, meta}``
* ``clima``: dataset meteorológico activo → ``{raw, mensual, reporte, mapeo, meta}``
* ``ml``: resultados del laboratorio educativo de Machine Learning
* ``pronostico``: resultados del pronóstico académico
* ``filtros``: filtros compartidos entre páginas
"""
from __future__ import annotations

from datetime import datetime

import pandas as pd
import streamlit as st

from services.climate import preparar_clima
from services.column_mapper import CAMPOS_CLIMA, detectar_mapeo
from services.data_loader import leer_archivo
from services.etl import OpcionesETL, ejecutar_etl
from utils.config import (
    DEMO_CAFE_FILE,
    DEMO_CLIMA_FILE,
    DEMO_COCA_FILE,
    ORIGEN_SIMULADO,
    PROCESSED_DIR,
    RAW_DIR,
)
from utils.formatters import a_snake_case


# ---------------------------------------------------------------------------
# Funciones con caché
# ---------------------------------------------------------------------------
@st.cache_data(show_spinner=False, max_entries=12)
def leer_archivo_cache(nombre: str, contenido: bytes, hoja: str | None = None, codificacion: str | None = None,
                       delimitador: str | None = None) -> tuple[pd.DataFrame, dict]:
    """Lee un archivo subido (se reutiliza el resultado si el contenido no cambió)."""
    df, info = leer_archivo(nombre, contenido, hoja, codificacion, delimitador)
    return df, info.a_dict()


@st.cache_data(show_spinner=False, max_entries=4)
def leer_demo_cache(ruta: str, marca: float) -> tuple[pd.DataFrame, dict]:
    """Lee un dataset de demostración (la marca de modificación invalida la caché si el archivo cambia)."""
    from pathlib import Path

    contenido = Path(ruta).read_bytes()
    df, info = leer_archivo(Path(ruta).name, contenido)
    return df, info.a_dict()


@st.cache_data(show_spinner=False, max_entries=8)
def etl_cache(df_raw: pd.DataFrame, mapeo: tuple, opciones: tuple) -> tuple[pd.DataFrame, dict]:
    """Ejecuta el ETL con caché (mismo archivo + mismo mapeo + mismas opciones = mismo resultado)."""
    return ejecutar_etl(df_raw, dict(mapeo), dict(opciones))


@st.cache_data(show_spinner=False, max_entries=6)
def clima_cache(df_raw: pd.DataFrame, mapeo: tuple) -> tuple[pd.DataFrame, dict]:
    """Prepara el dataset climático con caché."""
    return preparar_clima(df_raw, dict(mapeo))


@st.cache_data(show_spinner=False, max_entries=24)
def pronostico_cache(panel: pd.DataFrame, modelos: tuple[str, ...], horizonte: int, objetivo: str = "diferencia",
                     modelo_elegido: str | None = None) -> dict:
    """Backtesting y proyección con caché (la misma serie y configuración devuelven el mismo resultado)."""
    from services.forecast import ejecutar_pronostico

    return ejecutar_pronostico(panel, list(modelos), horizonte, None, objetivo, modelo_elegido)


# ---------------------------------------------------------------------------
# Inicialización y activación de datasets
# ---------------------------------------------------------------------------
def inicializar() -> None:
    """Crea las claves del estado y carga el dataset de demostración la primera vez."""
    for clave in ("coca", "clima", "ml", "pronostico"):
        st.session_state.setdefault(clave, None)
    st.session_state.setdefault("filtros", {})
    if st.session_state["coca"] is None and DEMO_COCA_FILE.exists():
        with st.spinner("Cargando el dataset base…"):
            cargar_demo_coca()


def _guardar_copia(df: pd.DataFrame, directorio, nombre: str) -> str | None:
    """Guarda una copia CSV del dataset (si el sistema de archivos lo permite)."""
    try:
        directorio.mkdir(parents=True, exist_ok=True)
        ruta = directorio / nombre
        df.to_csv(ruta, index=False, encoding="utf-8-sig")
        return ruta.name
    except OSError:
        return None


def activar_dataset_coca(df_raw: pd.DataFrame, info: dict, mapeo: dict, opciones: dict, nombre: str,
                         es_demo: bool = False, guardar: bool = True) -> dict:
    """Procesa el dataset con el ETL y lo deja como dataset activo de la sesión."""
    opciones = {**OpcionesETL().a_dict(), **opciones}
    proc, reporte = etl_cache(df_raw, tuple(sorted(mapeo.items())), tuple(sorted(opciones.items())))
    meta = {"nombre": nombre, "es_demo": es_demo, "fecha_carga": datetime.now(), "info": info}
    if guardar and not es_demo:
        base = a_snake_case(nombre.rsplit(".", 1)[0])
        meta["copia_raw"] = _guardar_copia(df_raw, RAW_DIR, f"{base}.csv")
        meta["copia_procesada"] = _guardar_copia(proc, PROCESSED_DIR, f"{base}_procesado.csv")
    st.session_state["coca"] = {"raw": df_raw, "proc": proc, "reporte": reporte, "mapeo": mapeo,
                                "opciones": opciones, "meta": meta}
    # Los resultados de modelado dependen del dataset: se invalidan al cambiarlo
    st.session_state["pronostico"] = None
    if st.session_state.get("ml") and st.session_state["ml"].get("fuente") == "coca":
        st.session_state["ml"] = None
    return st.session_state["coca"]


def reprocesar_coca(opciones: dict) -> dict:
    """Vuelve a ejecutar el ETL del dataset activo con nuevas opciones (mismo archivo y mapeo)."""
    actual = st.session_state["coca"]
    return activar_dataset_coca(actual["raw"], actual["meta"].get("info", {}), actual["mapeo"], opciones,
                                actual["meta"]["nombre"], actual["meta"].get("es_demo", False), guardar=False)


def cargar_demo_coca() -> dict:
    """Activa el dataset de demostración (simulado) de hoja de coca."""
    df, info = leer_demo_cache(str(DEMO_COCA_FILE), DEMO_COCA_FILE.stat().st_mtime)
    mapeo = detectar_mapeo(list(df.columns))
    return activar_dataset_coca(df, info, mapeo, {"origen_por_defecto": ORIGEN_SIMULADO}, DEMO_COCA_FILE.name,
                                es_demo=True)


def activar_clima(df_raw: pd.DataFrame, mapeo: dict, nombre: str, es_demo: bool = False) -> dict:
    """Prepara y activa un dataset meteorológico."""
    mensual, reporte = clima_cache(df_raw, tuple(sorted(mapeo.items())))
    origen = "Simulado" if es_demo else "Declarado por el usuario"
    st.session_state["clima"] = {"raw": df_raw, "mensual": mensual, "reporte": reporte, "mapeo": mapeo,
                                 "meta": {"nombre": nombre, "es_demo": es_demo, "origen": origen,
                                          "fecha_carga": datetime.now()}}
    return st.session_state["clima"]


def cargar_demo_clima() -> dict | None:
    """Activa el dataset climático de demostración (simulado)."""
    if not DEMO_CLIMA_FILE.exists():
        return None
    df, _ = leer_demo_cache(str(DEMO_CLIMA_FILE), DEMO_CLIMA_FILE.stat().st_mtime)
    return activar_clima(df, detectar_mapeo(list(df.columns), CAMPOS_CLIMA), DEMO_CLIMA_FILE.name, es_demo=True)


def cargar_cafe() -> pd.DataFrame | None:
    """Dataset sintético de café de los Yungas (solo para el laboratorio educativo)."""
    if not DEMO_CAFE_FILE.exists():
        return None
    df, _ = leer_demo_cache(str(DEMO_CAFE_FILE), DEMO_CAFE_FILE.stat().st_mtime)
    return df


# ---------------------------------------------------------------------------
# Accesores
# ---------------------------------------------------------------------------
def coca() -> dict | None:
    """Estado del dataset de precios activo."""
    return st.session_state.get("coca")


def datos_procesados() -> pd.DataFrame | None:
    """Dataset procesado activo (todas las filas, incluidas las no válidas)."""
    estado = coca()
    return estado["proc"] if estado else None


def meta_coca() -> dict | None:
    estado = coca()
    return estado["meta"] if estado else None
