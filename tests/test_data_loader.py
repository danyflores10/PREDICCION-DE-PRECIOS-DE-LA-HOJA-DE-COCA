"""Pruebas de lectura de archivos: codificaciones, delimitadores, Excel y errores."""
from __future__ import annotations

import io

import pandas as pd
import pytest

from services.data_loader import (
    ErrorLectura,
    detectar_codificacion,
    detectar_delimitador,
    leer_archivo,
    leer_csv_bytes,
    leer_excel_bytes,
)

TEXTO = "Fecha;Regional;Precio (Bs/lb)\n2024-01-01;Huancané;35,5\n2024-01-02;Coroico;36,0\n"


@pytest.mark.parametrize("codificacion", ["utf-8", "utf-8-sig", "latin-1", "utf-16"])
def test_lee_distintas_codificaciones(codificacion):
    contenido = TEXTO.encode(codificacion)
    df, info = leer_csv_bytes(contenido, "precios.csv")
    assert list(df.columns) == ["Fecha", "Regional", "Precio (Bs/lb)"]
    assert df.loc[0, "Regional"] == "Huancané"
    assert info.delimitador == ";"


@pytest.mark.parametrize("separador", [",", ";", "\t", "|"])
def test_detecta_delimitador(separador):
    texto = separador.join(["a", "b", "c"]) + "\n" + separador.join(["1", "2", "3"]) + "\n"
    assert detectar_delimitador(texto) == separador


def test_detecta_bom_y_latin1():
    assert detectar_codificacion("ñandú".encode("utf-8-sig")) == "utf-8-sig"
    assert detectar_codificacion("Huancané".encode("latin-1")) in {"cp1252", "latin-1"}


def test_lee_excel_y_lista_hojas():
    buffer = io.BytesIO()
    with pd.ExcelWriter(buffer, engine="openpyxl") as writer:
        pd.DataFrame({"Fecha": ["2024-01-01"], "Precio": [30.5]}).to_excel(writer, sheet_name="Datos", index=False)
        pd.DataFrame({"x": [1]}).to_excel(writer, sheet_name="Otra", index=False)
    df, info = leer_excel_bytes(buffer.getvalue(), "libro.xlsx", hoja="Datos")
    assert info.hojas_disponibles == ["Datos", "Otra"]
    assert df.loc[0, "Precio"] == 30.5


def test_elimina_filas_y_columnas_vacias():
    contenido = "Fecha,Precio,\n2024-01-01,30,\n,,\n".encode()
    df, info = leer_csv_bytes(contenido)
    assert df.shape == (1, 2)
    assert info.advertencias


@pytest.mark.parametrize("nombre, contenido, mensaje", [
    ("vacio.csv", b"", "vacío"),
    ("datos.pdf", b"%PDF", "Extensión no admitida"),
    ("viejo.xls", b"abc", ".xls"),
])
def test_errores_controlados(nombre, contenido, mensaje):
    with pytest.raises(ErrorLectura, match=mensaje):
        leer_archivo(nombre, contenido)


def test_dataset_demo_se_lee_completo(demo_raw):
    assert len(demo_raw) > 60_000
    assert "Precio (Bs/lb)" in demo_raw.columns
