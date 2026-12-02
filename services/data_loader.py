"""Lectura robusta de archivos CSV y Excel.

Detecta automáticamente la codificación (UTF-8, UTF-8 con BOM, UTF-16, Windows-1252,
Latin-1) y el delimitador (coma, punto y coma, tabulación o barra vertical).
Las funciones son puras (no dependen de Streamlit) para poder probarlas con pytest.
"""
from __future__ import annotations

import csv
import io
from dataclasses import asdict, dataclass, field

import pandas as pd

EXTENSIONES_CSV = {".csv", ".txt", ".tsv"}
EXTENSIONES_EXCEL = {".xlsx", ".xlsm"}
EXTENSIONES_ADMITIDAS = sorted(EXTENSIONES_CSV | EXTENSIONES_EXCEL)
CODIFICACIONES = ["utf-8-sig", "utf-8", "cp1252", "latin-1"]
DELIMITADORES = [",", ";", "\t", "|"]
NOMBRE_DELIMITADOR = {",": "Coma (,)", ";": "Punto y coma (;)", "\t": "Tabulación", "|": "Barra vertical (|)"}
TAMANIO_MAXIMO_MB = 200


class ErrorLectura(Exception):
    """Error controlado durante la lectura o validación de un archivo."""


@dataclass
class InfoLectura:
    """Metadatos de la lectura de un archivo."""

    nombre: str
    formato: str
    codificacion: str | None = None
    delimitador: str | None = None
    hoja: str | None = None
    hojas_disponibles: list[str] = field(default_factory=list)
    filas: int = 0
    columnas: int = 0
    tamanio_bytes: int = 0
    advertencias: list[str] = field(default_factory=list)

    def a_dict(self) -> dict:
        return asdict(self)


def extension(nombre: str) -> str:
    """Devuelve la extensión en minúsculas (incluye el punto)."""
    nombre = nombre.lower().strip()
    return nombre[nombre.rfind("."):] if "." in nombre else ""


def detectar_codificacion(contenido: bytes) -> str:
    """Detecta la codificación probando decodificadores en orden de preferencia."""
    if contenido.startswith(b"\xff\xfe") or contenido.startswith(b"\xfe\xff"):
        return "utf-16"
    if contenido.startswith(b"\xef\xbb\xbf"):
        return "utf-8-sig"
    muestra = contenido[:200_000]
    for cod in CODIFICACIONES:
        try:
            muestra.decode(cod)
            return cod
        except UnicodeDecodeError:
            continue
    return "latin-1"


def detectar_delimitador(texto: str) -> str:
    """Detecta el delimitador más probable a partir de las primeras líneas del texto."""
    lineas = [ln for ln in texto.splitlines()[:50] if ln.strip()]
    if not lineas:
        return ","
    muestra = "\n".join(lineas)
    try:
        dialecto = csv.Sniffer().sniff(muestra, delimiters="".join(DELIMITADORES))
        if dialecto.delimiter in DELIMITADORES:
            # Validación: el delimitador debe producir el mismo número de campos en la mayoría de líneas
            conteos = [len(next(csv.reader([ln], delimiter=dialecto.delimiter))) for ln in lineas[:20]]
            if conteos and max(conteos) > 1 and conteos.count(conteos[0]) >= len(conteos) * 0.8:
                return dialecto.delimiter
    except (csv.Error, StopIteration):
        pass
    # Respaldo: el candidato con más ocurrencias consistentes por línea
    mejor, mejor_puntaje = ",", -1.0
    for d in DELIMITADORES:
        conteos = [ln.count(d) for ln in lineas[:20]]
        if not conteos or max(conteos) == 0:
            continue
        constancia = conteos.count(conteos[0]) / len(conteos)
        puntaje = conteos[0] * constancia
        if puntaje > mejor_puntaje:
            mejor, mejor_puntaje = d, puntaje
    return mejor


def _validar_tamanio(contenido: bytes) -> None:
    if not contenido:
        raise ErrorLectura("El archivo está vacío.")
    if len(contenido) > TAMANIO_MAXIMO_MB * 1024 * 1024:
        raise ErrorLectura(f"El archivo supera el tamaño máximo permitido ({TAMANIO_MAXIMO_MB} MB).")


