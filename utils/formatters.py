"""Funciones de formato numérico y de texto en convención hispana (1.234,56)."""
from __future__ import annotations

import math
import re
import unicodedata
from datetime import date, datetime

import pandas as pd

from utils.config import MESES


def _es_nulo(valor) -> bool:
    try:
        return valor is None or (isinstance(valor, float) and math.isnan(valor)) or pd.isna(valor)
    except (TypeError, ValueError):
        return False


def fmt_num(valor, decimales: int = 2, sufijo: str = "", nulo: str = "—") -> str:
    """Formatea un número con separador de miles '.' y decimal ','."""
    if _es_nulo(valor):
        return nulo
    try:
        texto = f"{float(valor):,.{decimales}f}"
    except (TypeError, ValueError):
        return str(valor)
    texto = texto.replace(",", "§").replace(".", ",").replace("§", ".")
    return f"{texto}{sufijo}"


def fmt_int(valor, nulo: str = "—") -> str:
    """Formatea un entero con separador de miles '.'."""
    return fmt_num(valor, 0, nulo=nulo)


def fmt_bs(valor, decimales: int = 2) -> str:
    """Formatea un monto en bolivianos por libra."""
    return fmt_num(valor, decimales, " Bs/lb")


def fmt_pct(valor, decimales: int = 1, nulo: str = "—") -> str:
    """Formatea un porcentaje expresado en escala 0-100."""
    return fmt_num(valor, decimales, " %", nulo=nulo)


def fmt_fecha(valor, con_hora: bool = False, nulo: str = "—") -> str:
    """Formatea una fecha como dd/mm/aaaa (opcionalmente con hora)."""
    if _es_nulo(valor):
        return nulo
    if isinstance(valor, str):
        valor = pd.to_datetime(valor, errors="coerce")
        if pd.isna(valor):
            return nulo
    if isinstance(valor, (datetime, pd.Timestamp)):
        return valor.strftime("%d/%m/%Y %H:%M" if con_hora else "%d/%m/%Y")
    if isinstance(valor, date):
        return valor.strftime("%d/%m/%Y")
    return str(valor)


def fmt_periodo(valor) -> str:
    """Formatea un periodo mensual como 'Mes aaaa'."""
    if _es_nulo(valor):
        return "—"
    ts = pd.Timestamp(valor)
    return f"{MESES[ts.month - 1]} {ts.year}"


def quitar_acentos(texto: str) -> str:
    """Elimina tildes y diacríticos de un texto."""
    return "".join(c for c in unicodedata.normalize("NFD", str(texto))
                   if unicodedata.category(c) != "Mn")


def normalizar_texto(texto) -> str:
    """Normaliza texto para comparaciones: minúsculas, sin acentos, sin signos y sin espacios extra."""
    if _es_nulo(texto):
        return ""
    t = quitar_acentos(str(texto)).lower()
    t = re.sub(r"[–—\-_/]+", " ", t)
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def a_snake_case(texto: str) -> str:
    """Convierte un nombre de columna a snake_case sin acentos (para normalizar encabezados)."""
    t = quitar_acentos(str(texto)).lower().strip()
    t = re.sub(r"[^a-z0-9]+", "_", t)
    return re.sub(r"_+", "_", t).strip("_") or "columna"


def tamanio_legible(n_bytes: float) -> str:
    """Convierte bytes en una cadena legible (KB, MB)."""
    for unidad in ("B", "KB", "MB", "GB"):
        if n_bytes < 1024:
            return f"{fmt_num(n_bytes, 1)} {unidad}"
        n_bytes /= 1024
    return f"{fmt_num(n_bytes, 1)} TB"
