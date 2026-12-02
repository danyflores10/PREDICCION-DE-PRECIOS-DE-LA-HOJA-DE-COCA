"""Configuración común de las pruebas (pytest)."""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

RAIZ = Path(__file__).resolve().parent.parent
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from services.column_mapper import detectar_mapeo  # noqa: E402
from services.data_loader import leer_ruta  # noqa: E402
from services.etl import ejecutar_etl  # noqa: E402
from utils.config import DEMO_COCA_FILE  # noqa: E402


@pytest.fixture(scope="session")
def demo_raw() -> pd.DataFrame:
    """Dataset de demostración tal como se lee del CSV."""
    df, _ = leer_ruta(DEMO_COCA_FILE)
    return df


@pytest.fixture(scope="session")
def demo_proc(demo_raw) -> tuple[pd.DataFrame, dict]:
    """Dataset de demostración procesado con las opciones por defecto."""
    return ejecutar_etl(demo_raw, detectar_mapeo(list(demo_raw.columns)), {"origen_por_defecto": "Simulado"})


@pytest.fixture()
def df_pequeno() -> pd.DataFrame:
    """Dataset pequeño y controlado con problemas de calidad conocidos."""
    return pd.DataFrame({
        "Fecha": ["2024-01-05", "2024-01-05", "2024-02-10", "2024-03-15", "05/04/2024", "", "2024-06-01"],
        "Regional": ["coroico ", "coroico ", "CORIPATA", "La Asunta", "Huancane", "Chulumani",
                     "San Juan Santiago Tocoroni - Conchitas"],
        "Calidad": ["primera", "primera", "Segunda", "Especial", "3ra", "Primera", "Primera"],
        "Cantidad (lb)": [50, 50, 100, 25, 75, 50, 50],
        "Precio (Bs/lb)": ["35,50", "35,50", "40", None, "38.2", "30", "300"],
    })


@pytest.fixture()
def serie_panel() -> pd.DataFrame:
    """Registros diarios sintéticos con tendencia y estacionalidad (para pruebas de ML)."""
    rng = np.random.default_rng(1)
    fechas = pd.date_range("2015-01-01", "2024-12-28", freq="7D")
    filas = []
    for grupo, nivel in (("A", 30.0), ("B", 34.0)):
        t = np.arange(len(fechas))
        precio = nivel + 0.02 * t + 2 * np.sin(2 * np.pi * fechas.month / 12) + rng.normal(0, 0.5, len(fechas))
        filas.append(pd.DataFrame({"fecha": fechas, "grupo": grupo, "precio": precio, "cantidad": 100.0}))
    return pd.concat(filas, ignore_index=True)
