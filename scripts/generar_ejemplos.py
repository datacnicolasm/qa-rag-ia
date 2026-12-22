"""Genera el set sintético de ejemplo_archivos/."""

from __future__ import annotations

from pathlib import Path

from docx import Document
from openpyxl import Workbook


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "ejemplo_archivos"


POLITICA = """---
autor: Ana Gomez
area: Operaciones
fecha_actualizacion: 2026-11-01
vigencia: 2027-11-01
---

# Política de vacaciones

Esta política describe el procedimiento interno para solicitar vacaciones.
El colaborador registra la solicitud con al menos quince días de anticipación
y el líder directo confirma la cobertura del equipo.

## Alcance

Aplica a personal de planta y contratistas con acceso a la base de conocimiento.

## Enlace interno

Consulte la [guía de onboarding](guia_onboarding.md) para el contexto general.
"""

ONBOARDING = """---
autor: Ana Gomez
area: Talento
fecha_actualizacion: 2026-10-15
vigencia: 2027-10-15
---

# Guía de onboarding

## Objetivo

Entregar el contexto mínimo para que una persona nueva consulte la base de conocimiento.

### Pasos

1. Leer la política de vacaciones.
2. Revisar el catálogo de productos.
3. Confirmar el procedimiento de afiliación.

Texto de cierre suficientemente largo para las pruebas de chunking y de
párrafos repetidos cuando el mismo bloque aparece en más de un documento
de la base de conocimiento sintética.
"""

BORRADOR = """# Borrador incompleto

### Salto de jerarquía

Este archivo está En construcción.

TODO: completar la sección de responsables.
FIXME: falta el dueño del proceso.

Consulte el anexo en [archivo inexistente](anexo_faltante.md).

Contacto de prueba: persona@empresa-demo.local
Teléfono de prueba: 3001234567
Identificador de prueba: CC 1234567890
password = DemoSecret123
"""

COPIA = """---
autor: Sistema QA
area: Control
fecha_actualizacion: 2026-12-01
vigencia: 2027-12-01
---

# Copia de control

Este párrafo sintético se usa para detectar duplicados exactos por hash y
también boilerplate cuando el mismo texto aparece en más de un documento
de la carpeta de ejemplos de desarrollo.
"""


def _write(path: Path, content: str, encoding: str = "utf-8") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding=encoding)


def _xlsx_catalogo(path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Productos"
    sheet.append(["codigo", "nombre", "area", "vigente"])
    sheet.append(["P001", "Pension Obligatoria", "Pensiones", "si"])
    sheet.append(["P002", "Cesantias", "Cesantias", "si"])
    sheet.append(["P003", "Ahorro Voluntario", "Ahorro", "si"])
    workbook.properties.creator = "QA Sintetico"
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def _xlsx_errores(path: Path) -> None:
    workbook = Workbook()
    datos = workbook.active
    datos.title = "Datos"
    datos.append(["codigo", "valor", "calculo"])
    datos.append(["A1", 10, "#REF!"])
    datos.append(["A2", 20, "#DIV/0!"])
    datos.merge_cells("A5:C8")
    datos["A5"] = "bloque combinado"

    vacia = workbook.create_sheet("Vacia")
    vacia["A1"] = None

    sin_header = workbook.create_sheet("SinEncabezado")
    sin_header.append([1, 2, 3])
    sin_header.append([10, 20, 30])

    workbook.properties.creator = "QA Sintetico"
    path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(path)


def _xls_legado(path: Path) -> None:
    try:
        import xlwt
    except ImportError as exc:
        if path.exists():
            return
        raise SystemExit(
            "Para generar legado.xls instale xlwt temporalmente: pip install xlwt==1.3.0"
        ) from exc

    book = xlwt.Workbook()
    sheet = book.add_sheet("Legado")
    headers = ["codigo", "nombre", "estado"]
    for col, header in enumerate(headers):
        sheet.write(0, col, header)
    sheet.write(1, 0, "L001")
    sheet.write(1, 1, "Producto legado")
    sheet.write(1, 2, "activo")
    path.parent.mkdir(parents=True, exist_ok=True)
    book.save(str(path))


def _docx_procedimiento(path: Path) -> None:
    document = Document()
    document.core_properties.author = "QA Sintetico"
    document.core_properties.title = "Procedimiento de afiliacion"
    document.add_heading("Procedimiento de afiliación", level=1)
    document.add_paragraph(
        "Este procedimiento sintético describe los pasos para registrar una afiliación "
        "en el ambiente de pruebas de la herramienta de calidad."
    )
    document.add_paragraph(
        "El analista valida identidad, registra el caso y archiva el soporte en la carpeta correspondiente."
    )
    table = document.add_table(rows=3, cols=2)
    table.cell(0, 0).text = "Paso"
    table.cell(0, 1).text = "Responsable"
    table.cell(1, 0).text = "Validar datos"
    table.cell(1, 1).text = "Analista"
    table.cell(2, 0).text = "Archivar soporte"
    table.cell(2, 1).text = "Backoffice"
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


def _docx_vacio(path: Path) -> None:
    document = Document()
    document.core_properties.author = "QA Sintetico"
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(path)


def main() -> None:
    _write(OUT / "politicas" / "politica_vacaciones.md", POLITICA)
    _write(OUT / "politicas" / "guia_onboarding.md", ONBOARDING)
    _write(OUT / "politicas" / "borrador_incompleto.md", BORRADOR)
    _write(OUT / "duplicados" / "copia_a.md", COPIA)
    _write(OUT / "duplicados" / "copia_b.md", COPIA)
    _xlsx_catalogo(OUT / "tablas" / "catalogo_productos.xlsx")
    _xlsx_errores(OUT / "tablas" / "hoja_con_errores.xlsx")
    _xls_legado(OUT / "tablas" / "legado.xls")
    _docx_procedimiento(OUT / "procedimientos" / "procedimiento_afiliacion.docx")
    _docx_vacio(OUT / "procedimientos" / "documento_vacio.docx")
    print(f"Ejemplos generados en {OUT}")


if __name__ == "__main__":
    main()
