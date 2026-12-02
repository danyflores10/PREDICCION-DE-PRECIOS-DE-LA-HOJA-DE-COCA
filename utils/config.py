"""Configuración global, rutas relativas y catálogos del sistema ADEPCOCA Analytics.

Todas las rutas se construyen a partir de la ubicación de este archivo, por lo que
el proyecto funciona en cualquier carpeta o servidor sin rutas absolutas fijas.
"""
from __future__ import annotations

from pathlib import Path

# ---------------------------------------------------------------------------
# Identidad del sistema
# ---------------------------------------------------------------------------
APP_NAME = "ADEPCOCA Analytics"
APP_SUBTITLE = "Sistema de análisis histórico y estacional de precios de la hoja de coca"
APP_VERSION = "1.0.0"
APP_RELEASE = "Noviembre 2026"
APP_DISCLAIMER = (
    "Proyecto académico universitario de Ciencia de Datos. No es un sistema oficial "
    "de ADEPCOCA y sus resultados no constituyen cotizaciones oficiales."
)

# ---------------------------------------------------------------------------
# Rutas (relativas a la raíz del proyecto)
# ---------------------------------------------------------------------------
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
RAW_DIR = DATA_DIR / "raw"
PROCESSED_DIR = DATA_DIR / "processed"
DEMO_DIR = DATA_DIR / "demo"
MODELS_DIR = BASE_DIR / "models"
ASSETS_DIR = BASE_DIR / "assets"

DEMO_COCA_FILE = DEMO_DIR / "coca_adepcoca_2010_2026.csv"
DEMO_CLIMA_FILE = DEMO_DIR / "clima_yungas_2010_2026.csv"
DEMO_CAFE_FILE = DEMO_DIR / "dataset_cafe_sintetico_2010_2026.csv"
CSS_FILE = ASSETS_DIR / "styles.css"
# Logotipo oficial de ADEPCOCA (horizontal, emblema y capas para el cambio de tema claro/oscuro)
LOGO_FILE = ASSETS_DIR / "logo-adepcoca.png"
LOGO_ICON_FILE = ASSETS_DIR / "logo-adepcoca-mark.png"
LOGO_ICON_SM_FILE = ASSETS_DIR / "logo-adepcoca-mark-sm.png"
LOGO_PARTES_FILE = ASSETS_DIR / "logo-adepcoca-partes.png"
LOGO_MASCARA_FILE = ASSETS_DIR / "logo-adepcoca-mascara.png"

# ---------------------------------------------------------------------------
# Catálogo oficial de regionales (proporcionado por el usuario del sistema)
# ---------------------------------------------------------------------------
REGIONALES: list[dict] = [
    {"n": 1, "regional": "Coroico", "provincia": "Nor Yungas"},
    {"n": 2, "regional": "Coripata", "provincia": "Nor Yungas"},
    {"n": 3, "regional": "Arapata", "provincia": "Nor Yungas"},
    {"n": 4, "regional": "Milluhuaya", "provincia": "Nor Yungas"},
    {"n": 5, "regional": "Trinidad Pampa", "provincia": "Nor Yungas"},
    {"n": 6, "regional": "Suapi Quilo Quilo", "provincia": "Nor Yungas"},
    {"n": 7, "regional": "Cruz Loma Nueva Esperanza", "provincia": "Nor Yungas"},
    {"n": 8, "regional": "San Juan Santiago Tocoroni – Conchitas", "provincia": "Nor Yungas"},
    {"n": 9, "regional": "Chulumani", "provincia": "Sud Yungas"},
    {"n": 10, "regional": "Huancané", "provincia": "Sud Yungas"},
    {"n": 11, "regional": "Irupana", "provincia": "Sud Yungas"},
    {"n": 12, "regional": "Chicaloma", "provincia": "Sud Yungas"},
    {"n": 13, "regional": "Yanacachi", "provincia": "Sud Yungas"},
    {"n": 14, "regional": "Chamaca", "provincia": "Sud Yungas"},
    {"n": 15, "regional": "La Asunta", "provincia": "Sud Yungas"},
    {"n": 16, "regional": "Llojeta", "provincia": "Sud Yungas"},
    {"n": 17, "regional": "Inquisivi", "provincia": "Inquisivi"},
]
REGIONAL_NOMBRES: list[str] = [r["regional"] for r in REGIONALES]
PROVINCIA_POR_REGIONAL: dict[str, str] = {r["regional"]: r["provincia"] for r in REGIONALES}
PROVINCIAS: list[str] = ["Nor Yungas", "Sud Yungas", "Inquisivi"]

# Calidades comerciales usadas en el dataset (orden de mayor a menor calidad)
CALIDADES: list[str] = ["Especial", "Primera", "Segunda", "Tercera"]

