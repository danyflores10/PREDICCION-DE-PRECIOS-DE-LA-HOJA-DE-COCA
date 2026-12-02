"""Logotipo oficial de ADEPCOCA: imágenes incrustadas (data URI) y estilos del logo según el tema."""
from __future__ import annotations

import base64
from functools import lru_cache
from pathlib import Path

from utils.config import LOGO_MASCARA_FILE

# Colores del texto del logotipo oficial (título «ADEPCOCA» y lema) en modo claro y oscuro.
TEXTO_CLARO = ("#074B22", "#08762F")
TEXTO_OSCURO = ("#FFFFFF", "#A7D9B9")
# Fila (en % del alto) que separa el título del lema dentro de la imagen horizontal.
CORTE_TITULO = "56%"

_TIPOS = {".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
          ".svg": "image/svg+xml"}


@lru_cache(maxsize=16)
def data_uri(ruta: Path) -> str:
    """Devuelve la imagen como data URI (cadena vacía si el archivo no existe)."""
    try:
        datos = Path(ruta).read_bytes()
    except OSError:
        return ""
    tipo = _TIPOS.get(Path(ruta).suffix.lower(), "application/octet-stream")
    return f"data:{tipo};base64,{base64.b64encode(datos).decode('ascii')}"


def css_logo_lateral() -> str:
    """Estilos del logotipo de la barra lateral.

    ``st.logo`` muestra el emblema y la franja de colores (``logo-adepcoca-partes.png``). El texto se pinta
    con un fondo de dos colores recortado por la silueta del logo completo (``mask``), de modo que «ADEPCOCA»
    se ve verde oscuro en modo claro y blanco en modo oscuro, siempre sobre fondo transparente.
    """
    mascara = data_uri(LOGO_MASCARA_FILE)
    if not mascara:
        return ""
    t1c, t2c = TEXTO_CLARO
    t1o, t2o = TEXTO_OSCURO
    return f"""
@supports ((mask-image: url("")) or (-webkit-mask-image: url(""))) {{
  [data-testid="stSidebar"][aria-expanded="true"] img[data-testid="stSidebarLogo"] {{
    height: auto; width: 100%; max-width: 236px; aspect-ratio: 562 / 128; margin: 0;
    object-fit: fill;
    background: linear-gradient(to bottom, light-dark({t1c}, {t1o}) 0 {CORTE_TITULO},
                                light-dark({t2c}, {t2o}) {CORTE_TITULO} 100%);
    -webkit-mask: url("{mascara}") 0 0 / 100% 100% no-repeat;
    mask: url("{mascara}") 0 0 / 100% 100% no-repeat;
  }}
}}"""
