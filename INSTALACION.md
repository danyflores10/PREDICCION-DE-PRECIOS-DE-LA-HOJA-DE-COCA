# Manual de instalación y despliegue — ADEPCOCA Analytics

## 1. Requisitos

| Elemento | Requisito |
|---|---|
| Sistema operativo | Windows 10/11, macOS 12+ o Linux (Ubuntu 22.04+) |
| Python | **3.12** (verificado con 3.12.10) |
| Memoria | 4 GB de RAM como mínimo (8 GB recomendados para datasets grandes) |
| Navegador | Chrome, Edge, Firefox o Safari actualizados |
| Internet | Solo para instalar dependencias. Sin conexión, la app funciona y usa la fuente tipográfica del sistema. |

Compruebe la versión de Python:

```bash
python --version
```

## 2. Instalación en Windows (PowerShell)

```powershell
cd "ruta\a\la\carpeta\del\proyecto"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

Si PowerShell bloquea la activación del entorno, ejecute una vez:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

## 3. Instalación en macOS o Linux

```bash
cd ruta/a/la/carpeta/del/proyecto
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

## 4. Ejecución

```bash
python -m streamlit run app.py
```

Se abre `http://localhost:8501`. Opciones útiles:

```bash
python -m streamlit run app.py --server.port 8600            # otro puerto
python -m streamlit run app.py --server.address 0.0.0.0      # acceso desde otros equipos de la red local
```

Al iniciar, el sistema carga automáticamente el dataset de demostración simulado. Para trabajar con datos propios,
vaya a **Gestión del dataset → Importar** (ver la sección 5 del README).

**Modo claro u oscuro:** menú ⋮ (esquina superior derecha) › *Settings* › *App theme*.

## 5. Verificación de la instalación (pruebas)

```bash
python -m pip install -r requirements-dev.txt
python -m pytest
```

Resultado esperado: `81 passed` (aproximadamente 40 segundos).

## 6. Problemas frecuentes

| Síntoma | Solución |
|---|---|
| `python` no se reconoce | Instale Python 3.12 desde python.org marcando «Add Python to PATH», o use `py -3.12` en Windows. |
| `Port 8501 is already in use` | Cierre la otra instancia o use `--server.port 8600`. |
| Caracteres extraños (Ã©, �) al importar | En **Opciones de lectura** elija la codificación correcta (Latin-1 o Windows-1252 para archivos de Excel antiguos). |
| Todo el archivo aparece en una sola columna | En **Opciones de lectura** elija el delimitador (normalmente punto y coma). |
| Archivo `.xls` rechazado | Guárdelo como `.xlsx` o `.csv` desde Excel. |
| La app tarda en la primera carga | Es la lectura y el procesamiento inicial del dataset (unos segundos); luego se usa la caché. |
| Error al instalar dependencias | Actualice pip (`python -m pip install --upgrade pip`) y verifique que usa Python 3.12. |

## 7. Regenerar los datasets de demostración

```bash
python scripts/generar_datasets_demo.py
```

Usa una semilla fija, por lo que produce exactamente los mismos archivos en `data/demo/`.

## 8. Despliegue

### 8.1 Streamlit Community Cloud (gratuito)

1. Suba el proyecto a un repositorio de GitHub (incluida la carpeta `data/demo/`; el `.gitignore` ya excluye
   entornos virtuales, cachés y archivos generados).
2. Ingrese a <https://share.streamlit.io>, elija **Create app** y seleccione el repositorio y la rama.
3. Indique `app.py` como archivo principal y, en **Advanced settings**, Python **3.12**.
4. Presione **Deploy**. Las dependencias se instalan desde `requirements.txt`.

Notas: los archivos que los usuarios suban se guardan en un disco temporal que se borra cuando la app se reinicia;
el límite de carga se define en `.streamlit/config.toml` (`maxUploadSize = 200` MB).

### 8.2 Servidor propio (Linux)

```bash
sudo apt install python3.12 python3.12-venv
git clone <repositorio> adepcoca-analytics && cd adepcoca-analytics
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m streamlit run app.py --server.address 0.0.0.0 --server.port 8501
```

Para que se ejecute como servicio, cree `/etc/systemd/system/adepcoca.service`:

```ini
[Unit]
Description=ADEPCOCA Analytics
After=network.target

[Service]
WorkingDirectory=/opt/adepcoca-analytics
ExecStart=/opt/adepcoca-analytics/.venv/bin/python -m streamlit run app.py --server.port 8501
Restart=always
User=www-data

[Install]
WantedBy=multi-user.target
```

```bash
sudo systemctl daemon-reload && sudo systemctl enable --now adepcoca
```

Si se publica detrás de Nginx, el proxy debe permitir WebSocket (`proxy_http_version 1.1`, cabeceras
`Upgrade` y `Connection "upgrade"`).

### 8.3 Docker (opcional)

El proyecto incluye un `Dockerfile`:

```bash
docker build -t adepcoca-analytics .
docker run -p 8501:8501 adepcoca-analytics
```

> El despliegue en Streamlit Community Cloud y la imagen Docker se documentan según el procedimiento estándar, pero
> no se ejecutaron en el equipo de desarrollo. La instalación local, las pruebas y la ejecución sí fueron verificadas.



python -m streamlit run app.py CODIGO PARA LEVANTAR 