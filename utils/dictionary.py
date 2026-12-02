"""Diccionario de datos del dataset procesado de precios y del dataset climático."""
from __future__ import annotations

import pandas as pd

DICCIONARIO_PRECIOS: list[dict] = [
    {"variable": "id_registro", "tipo": "Texto", "unidad": "—", "origen": "Original (opcional)",
     "descripcion": "Identificador del registro en la fuente."},
    {"variable": "fecha", "tipo": "Fecha", "unidad": "dd/mm/aaaa", "origen": "Original",
     "descripcion": "Fecha de la transacción o del registro de precio."},
    {"variable": "granularidad", "tipo": "Categórica", "unidad": "—", "origen": "Derivada",
     "descripcion": "Frecuencia del registro: Diaria, Mensual o Anual. Evita mezclar frecuencias distintas."},
    {"variable": "regional", "tipo": "Categórica", "unidad": "—", "origen": "Original (estandarizada)",
     "descripcion": "Regional productora, homologada con el catálogo de 17 regionales."},
    {"variable": "provincia", "tipo": "Categórica", "unidad": "—", "origen": "Original o catálogo",
     "descripcion": "Provincia de la regional (Nor Yungas, Sud Yungas, Inquisivi)."},
    {"variable": "mercado", "tipo": "Texto", "unidad": "—", "origen": "Original (opcional)",
     "descripcion": "Mercado autorizado donde se registró la transacción."},
    {"variable": "calidad", "tipo": "Ordinal", "unidad": "—", "origen": "Original (estandarizada)",
     "descripcion": "Calidad comercial de la hoja: Especial, Primera, Segunda o Tercera."},
    {"variable": "cantidad_lb", "tipo": "Numérica", "unidad": "lb", "origen": "Original (estandarizada)",
     "descripcion": "Cantidad comercializada expresada en libras."},
    {"variable": "precio_bs_lb", "tipo": "Numérica", "unidad": "Bs/lb", "origen": "Original (estandarizada)",
     "descripcion": "Precio por libra en bolivianos. Variable principal de análisis."},
    {"variable": "monto_bs", "tipo": "Numérica", "unidad": "Bs", "origen": "Original o derivada",
     "descripcion": "Monto total de la transacción (cantidad × precio)."},
    {"variable": "origen_dato", "tipo": "Categórica", "unidad": "—", "origen": "Original o declarado",
     "descripcion": "Procedencia del registro: Real (fuente verificable) o Simulado."},
    {"variable": "estado_precio", "tipo": "Categórica", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Observado, Imputado (relleno opcional y documentado) o Faltante."},
    {"variable": "tipo_registro", "tipo": "Categórica", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Clasificación de trazabilidad: Real, Simulado, Imputado o Faltante."},
    {"variable": "metodo_imputacion", "tipo": "Texto", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Método usado cuando el precio fue imputado; vacío en caso contrario."},
    {"variable": "es_duplicado", "tipo": "Booleana", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Verdadero si el registro repite exactamente a uno anterior."},
    {"variable": "es_atipico", "tipo": "Booleana", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Verdadero si el precio está fuera de [Q1 − k·IQR, Q3 + k·IQR]. No se elimina."},
    {"variable": "fuera_rango_ref", "tipo": "Booleana", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Verdadero si el precio está fuera del rango de referencia configurado (solo marca)."},
    {"variable": "inconsistencias", "tipo": "Texto", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Descripción de las reglas de consistencia que el registro no cumple."},
    {"variable": "es_valido", "tipo": "Booleana", "unidad": "—", "origen": "Derivada (ETL)",
     "descripcion": "Registro con fecha y precio válidos (> 0) y no duplicado."},
    {"variable": "anio", "tipo": "Entera", "unidad": "año", "origen": "Derivada",
     "descripcion": "Año calendario extraído de la fecha."},
    {"variable": "mes", "tipo": "Entera", "unidad": "1-12", "origen": "Derivada",
     "descripcion": "Número de mes."},
    {"variable": "mes_nombre", "tipo": "Categórica", "unidad": "—", "origen": "Derivada",
     "descripcion": "Nombre del mes en español."},
    {"variable": "trimestre", "tipo": "Entera", "unidad": "1-4", "origen": "Derivada",
     "descripcion": "Trimestre del año."},
    {"variable": "periodo", "tipo": "Fecha", "unidad": "mes", "origen": "Derivada",
     "descripcion": "Primer día del mes del registro (clave de agregación mensual)."},
    {"variable": "estacion", "tipo": "Categórica", "unidad": "—", "origen": "Derivada",
     "descripcion": "Estación del año en el hemisferio sur (Verano, Otoño, Invierno, Primavera)."},
    {"variable": "epoca", "tipo": "Categórica", "unidad": "—", "origen": "Derivada",
     "descripcion": "Régimen de lluvias aproximado de los Yungas: Lluviosa (nov-mar) o Seca (abr-oct)."},
]

DICCIONARIO_CLIMA: list[dict] = [
    {"variable": "fecha", "tipo": "Fecha", "unidad": "mes", "origen": "Original",
     "descripcion": "Periodo de la observación meteorológica (se agrega a nivel mensual)."},
    {"variable": "estacion_met", "tipo": "Categórica", "unidad": "—", "origen": "Original",
     "descripcion": "Estación meteorológica o ubicación de la medición."},
    {"variable": "temp_prom", "tipo": "Numérica", "unidad": "°C", "origen": "Original",
     "descripcion": "Temperatura promedio del periodo."},
    {"variable": "temp_min", "tipo": "Numérica", "unidad": "°C", "origen": "Original",
     "descripcion": "Temperatura mínima del periodo."},
    {"variable": "temp_max", "tipo": "Numérica", "unidad": "°C", "origen": "Original",
     "descripcion": "Temperatura máxima del periodo."},
    {"variable": "precipitacion", "tipo": "Numérica", "unidad": "mm", "origen": "Original",
     "descripcion": "Precipitación acumulada del periodo (suma mensual si el dato es diario)."},
    {"variable": "humedad", "tipo": "Numérica", "unidad": "%", "origen": "Original",
     "descripcion": "Humedad relativa promedio del periodo."},
]


def diccionario_df(tipo: str = "precios") -> pd.DataFrame:
    """Devuelve el diccionario de datos como DataFrame con encabezados en español."""
    datos = DICCIONARIO_PRECIOS if tipo == "precios" else DICCIONARIO_CLIMA
    df = pd.DataFrame(datos)
    return df.rename(columns={"variable": "Variable", "tipo": "Tipo", "unidad": "Unidad",
                              "origen": "Origen", "descripcion": "Descripción"})
