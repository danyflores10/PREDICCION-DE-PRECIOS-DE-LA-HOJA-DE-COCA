"""Reconocimiento automático de columnas y asignación manual a campos estándar.

El sistema reconoce distintos nombres para un mismo concepto (por ejemplo
"Precio (Bs/lb)", "precio_libra" o "Price") mediante sinónimos normalizados y
similitud de texto. El resultado es un mapeo ``{campo_estándar: columna_original}``
que el usuario puede corregir manualmente en la interfaz.
"""
from __future__ import annotations

from difflib import SequenceMatcher

from utils.formatters import normalizar_texto

NO_DISPONIBLE = "(no disponible)"

CAMPOS_PRECIOS: dict[str, dict] = {
    "fecha": {"etiqueta": "Fecha", "obligatorio": True,
              "sinonimos": ["fecha", "date", "fecha registro", "fecha de registro", "fecha venta",
                            "fecha de venta", "fecha transaccion", "dia", "fecha hora", "periodo", "fecha mercado"]},
    "anio": {"etiqueta": "Año (si no hay fecha)", "obligatorio": False,
             "sinonimos": ["anio", "ano", "year", "gestion", "anio registro"]},
    "mes": {"etiqueta": "Mes (si no hay fecha)", "obligatorio": False,
            "sinonimos": ["mes", "month", "mes numero", "numero mes", "nro mes"]},
    "precio": {"etiqueta": "Precio", "obligatorio": True,
               "sinonimos": ["precio", "precio libra", "precio por libra", "precio unitario", "precio bs",
                             "price", "precio promedio", "precio venta", "valor unitario", "precio kg",
                             "precio por kg", "precio usd", "precio hoja", "precio coca", "cotizacion"]},
    "regional": {"etiqueta": "Regional", "obligatorio": False,
                 "sinonimos": ["regional", "region", "zona", "comunidad", "sector", "localidad",
                               "regional productora", "productor regional", "zona productora"]},
    "provincia": {"etiqueta": "Provincia", "obligatorio": False,
                  "sinonimos": ["provincia", "province", "prov"]},
    "calidad": {"etiqueta": "Calidad", "obligatorio": False,
                "sinonimos": ["calidad", "clase", "categoria", "grado", "tipo hoja", "tipo de hoja",
                              "grade", "quality", "calidad hoja"]},
    "cantidad": {"etiqueta": "Cantidad", "obligatorio": False,
                 "sinonimos": ["cantidad", "peso", "volumen", "libras", "kilos", "qty", "quantity",
                               "cantidad vendida", "taques", "arrobas", "cantidad comercializada"]},
    "monto": {"etiqueta": "Monto total", "obligatorio": False,
              "sinonimos": ["monto", "monto total", "total", "importe", "valor total", "ingreso",
                            "monto venta", "total venta"]},
    "mercado": {"etiqueta": "Mercado", "obligatorio": False,
                "sinonimos": ["mercado", "market", "punto de venta", "centro de acopio", "feria"]},
    "id_registro": {"etiqueta": "ID de registro", "obligatorio": False,
                    "sinonimos": ["id", "id registro", "codigo", "nro", "numero registro", "registro", "folio"]},
    "tipo_registro": {"etiqueta": "Tipo de registro (Real/Simulado)", "obligatorio": False,
                      "sinonimos": ["tipo de registro", "tipo registro", "origen", "origen dato",
                                    "tipo dato", "naturaleza dato"]},
    "fuente": {"etiqueta": "Fuente", "obligatorio": False,
               "sinonimos": ["fuente", "source", "referencia", "fuente dato"]},
}

CAMPOS_CLIMA: dict[str, dict] = {
    "fecha": {"etiqueta": "Fecha", "obligatorio": True,
              "sinonimos": ["fecha", "date", "periodo", "fecha observacion", "dia"]},
    "anio": {"etiqueta": "Año (si no hay fecha)", "obligatorio": False,
             "sinonimos": ["anio", "ano", "year", "gestion"]},
    "mes": {"etiqueta": "Mes (si no hay fecha)", "obligatorio": False,
            "sinonimos": ["mes", "month"]},
    "estacion_met": {"etiqueta": "Estación / ubicación", "obligatorio": False,
                     "sinonimos": ["estacion meteorologica", "estacion", "ubicacion", "localidad",
                                   "station", "municipio", "sitio", "lugar", "nombre estacion"]},
    "provincia": {"etiqueta": "Provincia", "obligatorio": False,
                  "sinonimos": ["provincia", "province"]},
    "temp_prom": {"etiqueta": "Temperatura promedio (°C)", "obligatorio": False,
                  "sinonimos": ["temperatura promedio", "temperatura media", "temp prom", "temp media",
                                "tmed", "t media", "tmean", "temperatura"]},
    "temp_min": {"etiqueta": "Temperatura mínima (°C)", "obligatorio": False,
                 "sinonimos": ["temperatura minima", "temp min", "tmin", "t min", "minima", "temp minima"]},
    "temp_max": {"etiqueta": "Temperatura máxima (°C)", "obligatorio": False,
                 "sinonimos": ["temperatura maxima", "temp max", "tmax", "t max", "maxima", "temp maxima"]},
    "precipitacion": {"etiqueta": "Precipitación (mm)", "obligatorio": False,
                      "sinonimos": ["precipitacion", "lluvia", "pp", "precip", "rain", "precipitacion total"]},
    "humedad": {"etiqueta": "Humedad relativa (%)", "obligatorio": False,
                "sinonimos": ["humedad relativa", "humedad", "hr", "rh", "humidity"]},
}