# Mercado de referencia del dataset de demostración
MERCADO_REFERENCIA = "Mercado ADEPCOCA – Villa Fátima (La Paz)"

# Asignación aproximada de cada regional a una estación meteorológica de
# referencia. Es configurable: ajústela si utiliza estaciones reales (SENAMHI).
ESTACION_POR_REGIONAL: dict[str, str] = {
    "Coroico": "Coroico",
    "Coripata": "Coripata",
    "Arapata": "Coripata",
    "Milluhuaya": "Coripata",
    "Trinidad Pampa": "Coripata",
    "Suapi Quilo Quilo": "Coroico",
    "Cruz Loma Nueva Esperanza": "Coroico",
    "San Juan Santiago Tocoroni – Conchitas": "Coripata",
    "Chulumani": "Chulumani",
    "Huancané": "Chulumani",
    "Irupana": "Irupana",
    "Chicaloma": "Irupana",
    "Yanacachi": "Chulumani",
    "Chamaca": "Chulumani",
    "La Asunta": "La Asunta",
    "Llojeta": "La Asunta",
    "Inquisivi": "Inquisivi",
}

# ---------------------------------------------------------------------------
# Calendario
# ---------------------------------------------------------------------------
MESES: list[str] = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]
MESES_CORTOS: list[str] = ["Ene", "Feb", "Mar", "Abr", "May", "Jun",
                           "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]

# Estaciones astronómicas del hemisferio sur (meteorológicas)
ESTACION_POR_MES: dict[int, str] = {
    12: "Verano", 1: "Verano", 2: "Verano",
    3: "Otoño", 4: "Otoño", 5: "Otoño",
    6: "Invierno", 7: "Invierno", 8: "Invierno",
    9: "Primavera", 10: "Primavera", 11: "Primavera",
}
ESTACIONES: list[str] = ["Verano", "Otoño", "Invierno", "Primavera"]

# Régimen de lluvias de los Yungas (aproximación climatológica)
EPOCA_POR_MES: dict[int, str] = {m: ("Lluviosa" if m in (11, 12, 1, 2, 3) else "Seca")
                                 for m in range(1, 13)}

# ---------------------------------------------------------------------------
# Unidades y moneda
# ---------------------------------------------------------------------------
# Equivalencias en libras. El "taque" y la "arroba" son unidades tradicionales;
# verifique sus equivalencias con la fuente oficial antes de usarlas.
LIBRAS_POR_UNIDAD: dict[str, float] = {
    "lb": 1.0,
    "kg": 2.204623,
    "arroba": 25.0,
    "taque": 50.0,
    "quintal": 100.0,
}
UNIDADES_PESO: list[str] = list(LIBRAS_POR_UNIDAD.keys())
MONEDAS: list[str] = ["Bs", "USD"]
TIPO_CAMBIO_BS_USD = 6.96  # tipo de cambio oficial de referencia (configurable)

# Rango de referencia del precio por libra (solo para marcar, nunca para eliminar)
RANGO_PRECIO_REFERENCIA: tuple[float, float] = (20.0, 80.0)

# ---------------------------------------------------------------------------
# Tipos de registro (trazabilidad del dato)
# ---------------------------------------------------------------------------
ORIGEN_REAL = "Real"
ORIGEN_SIMULADO = "Simulado"
ESTADO_OBSERVADO = "Observado"
ESTADO_IMPUTADO = "Imputado"
ESTADO_FALTANTE = "Faltante"
TIPOS_REGISTRO: list[str] = ["Real", "Simulado", "Imputado", "Faltante"]

# ---------------------------------------------------------------------------
# Paleta de colores — tema violeta profesional
# ---------------------------------------------------------------------------
# La paleta categórica se validó con las seis comprobaciones de visualización
# (banda de luminosidad, croma mínimo, separación ΔE para protanopía y
# deuteranopía, piso de visión normal y contraste ≥ 3:1) sobre la superficie
# clara (#FFFFFF) y la oscura (#1A1726). El orden es el mecanismo de seguridad:
# los pares vecinos superan ΔE 12 y las tres primeras series pasan incluso
# comparando todos los pares (gráficos con líneas que se cruzan).
COLOR_PRIMARIO = "#6D28D9"      # violeta profundo institucional (encabezados de Excel e informes)
COLOR_VIOLETA = "#7C3AED"
COLOR_PURPURA = "#A855F7"
COLOR_FUCSIA = "#C026D3"
COLOR_TURQUESA = "#0D9488"
COLOR_NARANJA = "#D97706"
COLOR_ROSA = "#DB2777"
COLOR_AZUL_KPI = "#2563EB"      # azul de acento legible en tema claro y oscuro
COLOR_VERDE = "#16A34A"
COLOR_ESMERALDA = COLOR_TURQUESA  # alias conservado por compatibilidad con módulos anteriores
COLOR_AZUL = "#1E1B4B"          # índigo muy oscuro (texto sobre fondos claros)

# Categórica (orden fijo, nunca cíclico): violeta, turquesa, naranja, rosa, azul, verde
SERIES: list[str] = ["#7C3AED", "#0D9488", "#D97706", "#DB2777", "#2563EB", "#16A34A"]
COLOR_NEUTRO = "#8D8AA0"        # serie de contexto (desenfatizada)

# Degradados de las tarjetas KPI con cabecera de color (inicio, fin). El texto blanco
# supera 4,5:1 desde el inicio de cada degradado (WCAG AA para texto normal).
GRADIENTES: dict[str, tuple[str, str]] = {
    "#7C3AED": ("#7C3AED", "#5B21B6"),
    "#0D9488": ("#0F766E", "#134E4A"),
    "#D97706": ("#B45309", "#7C2D12"),
    "#DB2777": ("#DB2777", "#9D174D"),
    "#2563EB": ("#2563EB", "#1E3A8A"),
    "#16A34A": ("#15803D", "#14532D"),
}

# Ordinal para la calidad (de mayor a menor calidad: un solo tono, validado con --ordinal)
COLOR_CALIDAD: dict[str, str] = {
    "Especial": "#5B21B6",
    "Primera": "#7C3AED",
    "Segunda": "#9F75F5",
    "Tercera": "#C0A4F8",
}
COLOR_PROVINCIA: dict[str, str] = {
    "Nor Yungas": SERIES[0],
    "Sud Yungas": SERIES[1],
    "Inquisivi": SERIES[2],
}
COLOR_TIPO_REGISTRO: dict[str, str] = {
    "Real": SERIES[1],
    "Simulado": SERIES[0],
    "Imputado": SERIES[2],
    "Faltante": SERIES[3],
}
# Modelos: orden fijo de dibujo y color fijo por modelo (el color sigue al modelo, no a su
# posición en el ranking). El orden coincide con el de la paleta validada, de modo que las
# series vecinas siempre son distinguibles; los modelos de referencia usan además línea punteada.
ORDEN_MODELOS: list[str] = ["ultimo_valor", "lineal", "ridge", "random_forest", "gradient_boosting",
                            "estacional_ingenuo"]
COLOR_MODELO: dict[str, str] = dict(zip(ORDEN_MODELOS, SERIES))
TRAZO_MODELO: dict[str, str] = {"ultimo_valor": "dot", "estacional_ingenuo": "dot"}
MARCADOR_MODELO: dict[str, str] = {
    "ultimo_valor": "x", "lineal": "square", "ridge": "circle", "random_forest": "diamond",
    "gradient_boosting": "triangle-up", "estacional_ingenuo": "cross",
}
COLOR_ESTACION: dict[str, str] = {
    "Verano": SERIES[2],
    "Otoño": SERIES[3],
    "Invierno": SERIES[4],
    "Primavera": SERIES[1],
}

# Secuenciales (un solo tono violeta). En tema oscuro el extremo bajo se acerca al fondo.
SECUENCIAL_CLARO: list[str] = ["#F3EEFE", "#E2D6FD", "#C9B3FB", "#A98BF8",
                               "#8B5CF6", "#7C3AED", "#6425D0", "#4C1D95"]
SECUENCIAL_OSCURO: list[str] = ["#1C1730", "#2A1F4D", "#3B2770", "#523397",
                                "#6D45C4", "#8B66E8", "#B39BF5", "#DCD0FB"]

# Divergente (dos polos cálido/frío + punto medio neutro)
DIVERGENTE_NEG = "#2563EB"
DIVERGENTE_POS = "#DC4A26"
DIVERGENTE_MEDIO_CLARO = "#EEEDF3"
DIVERGENTE_MEDIO_OSCURO = "#2E2A3D"

# Superficies de las tarjetas (para los separadores de 2 px entre segmentos)
SUPERFICIE_CLARA = "#FFFFFF"
SUPERFICIE_OSCURA = "#1A1726"

# Estados (reservados, siempre acompañados de icono y texto)
ESTADO_COLOR: dict[str, str] = {
    "bueno": "#12A06A",
    "advertencia": "#E5A100",
    "serio": "#E07A3F",
    "critico": "#D64545",
}

# ---------------------------------------------------------------------------
# Parámetros de rendimiento
# ---------------------------------------------------------------------------
MAX_PUNTOS_DISPERSION = 6000      # muestra máxima para diagramas de dispersión
MAX_FILAS_TABLA = 5000            # filas máximas renderizadas en tablas interactivas
SEMILLA = 42
