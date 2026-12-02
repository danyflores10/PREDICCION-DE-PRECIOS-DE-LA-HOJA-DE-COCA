"""Pruebas de generación de reportes (CSV, Excel, PNG e informe HTML)."""
from __future__ import annotations

import io
import zipfile

from openpyxl import load_workbook

from services import reports


def test_csv_con_bom_para_excel(demo_proc):
    proc, _ = demo_proc
    contenido = reports.csv_bytes(proc.head(10))
    assert contenido.startswith(b"\xef\xbb\xbf")
    assert b"precio_bs_lb" in contenido


def test_reporte_estadistico_excel(demo_proc):
    proc, rep = demo_proc
    libro = load_workbook(io.BytesIO(reports.reporte_estadistico_excel(proc, rep, {"nombre": "demo"})))
    for hoja in ["Resumen", "Descriptiva", "Anual", "Mensual", "Por regional", "Por calidad"]:
        assert hoja in libro.sheetnames


def test_reporte_de_calidad_y_diccionario(demo_proc):
    proc, rep = demo_proc
    calidad = load_workbook(io.BytesIO(reports.reporte_calidad_excel(proc, rep)))
    assert {"Dimensiones", "Antes y después", "Bitácora ETL"} <= set(calidad.sheetnames)
    diccionario = load_workbook(io.BytesIO(reports.diccionario_excel()))
    assert diccionario.sheetnames == ["Precios", "Clima"]


def test_graficos_png(demo_proc):
    proc, _ = demo_proc
    with zipfile.ZipFile(io.BytesIO(reports.graficos_png_zip(proc))) as zf:
        pngs = [n for n in zf.namelist() if n.endswith(".png")]
        assert len(pngs) == 10
        assert zf.read(pngs[0]).startswith(b"\x89PNG")


def test_informe_html():
    import plotly.graph_objects as go

    html = reports.informe_html("Informe", {"nombre": "x", "origen": "Simulado"}, [("A", "1")],
                                [{"titulo": "Sección", "figura": go.Figure(), "interpretacion": "Texto"}])
    assert "<html" in html and "Sección" in html and "data:image/png;base64," in html
