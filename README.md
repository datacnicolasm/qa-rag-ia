# qa-rag-ia

Herramienta local de calidad de datos para una base de conocimiento RAG. Se ejecuta en este computador, sin internet, sin LLMs y sin embeddings. Evalúa documentos Markdown, Excel y Word, genera evidencias en Markdown y permite revisar el resultado en un dashboard Streamlit.

El motor vive en `src/` y se orquesta desde `run_tests.py`. La interfaz visual es `app.py`.

En Databricks Apps el Volume no se monta en `/Volumes`. La app lee `VOLUME_PATH` desde el recurso `volume` y accede a los archivos con la Files API (`databricks-sdk`).

## Requisitos

- Python 3.10 o superior
- Entorno virtual (`.venv`)
- Dependencias listadas en `requirements.txt`
- Inventario exacto del entorno en `requirements.lock.txt`

## Estructura

```
qa-rag-ia/
├── archivos/            # Documentos reales a evaluar (no se versionan)
├── ejemplo_archivos/    # Datos sintéticos de desarrollo
├── evidencias/          # Reportes de cada corrida (no se versionan)
├── src/                 # Motor: parsers, validadores, chunking y reporting
├── app.py               # Dashboard Streamlit
├── run_tests.py         # Ejecución local por consola
├── config.yaml          # Umbrales y reglas
├── requirements.txt     # Dependencias directas
└── requirements.lock.txt
```

Formatos soportados: `.md`, `.xlsx`, `.xls`, `.docx`.

## Flujo de uso local

### Linux / WSL

```bash
git clone git@github.com:datacnicolasm/qa-rag-ia.git
cd qa-rag-ia
git checkout main
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python scripts/check_env.py
```

### Windows (PowerShell)

```powershell
git clone git@github.com:datacnicolasm/qa-rag-ia.git
cd qa-rag-ia
git checkout main
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python scripts/check_env.py
```

Si PowerShell bloquea la activación del entorno:

```powershell
Set-ExecutionPolicy -Scope CurrentUser RemoteSigned
```

### Evaluar documentos y recoger evidencia

1. Copie los documentos a `archivos/`. Puede conservar subcarpetas.
2. Ejecute las pruebas:

```bash
python run_tests.py
```

O abra el dashboard:

```bash
streamlit run app.py
```

3. Recoja la evidencia en `evidencias/run_YYYYMMDD_HHMMSS/`. El archivo principal para adjuntar o pegar en documentación interna es `reporte.md`.

Si `archivos/` está vacía, el CLI indica usar datos de prueba:

```bash
python run_tests.py --input ejemplo_archivos
```

Cada corrida crea:

- `reporte.md` — resumen listo para copiar o adjuntar
- `report.json`
- `resumen.csv`
- `hallazgos.csv`
- `chunks.csv`
- `duplicados.csv`
- `config_snapshot.yaml`

## Dashboard

```bash
streamlit run app.py
```

Abre `http://localhost:8501`. Desde ahí se puede ejecutar una corrida, revisar métricas y usar **Resumen para copiar/pegar** para copiar `reporte.md` o descargarlo. La sección **Ayuda / Documentación** explica estados, severidades, métricas y cada prueba (`check_id`) en lenguaje sencillo.

## Configuración

Los umbrales viven en `config.yaml`: densidad de extracción, frescura, PII, tamaño de chunks y overlap.

La frescura usa la fecha de modificación (`mtime`) del sistema de archivos. Copiar un archivo puede rejuvenecer esa fecha.

Los hallazgos de PII se enmascaran en las evidencias. El valor original no se escribe a disco.

## Instalación offline / descarga manual de ruedas (`.whl`)

En el computador de la oficina no se debe asumir acceso a PyPI. Descargue el árbol completo en un equipo con red y luego instale desde la carpeta local `wheels/`.

1. En un equipo **con internet**, mismo sistema operativo y misma versión de Python que el equipo destino:

```bash
python -m venv .venv
source .venv/bin/activate
pip download -r requirements.txt -d wheels/
```

En Windows (PowerShell):

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip download -r requirements.txt -d wheels/
```

2. Copie el repositorio y la carpeta `wheels/` al computador de la oficina.

3. En el equipo **sin internet**, cree `.venv`, actívelo e instale solo desde local:

```bash
pip install --no-index --find-links=wheels -r requirements.txt
python scripts/check_env.py
```

`requirements.lock.txt` lista todas las dependencias directas y transitivas con versión exacta. Si `check_env.py` reporta un paquete faltante, busque ese nombre y versión en `wheels/` o descárguelo en el equipo con red.

Advertencia: las ruedas compiladas (`pandas`, `numpy`, `lxml`, `pyarrow`, `pillow`, `PyYAML`, entre otras) dependen del sistema operativo (Windows vs Linux/WSL) y de la versión de Python. Un `.whl` de Linux no sirve en Windows, y uno de Python 3.12 no sirve en 3.10. No copie `.venv` entre equipos.

La carpeta `wheels/` no se versiona en Git.

## Pruebas del motor

```bash
python -m unittest discover -s tests -v
```

Regenerar los datos sintéticos:

```bash
python scripts/generar_ejemplos.py
```

## Git

No se versionan `.venv/`, `.env`, el contenido real de `archivos/` ni el de `evidencias/`. Se conservan `archivos/.gitkeep`, `evidencias/.gitkeep` y el set sintético `ejemplo_archivos/`.

Antes de `git push` a `main` desde este equipo, valide que `archivos/` y `evidencias/` solo contienen `.gitkeep`. Revise `git status` y `git check-ignore -v archivos evidencias`. No suba documentos ni reportes corporativos.