# Palabras que indican solo la unidad de medida y no cambian el significado del campo
_TOKENS_UNIDAD = {
    "bs", "lb", "lbs", "libra", "libras", "kg", "kgs", "kilo", "kilos", "mm", "c", "oc", "usd", "us",
    "por", "en", "x", "bolivianos", "dolares", "porcentaje", "pct", "grados", "celsius", "arroba",
    "arrobas", "taque", "taques", "quintal", "qq", "de", "la", "el",
}
UMBRAL_COINCIDENCIA = 0.74


def _puntaje(columna_norm: str, sinonimo: str) -> float:
    """Calcula la similitud entre un encabezado normalizado y un sinónimo."""
    if not columna_norm:
        return 0.0
    if columna_norm == sinonimo:
        return 1.0
    if columna_norm.startswith(sinonimo + " "):
        resto = columna_norm[len(sinonimo) + 1:].split()
        if all(tok in _TOKENS_UNIDAD for tok in resto):
            return 0.95
        if len(sinonimo.split()) >= 2:
            return 0.85
    return SequenceMatcher(None, columna_norm, sinonimo).ratio() * 0.9


def detectar_mapeo(columnas: list[str], campos: dict[str, dict] | None = None) -> dict[str, str | None]:
    """Propone un mapeo campo estándar -> columna original mediante asignación voraz por puntaje.

    Cada columna se asigna como máximo a un campo y cada campo recibe como
    máximo una columna. Los campos sin coincidencia suficiente quedan en ``None``.
    """
    campos = campos or CAMPOS_PRECIOS
    normalizadas = {c: normalizar_texto(c) for c in columnas}
    candidatos: list[tuple[float, str, str]] = []
    for campo, meta in campos.items():
        sinonimos = [normalizar_texto(s) for s in meta["sinonimos"]] + [normalizar_texto(campo)]
        for col, norm in normalizadas.items():
            puntaje = max(_puntaje(norm, s) for s in sinonimos)
            if puntaje >= UMBRAL_COINCIDENCIA:
                candidatos.append((puntaje, campo, col))
    candidatos.sort(key=lambda x: (-x[0], list(campos).index(x[1])))
    mapeo: dict[str, str | None] = {campo: None for campo in campos}
    usadas: set[str] = set()
    for _, campo, col in candidatos:
        if mapeo[campo] is None and col not in usadas:
            mapeo[campo] = col
            usadas.add(col)
    return mapeo


def validar_mapeo(mapeo: dict[str, str | None], columnas: list[str], tipo: str = "precios") -> list[str]:
    """Valida el mapeo y devuelve la lista de errores (vacía si es válido)."""
    errores: list[str] = []
    usadas = [c for c in mapeo.values() if c]
    for c in usadas:
        if c not in columnas:
            errores.append(f"La columna '{c}' no existe en el archivo.")
    repetidas = {c for c in usadas if usadas.count(c) > 1}
    if repetidas:
        errores.append("Una misma columna fue asignada a varios campos: " + ", ".join(sorted(repetidas)) + ".")
    if not mapeo.get("fecha") and not mapeo.get("anio"):
        errores.append("Debe asignar una columna de fecha o, al menos, una columna de año.")
    if tipo == "precios" and not mapeo.get("precio"):
        errores.append("Debe asignar la columna de precio.")
    if tipo == "clima":
        variables = ["temp_prom", "temp_min", "temp_max", "precipitacion", "humedad"]
        if not any(mapeo.get(v) for v in variables):
            errores.append("Debe asignar al menos una variable meteorológica.")
    return errores


def inferir_unidad_peso(nombre_columna: str | None) -> str | None:
    """Infiere la unidad de peso a partir del nombre de la columna (lb, kg, arroba, taque, quintal)."""
    if not nombre_columna:
        return None
    tokens = set(normalizar_texto(nombre_columna).split())
    if tokens & {"kg", "kgs", "kilo", "kilos", "kilogramo", "kilogramos"}:
        return "kg"
    if tokens & {"arroba", "arrobas", "%@"}:
        return "arroba"
    if tokens & {"taque", "taques"}:
        return "taque"
    if tokens & {"quintal", "quintales", "qq"}:
        return "quintal"
    if tokens & {"lb", "lbs", "libra", "libras"}:
        return "lb"
    return None


def inferir_moneda(nombre_columna: str | None) -> str | None:
    """Infiere la moneda a partir del nombre de la columna (Bs o USD)."""
    if not nombre_columna:
        return None
    norm = normalizar_texto(nombre_columna)
    tokens = set(norm.split())
    if tokens & {"usd", "dolares", "dolar"} or "us$" in str(nombre_columna).lower() or "$us" in str(nombre_columna).lower():
        return "USD"
    if tokens & {"bs", "bolivianos", "boliviano", "bob"}:
        return "Bs"
    return None