def _limpiar_encabezados(df: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """Elimina columnas/filas totalmente vacías y asegura encabezados únicos."""
    advertencias: list[str] = []
    df = df.copy()
    df.columns = [str(c).replace("﻿", "").strip() for c in df.columns]
    sin_nombre = [c for c in df.columns if c.lower().startswith("unnamed") or c == ""]
    vacias = [c for c in sin_nombre if df[c].isna().all()]
    if vacias:
        df = df.drop(columns=vacias)
        advertencias.append(f"Se omitieron {len(vacias)} columnas sin encabezado y sin datos.")
    filas_vacias = int(df.isna().all(axis=1).sum())
    if filas_vacias:
        df = df.dropna(how="all")
        advertencias.append(f"Se omitieron {filas_vacias} filas completamente vacías.")
    vistos: dict[str, int] = {}
    nuevas = []
    for c in df.columns:
        if c in vistos:
            vistos[c] += 1
            nuevas.append(f"{c}_{vistos[c]}")
        else:
            vistos[c] = 0
            nuevas.append(c)
    if nuevas != list(df.columns):
        advertencias.append("Se renombraron encabezados duplicados para hacerlos únicos.")
    df.columns = nuevas
    return df.reset_index(drop=True), advertencias


def leer_csv_bytes(contenido: bytes, nombre: str = "archivo.csv",
                   codificacion: str | None = None, delimitador: str | None = None) -> tuple[pd.DataFrame, InfoLectura]:
    """Lee un CSV desde bytes detectando codificación y delimitador si no se indican."""
    _validar_tamanio(contenido)
    cod = codificacion or detectar_codificacion(contenido)
    try:
        texto = contenido.decode(cod)
    except (UnicodeDecodeError, LookupError) as exc:
        raise ErrorLectura(f"No se pudo decodificar el archivo con la codificación '{cod}'.") from exc
    texto = texto.lstrip("﻿")
    sep = delimitador or detectar_delimitador(texto)
    try:
        df = pd.read_csv(io.StringIO(texto), sep=sep, engine="python" if len(sep) > 1 else "c",
                         skipinitialspace=True, on_bad_lines="warn")
    except pd.errors.EmptyDataError as exc:
        raise ErrorLectura("El archivo no contiene datos tabulares.") from exc
    except pd.errors.ParserError as exc:
        raise ErrorLectura(f"Error de estructura en el CSV: {exc}") from exc
    df, advertencias = _limpiar_encabezados(df)
    if df.empty or df.shape[1] == 0:
        raise ErrorLectura("El archivo no contiene registros después de la lectura.")
    if df.shape[1] == 1:
        advertencias.append("Solo se detectó una columna: verifique el delimitador seleccionado.")
    info = InfoLectura(nombre=nombre, formato="CSV", codificacion=cod, delimitador=sep,
                       filas=len(df), columnas=df.shape[1], tamanio_bytes=len(contenido),
                       advertencias=advertencias)
    return df, info


def listar_hojas_excel(contenido: bytes) -> list[str]:
    """Lista las hojas de un libro de Excel."""
    _validar_tamanio(contenido)
    try:
        with pd.ExcelFile(io.BytesIO(contenido), engine="openpyxl") as libro:
            return [str(h) for h in libro.sheet_names]
    except Exception as exc:  # openpyxl lanza varios tipos de error para archivos dañados
        raise ErrorLectura(f"No se pudo abrir el libro de Excel: {exc}") from exc


def leer_excel_bytes(contenido: bytes, nombre: str = "archivo.xlsx",
                     hoja: str | None = None) -> tuple[pd.DataFrame, InfoLectura]:
    """Lee una hoja de un archivo Excel (.xlsx/.xlsm)."""
    hojas = listar_hojas_excel(contenido)
    if not hojas:
        raise ErrorLectura("El libro de Excel no contiene hojas.")
    hoja_sel = hoja if hoja in hojas else hojas[0]
    try:
        df = pd.read_excel(io.BytesIO(contenido), sheet_name=hoja_sel, engine="openpyxl")
    except Exception as exc:
        raise ErrorLectura(f"No se pudo leer la hoja '{hoja_sel}': {exc}") from exc
    df, advertencias = _limpiar_encabezados(df)
    if df.empty:
        raise ErrorLectura(f"La hoja '{hoja_sel}' no contiene registros.")
    info = InfoLectura(nombre=nombre, formato="Excel", hoja=hoja_sel, hojas_disponibles=hojas,
                       filas=len(df), columnas=df.shape[1], tamanio_bytes=len(contenido),
                       advertencias=advertencias)
    return df, info


def leer_archivo(nombre: str, contenido: bytes, hoja: str | None = None,
                 codificacion: str | None = None, delimitador: str | None = None) -> tuple[pd.DataFrame, InfoLectura]:
    """Lee un archivo CSV o Excel según su extensión."""
    ext = extension(nombre)
    if ext in EXTENSIONES_CSV:
        return leer_csv_bytes(contenido, nombre, codificacion, delimitador)
    if ext in EXTENSIONES_EXCEL:
        return leer_excel_bytes(contenido, nombre, hoja)
    if ext == ".xls":
        raise ErrorLectura("El formato .xls (Excel 97-2003) no es compatible. Guárdelo como .xlsx o .csv.")
    raise ErrorLectura(f"Extensión no admitida: '{ext or 'sin extensión'}'. Use: {', '.join(EXTENSIONES_ADMITIDAS)}.")


def leer_ruta(ruta) -> tuple[pd.DataFrame, InfoLectura]:
    """Lee un archivo desde una ruta local (usado para los datasets de demostración)."""
    from pathlib import Path

    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorLectura(f"No se encontró el archivo {ruta.name}.")
    return leer_archivo(ruta.name, ruta.read_bytes())
