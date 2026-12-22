"""Textos de ayuda del dashboard: estados, métricas, catálogo de pruebas y FAQ."""

from __future__ import annotations

from typing import Any, Callable


ThresholdFn = Callable[[dict[str, Any]], str]

BLOCK_INTEGRITY = "integridad"
BLOCK_GOVERNANCE = "gobierno"
BLOCK_CHUNKING = "chunking"
BLOCK_DISCOVERY = "descubrimiento"

HELP_BLOCKS = (
    {
        "id": BLOCK_INTEGRITY,
        "titulo": "Integridad y Parsing",
        "prefijos": "INT_*, XLS_*, DOC_*, MD_*",
    },
    {
        "id": BLOCK_GOVERNANCE,
        "titulo": "Gobierno, Metadatos, PII y Duplicados",
        "prefijos": "GOV_*",
    },
    {
        "id": BLOCK_CHUNKING,
        "titulo": "Simulación de Chunking",
        "prefijos": "CHK_*",
    },
)

STATUS_HELP = {
    "Aprobado": (
        "El archivo, o la corrida completa, no tiene hallazgos FAIL ni WARN. "
        "Puede haber avisos INFO, que no cambian el estado."
    ),
    "Alerta": (
        "Hay al menos un hallazgo WARN y ningún FAIL. El documento se puede revisar, "
        "pero conviene corregir las alertas antes de usarlo como fuente RAG."
    ),
    "Rechazado": (
        "Hay al menos un hallazgo FAIL. El archivo no está en condiciones de entrar "
        "a la base de conocimiento hasta corregir esos problemas."
    ),
}

SEVERITY_HELP = {
    "PASS": "La prueba se ejecutó y el documento cumplió el criterio.",
    "INFO": "Aviso informativo. No cambia el estado a Alerta ni a Rechazado.",
    "WARN": "Hay un problema que conviene corregir. Si no hay FAIL, el estado queda en Alerta.",
    "FAIL": "Hay un problema grave. El archivo y, si aplica, la corrida quedan en Rechazado.",
}

GUIDE_INTRO = (
    "Esta herramienta revisa documentos Markdown, Excel y Word antes de usarlos "
    "en una base de conocimiento RAG. No usa modelos de lenguaje ni embeddings: "
    "abre cada archivo, extrae el texto y aplica reglas fijas de integridad, "
    "gobierno y simulación de chunking."
)

GUIDE_READING = (
    "Empiece por el estado global. Luego mire cuántos archivos quedaron en "
    "Aprobado, Alerta o Rechazado. En Hallazgos filtre por FAIL y WARN. "
    "Cada fila tiene un ID de prueba; use Ver en Ayuda para leer qué significa "
    "y qué hacer."
)

GLOSSARY = (
    {
        "id": "densidad_chars_kb",
        "nombre": "Densidad de extracción",
        "aliases": ("densidad", "chars_kb", "INT_DENSITY"),
        "definicion": (
            "Cantidad de caracteres de texto extraído por cada kilobyte del archivo. "
            "Si un documento pesa mucho y aporta poco texto, suele haber imágenes, "
            "formato pesado o contenido que el motor no puede leer."
        ),
    },
    {
        "id": "dias_sin_modificar",
        "nombre": "Días sin modificar",
        "aliases": ("frescura", "GOV_FRESHNESS"),
        "definicion": (
            "Días transcurridos desde la última modificación del archivo en disco. "
            "Sirve para detectar documentos posiblemente desactualizados."
        ),
    },
    {
        "id": "mtime",
        "nombre": "Fecha de modificación",
        "aliases": ("mtime", "fecha"),
        "definicion": (
            "Fecha y hora en que el sistema de archivos registró el último cambio. "
            "Copiar un archivo a otra carpeta puede actualizar esta fecha."
        ),
    },
    {
        "id": "n_chunks",
        "nombre": "Cantidad de chunks",
        "aliases": ("chunks", "n_chunks"),
        "definicion": (
            "Número de fragmentos en que la simulación partió el documento. "
            "Un RAG suele indexar y recuperar estos fragmentos, no el archivo entero."
        ),
    },
    {
        "id": "chunk_tokens_p90",
        "nombre": "Percentil 90 del tamaño de chunk",
        "aliases": ("tokens_p90", "p90", "CHK_OVERSIZE"),
        "definicion": (
            "Tamaño, en tokens aproximados, por debajo del cual está el 90 % de los chunks. "
            "Si este valor es muy alto, hay fragmentos demasiado grandes para una recuperación precisa."
        ),
    },
    {
        "id": "n_huerfanos",
        "nombre": "Chunks huérfanos",
        "aliases": ("huerfanos", "huérfanos", "CHK_ORPHAN"),
        "definicion": (
            "Fragmentos con texto, pero más cortos que el mínimo configurado. "
            "Suelen ser títulos sueltos o restos de partición que aportan poco contexto."
        ),
    },
    {
        "id": "truncados",
        "nombre": "Chunks truncados",
        "aliases": ("truncado", "n_truncados"),
        "definicion": (
            "Fragmentos que se cortaron porque una unidad de texto (párrafo, oración o fila de Excel) "
            "superaba el tamaño máximo. El contenido se conserva, pero el corte puede partir una idea."
        ),
    },
    {
        "id": "encoding",
        "nombre": "Codificación del archivo",
        "aliases": ("encoding", "utf-8", "MD_ENCODING"),
        "definicion": (
            "Forma en que están guardados los caracteres del archivo. Lo esperado es UTF-8. "
            "Si el Markdown usa otra codificación, pueden aparecer tildes o eñes dañadas."
        ),
    },
    {
        "id": "boilerplate",
        "nombre": "Boilerplate",
        "aliases": ("boilerplate", "GOV_BOILERPLATE", "párrafo repetido"),
        "definicion": (
            "Párrafo repetido de forma casi exacta en varios documentos, por ejemplo un aviso legal "
            "o un pie de página. En un RAG puede inflar resultados duplicados."
        ),
    },
    {
        "id": "pii_hits",
        "nombre": "Hallazgos de PII",
        "aliases": ("pii", "datos personales", "GOV_PII"),
        "definicion": (
            "Cantidad de pruebas de datos personales o secretos que salieron en WARN o FAIL "
            "para ese archivo. El valor original no se muestra: solo una versión enmascarada."
        ),
    },
    {
        "id": "chars_extraidos",
        "nombre": "Caracteres extraídos",
        "aliases": ("chars", "texto extraído"),
        "definicion": (
            "Cantidad de caracteres de texto que el motor pudo leer del archivo. "
            "Si es cero, el documento está vacío o no se pudo extraer contenido útil."
        ),
    },
    {
        "id": "n_fail",
        "nombre": "Conteo FAIL",
        "aliases": ("fail", "n_fail"),
        "definicion": "Número de pruebas de ese archivo que terminaron en FAIL.",
    },
    {
        "id": "n_warn",
        "nombre": "Conteo WARN",
        "aliases": ("warn", "n_warn"),
        "definicion": "Número de pruebas de ese archivo que terminaron en WARN.",
    },
    {
        "id": "marcadores_pendientes",
        "nombre": "Marcadores pendientes",
        "aliases": ("TODO", "TBD", "GOV_PENDING_MARKERS"),
        "definicion": (
            "Marcas de contenido incompleto encontradas en el texto, como TODO, TBD o PENDIENTE. "
            "Indican que el documento todavía no está listo para publicarse."
        ),
    },
)

FAQ = (
    {
        "id": "pii_masked",
        "pregunta": "¿Por qué los datos personales siempre se ven enmascarados?",
        "respuesta": (
            "Porque la evidencia se puede copiar o adjuntar. El motor detecta correos, teléfonos, "
            "identificadores y secretos, pero en el tablero y en los archivos de evidencia solo "
            "guarda una versión recortada, por ejemplo ab***@***.com o ***1234. El valor original "
            "no se escribe a disco."
        ),
    },
    {
        "id": "mtime_copy",
        "pregunta": "¿Por qué cambian los días sin modificar al copiar archivos?",
        "respuesta": (
            "La frescura usa la fecha de modificación del sistema de archivos (mtime). "
            "Al copiar o descargar un documento, esa fecha puede quedar como la de hoy, "
            "aunque el contenido sea antiguo. Si necesita la fecha real de negocio, "
            "incluya fecha_actualizacion en los metadatos del documento."
        ),
    },
    {
        "id": "no_semantic",
        "pregunta": "¿Por qué no hay modelo semántico ni Golden Dataset en esta versión?",
        "respuesta": (
            "Esta versión es local y determinística: revisa formato, metadatos, duplicados, "
            "PII y una simulación de chunking. No compara significado con un modelo, "
            "no calcula embeddings y no evalúa respuestas contra un conjunto de preguntas de oro. "
            "Sirve para dejar la base documental limpia antes de indexarla."
        ),
    },
    {
        "id": "share_report",
        "pregunta": "¿Cómo comparto el reporte de una corrida?",
        "respuesta": (
            "Abra Resumen para copiar/pegar, copie el Markdown o descargue reporte.md. "
            "También puede tomar el archivo desde evidencias/run_YYYYMMDD_HHMMSS/reporte.md. "
            "Ese documento resume estado, hallazgos FAIL/WARN y métricas de chunking."
        ),
    },
)


def _join(values: list[Any] | tuple[Any, ...] | None) -> str:
    if not values:
        return "(ninguno)"
    return ", ".join(str(item) for item in values)


def _threshold_none(_config: dict[str, Any]) -> str:
    return "No aplica un umbral numérico; la prueba es de sí/no."


def _threshold_min_chars(config: dict[str, Any]) -> str:
    value = config["integrity"]["min_extracted_chars"]
    return f"Mínimo de caracteres extraíbles: {value}."


def _threshold_density(config: dict[str, Any]) -> str:
    integrity = config["integrity"]
    return (
        f"Aplica a archivos de al menos {integrity['density_min_file_kb']} KB. "
        f"Alerta si hay menos de {integrity['density_min_chars_per_kb']} caracteres por KB."
    )


def _threshold_merged(config: dict[str, Any]) -> str:
    ratio = float(config["integrity"]["xlsx_max_merged_ratio"])
    return f"Alerta si las celdas combinadas superan el {ratio:.0%} de las celdas usadas."


def _threshold_headers(config: dict[str, Any]) -> str:
    integrity = config["integrity"]
    required = "sí" if integrity.get("xlsx_require_header_row") else "no"
    ratio = float(integrity["xlsx_empty_header_cell_ratio_warn"])
    return (
        f"Exigir encabezado en la primera fila: {required}. "
        f"Alerta si más del {ratio:.0%} de esas celdas está vacío, "
        "o si al menos la mitad parece numérica."
    )


def _threshold_formula(config: dict[str, Any]) -> str:
    tokens = _join(config["integrity"].get("xlsx_formula_errors"))
    return f"Falla si aparece alguno de estos errores de fórmula: {tokens}."


def _threshold_heading(config: dict[str, Any]) -> str:
    allowed = bool(config["integrity"].get("md_allow_heading_skip"))
    if allowed:
        return "La configuración actual permite saltos de nivel en encabezados."
    return "La configuración actual no permite saltar niveles, por ejemplo de H1 a H3."


def _threshold_required_fields(config: dict[str, Any]) -> str:
    fields = _join(config["governance"].get("required_fields"))
    return f"Campos obligatorios actuales: {fields}."


def _threshold_freshness(config: dict[str, Any]) -> str:
    days = config["governance"]["freshness_max_days"]
    return f"Alerta si el archivo lleva más de {days} días sin modificarse."


def _threshold_pending(config: dict[str, Any]) -> str:
    markers = _join(config["governance"].get("pending_markers"))
    return f"Marcadores vigilados: {markers}."


def _threshold_pii(config: dict[str, Any]) -> str:
    gov = config["governance"]
    enabled = "activa" if gov.get("pii_enabled", True) else "apagada"
    masked = "sí" if gov.get("pii_mask_in_evidence", True) else "no"
    domains = _join(gov.get("pii_exclude_email_domains"))
    return (
        f"Detección de PII: {enabled}. Severidad: {gov.get('pii_severity', 'WARN')}. "
        f"Enmascarar en evidencia: {masked}. Dominios de correo excluidos: {domains}."
    )


def _threshold_boilerplate(config: dict[str, Any]) -> str:
    gov = config["governance"]
    return (
        f"Un párrafo cuenta como boilerplate si tiene al menos {gov['boilerplate_min_chars']} "
        f"caracteres y aparece en {gov['boilerplate_min_docs']} o más documentos."
    )


def _threshold_chunk_empty(config: dict[str, Any]) -> str:
    chunking = config["chunking"]
    return (
        f"Tamaño objetivo: {chunking['chunk_size_tokens']} tokens. "
        f"Falla si no hay chunks o si alguno queda vacío."
    )


def _threshold_orphan(config: dict[str, Any]) -> str:
    chunking = config["chunking"]
    ratio = float(chunking["orphan_ratio_warn"])
    return (
        f"Un chunk es huérfano si tiene texto y menos de {chunking['min_chunk_tokens']} tokens. "
        f"Alerta si los huérfanos superan el {ratio:.0%} de los chunks del documento."
    )


def _threshold_oversize(config: dict[str, Any]) -> str:
    value = config["chunking"]["max_chunk_tokens_warn"]
    return f"Alerta si el percentil 90 del tamaño de chunks supera {value} tokens."


def _threshold_skipped(config: dict[str, Any]) -> str:
    extensions = _join(config["discovery"].get("extensions"))
    return f"Extensiones soportadas: {extensions}. Los archivos ocultos o temporales se ignoran."


def _check(
    check_id: str,
    nombre: str,
    bloque: str,
    que_valida: str,
    por_que_rag: str,
    accion: str,
    umbral_fn: ThresholdFn,
) -> dict[str, Any]:
    return {
        "check_id": check_id,
        "nombre": nombre,
        "bloque": bloque,
        "que_valida": que_valida,
        "por_que_rag": por_que_rag,
        "accion": accion,
        "umbral_fn": umbral_fn,
    }


CHECKS: tuple[dict[str, Any], ...] = (
    _check(
        "DISC_SKIPPED",
        "Archivo omitido",
        BLOCK_INTEGRITY,
        "Detecta archivos de la carpeta de entrada que no se evaluaron, porque la extensión no está soportada o no se pudieron leer.",
        "Si un documento queda fuera, el RAG no lo verá aunque esté en la carpeta de origen.",
        "Convierta el archivo a .md, .xlsx, .xls o .docx, o revise permisos y vuelva a ejecutar.",
        _threshold_skipped,
    ),
    _check(
        "INT_READABLE",
        "Archivo legible",
        BLOCK_INTEGRITY,
        "Comprueba que el archivo se pueda abrir y parsear.",
        "Un RAG no puede indexar un documento corrupto o ilegible.",
        "Vuelva a exportar o copiar el archivo desde la fuente original y confirme que abre en su aplicación habitual.",
        _threshold_none,
    ),
    _check(
        "INT_NOT_PASSWORD",
        "Sin contraseña",
        BLOCK_INTEGRITY,
        "Comprueba que el archivo no esté protegido o cifrado.",
        "Un archivo con clave no entrega texto al pipeline de indexación.",
        "Quite la protección, guarde una copia abierta y reemplácela en la carpeta de entrada.",
        _threshold_none,
    ),
    _check(
        "INT_NOT_EMPTY",
        "Contenido extraíble",
        BLOCK_INTEGRITY,
        "Comprueba que el archivo no esté vacío y que se haya extraído texto.",
        "Un documento sin texto no aporta respuestas ni fragmentos útiles.",
        "Complete el contenido o retire el archivo si es un placeholder.",
        _threshold_min_chars,
    ),
    _check(
        "INT_DENSITY",
        "Densidad de extracción",
        BLOCK_INTEGRITY,
        "Compara el peso del archivo con el texto realmente extraído.",
        "Un PDF exportado a Word, o un Excel con muchas imágenes, puede verse completo y casi no aportar texto al RAG.",
        "Revise si el contenido está en imágenes o en objetos no textuales. Pase el texto a un formato extraíble.",
        _threshold_density,
    ),
    _check(
        "XLS_EMPTY_SHEET",
        "Hoja de Excel vacía",
        BLOCK_INTEGRITY,
        "Marca hojas que no tienen celdas usadas.",
        "Las hojas vacías ensucian el inventario y pueden generar chunks sin información.",
        "Elimine la hoja vacía o complete los datos que debería contener.",
        _threshold_none,
    ),
    _check(
        "XLS_MERGED_CELLS",
        "Celdas combinadas",
        BLOCK_INTEGRITY,
        "Mide qué proporción de las celdas usadas está combinada.",
        "Las celdas combinadas dificultan leer tablas fila por fila, que es como el RAG suele consumir Excel.",
        "Descombine celdas y deje un valor por celda, con encabezados claros.",
        _threshold_merged,
    ),
    _check(
        "XLS_HEADERS",
        "Encabezados de tabla",
        BLOCK_INTEGRITY,
        "Revisa que la primera fila tenga nombres de columna claros.",
        "Sin encabezados, cada fila pierde el significado de sus campos al convertirse en texto.",
        "Ponga nombres descriptivos en la primera fila y evite encabezados vacíos o numéricos.",
        _threshold_headers,
    ),
    _check(
        "XLS_FORMULA_ERROR",
        "Errores de fórmula",
        BLOCK_INTEGRITY,
        "Busca errores de Excel como #REF!, #N/A o #VALUE! en valores o fórmulas.",
        "Esos errores se indexarían como texto y contaminarían las respuestas.",
        "Corrija las fórmulas o reemplace el error por el valor correcto antes de indexar.",
        _threshold_formula,
    ),
    _check(
        "DOC_STRUCTURE",
        "Estructura Word",
        BLOCK_INTEGRITY,
        "Comprueba que el documento Word tenga párrafos o tablas.",
        "Un .docx sin estructura extraíble no se puede partir en chunks útiles.",
        "Abra el archivo, confirme que tiene texto o tablas, y vuelva a guardarlo.",
        _threshold_none,
    ),
    _check(
        "DOC_EXTRACTABLE_TEXT",
        "Texto extraíble en Word",
        BLOCK_INTEGRITY,
        "Alerta si el documento tiene imágenes y casi no tiene texto.",
        "El RAG no lee el contenido visual; si todo está en capturas, la respuesta saldrá vacía o incompleta.",
        "Transcriba el texto de las imágenes o agregue una versión textual del procedimiento.",
        _threshold_min_chars,
    ),
    _check(
        "MD_ENCODING",
        "Codificación Markdown",
        BLOCK_INTEGRITY,
        "Avisa si el Markdown no estaba en UTF-8 y hubo que usar otra codificación.",
        "Una mala codificación rompe tildes y eñes, y el RAG recuperaría texto ilegible.",
        "Guarde el archivo como UTF-8 y revise que el texto se vea bien.",
        _threshold_none,
    ),
    _check(
        "MD_FRONTMATTER",
        "Frontmatter YAML",
        BLOCK_INTEGRITY,
        "Revisa el bloque YAML inicial del Markdown, si existe.",
        "Ahí suelen vivir autor, área, fecha y vigencia. Si el YAML está roto, esos metadatos se pierden.",
        "Corrija el YAML entre las marcas --- del inicio del archivo.",
        _threshold_none,
    ),
    _check(
        "MD_HEADING_SKIP",
        "Jerarquía de encabezados",
        BLOCK_INTEGRITY,
        "Detecta saltos de nivel, por ejemplo pasar de un título H1 a un H3.",
        "El chunking usa los encabezados para cortar por secciones. Una jerarquía rota mezcla temas.",
        "Ordene los títulos sin saltar niveles, o active md_allow_heading_skip si el salto es intencional.",
        _threshold_heading,
    ),
    _check(
        "MD_ORPHAN_HTML",
        "HTML huérfano",
        BLOCK_INTEGRITY,
        "Busca etiquetas HTML abiertas o cerradas que no tienen pareja.",
        "El HTML roto puede quedar visible en el chunk y ensuciar la respuesta.",
        "Cierre o elimine las etiquetas huérfanas. Las etiquetas vacías como <br> o <img> sí están permitidas.",
        _threshold_none,
    ),
    _check(
        "MD_BROKEN_LINK",
        "Enlace local roto",
        BLOCK_INTEGRITY,
        "Comprueba que los enlaces relativos o locales apunten a un archivo existente.",
        "Un enlace roto impide seguir la trazabilidad entre documentos de la base.",
        "Corrija la ruta o restaure el archivo destino.",
        _threshold_none,
    ),
    _check(
        "MD_EXTERNAL_LINK",
        "Enlace externo",
        BLOCK_INTEGRITY,
        "Informa que hay enlaces http, https o mailto. No los abre, porque el motor trabaja sin red.",
        "Sirve para saber que el documento depende de contenido fuera de la carpeta local.",
        "Si el enlace es crítico, copie el contenido necesario al repositorio documental.",
        _threshold_none,
    ),
    _check(
        "GOV_REQUIRED_METADATA",
        "Metadatos obligatorios",
        BLOCK_GOVERNANCE,
        "Verifica que estén autor, área, fecha de actualización y vigencia, u otros campos configurados.",
        "Sin metadatos, es difícil saber si un fragmento sigue vigente o de qué área proviene.",
        "Complete los campos faltantes en el frontmatter, encabezado o propiedades del documento.",
        _threshold_required_fields,
    ),
    _check(
        "GOV_DATE_FALLBACK",
        "Fecha tomada del archivo",
        BLOCK_GOVERNANCE,
        "Informa que fecha_actualizacion no estaba en el contenido y se usó la fecha de modificación del archivo.",
        "Esa fecha puede no reflejar la vigencia real del documento.",
        "Agregue fecha_actualizacion en los metadatos del documento.",
        _threshold_none,
    ),
    _check(
        "GOV_FRESHNESS",
        "Frescura del archivo",
        BLOCK_GOVERNANCE,
        "Mide cuántos días lleva el archivo sin modificarse.",
        "Un documento viejo puede contradecir procesos actuales y el RAG lo citaría igual.",
        "Revise si el contenido sigue vigente, actualícelo o archive el archivo.",
        _threshold_freshness,
    ),
    _check(
        "GOV_PENDING_MARKERS",
        "Marcadores de pendiente",
        BLOCK_GOVERNANCE,
        "Busca marcas de borrador como TODO, TBD, FIXME o PENDIENTE.",
        "Indexar un borrador hace que el RAG responda con contenido incompleto.",
        "Complete o elimine esas marcas antes de publicar el documento.",
        _threshold_pending,
    ),
    _check(
        "GOV_PII",
        "Sin PII detectada",
        BLOCK_GOVERNANCE,
        "Resultado de control cuando no aparecen patrones básicos de datos personales o secretos.",
        "Confirma que, con las reglas actuales, no se vieron correos, teléfonos, identificadores ni secretos.",
        "No requiere acción. Si el documento igual contiene datos sensibles en otro formato, revíselo a mano.",
        _threshold_pii,
    ),
    _check(
        "GOV_PII_EMAIL",
        "Correo electrónico",
        BLOCK_GOVERNANCE,
        "Detecta posibles direcciones de correo en el texto.",
        "Un RAG no debería exponer correos personales o internos si la base es de consulta amplia.",
        "Quite o reemplace el correo, o confirme que es un buzón institucional autorizado. La evidencia ya sale enmascarada.",
        _threshold_pii,
    ),
    _check(
        "GOV_PII_PHONE",
        "Teléfono",
        BLOCK_GOVERNANCE,
        "Detecta posibles números de teléfono.",
        "Los teléfonos personales no deberían quedar indexados en una base de conocimiento.",
        "Elimine el número o sustitúyalo por un canal institucional. Revise el original; el tablero solo muestra el valor enmascarado.",
        _threshold_pii,
    ),
    _check(
        "GOV_PII_ID",
        "Cédula, NIT o identificador",
        BLOCK_GOVERNANCE,
        "Detecta posibles cédulas, NIT u otros identificadores.",
        "Esos datos son sensibles y no deben viajar en fragmentos recuperables.",
        "Retire el identificador del documento o anonimícelo. No copie el valor original a tickets o chats.",
        _threshold_pii,
    ),
    _check(
        "GOV_PII_SECRET",
        "Secreto o credencial",
        BLOCK_GOVERNANCE,
        "Detecta posibles contraseñas, tokens, API keys o cadenas tipo Bearer.",
        "Un secreto indexado puede filtrarse en una respuesta del RAG.",
        "Elimine el secreto, rótelo si era real y vuelva a evaluar el archivo.",
        _threshold_pii,
    ),
    _check(
        "GOV_DUP_HASH",
        "Duplicado exacto",
        BLOCK_GOVERNANCE,
        "Compara la huella SHA-256 de cada archivo para encontrar copias idénticas.",
        "Los duplicados hacen que el RAG recupere el mismo contenido varias veces.",
        "Deje una sola copia vigente y retire o archive las demás.",
        _threshold_none,
    ),
    _check(
        "GOV_BOILERPLATE",
        "Párrafo repetido",
        BLOCK_GOVERNANCE,
        "Busca párrafos largos repetidos de forma exacta en varios documentos.",
        "El texto repetido ocupa espacio de recuperación y puede desplazar contenido específico.",
        "Mueva el texto común a un solo documento de referencia o acórtelo en cada archivo.",
        _threshold_boilerplate,
    ),
    _check(
        "CHK_EMPTY",
        "Chunks vacíos",
        BLOCK_CHUNKING,
        "Comprueba que la simulación haya producido fragmentos y que ninguno esté vacío.",
        "Un chunk vacío no se puede recuperar ni citar.",
        "Revise si el documento tiene texto real. Si el archivo es válido y aun así falla, revise el contenido extraído.",
        _threshold_chunk_empty,
    ),
    _check(
        "CHK_ORPHAN",
        "Chunks huérfanos",
        BLOCK_CHUNKING,
        "Mide qué proporción de fragmentos quedó por debajo del tamaño mínimo.",
        "Los fragmentos demasiado cortos suelen recuperar títulos o frases sueltas, sin contexto.",
        "Agrupe secciones muy cortas, complete el contenido o ajuste min_chunk_tokens y orphan_ratio_warn si el umbral no aplica a este corpus.",
        _threshold_orphan,
    ),
    _check(
        "CHK_OVERSIZE",
        "Chunks demasiado grandes",
        BLOCK_CHUNKING,
        "Revisa el percentil 90 del tamaño de los fragmentos.",
        "Un chunk demasiado grande mezcla temas y empeora la precisión de la búsqueda.",
        "Parta secciones largas con subtítulos, o reduzca chunk_size_tokens si el corpus lo necesita.",
        _threshold_oversize,
    ),
)

CHECKS_BY_ID = {item["check_id"]: item for item in CHECKS}
GLOSSARY_BY_ID = {item["id"]: item for item in GLOSSARY}

REQUIRED_CHECK_FIELDS = (
    "check_id",
    "nombre",
    "bloque",
    "que_valida",
    "por_que_rag",
    "accion",
    "umbral_fn",
)


def catalog_ids() -> set[str]:
    return set(CHECKS_BY_ID)


def get_check(check_id: str | None) -> dict[str, Any] | None:
    if not check_id:
        return None
    return CHECKS_BY_ID.get(check_id)


def get_glossary_term(term_id: str | None) -> dict[str, Any] | None:
    if not term_id:
        return None
    if term_id in GLOSSARY_BY_ID:
        return GLOSSARY_BY_ID[term_id]
    lowered = term_id.lower()
    for item in GLOSSARY:
        aliases = {item["id"].lower(), item["nombre"].lower(), *(alias.lower() for alias in item["aliases"])}
        if lowered in aliases:
            return item
    return None


def help_block_for(bloque_or_check: str | None) -> str | None:
    if not bloque_or_check:
        return None
    if bloque_or_check in {BLOCK_INTEGRITY, BLOCK_GOVERNANCE, BLOCK_CHUNKING}:
        return bloque_or_check
    if bloque_or_check == BLOCK_DISCOVERY:
        return BLOCK_INTEGRITY
    check = get_check(bloque_or_check)
    if check:
        return str(check["bloque"])
    return None


def block_for(check_id: str | None) -> str | None:
    return help_block_for(check_id)


def threshold_for(check_id: str, config: dict[str, Any]) -> str:
    check = get_check(check_id)
    if check is None:
        return "No hay umbral documentado para este ID."
    return str(check["umbral_fn"](config))


def _matches(query: str, *parts: Any) -> bool:
    haystack = " ".join(str(part) for part in parts if part is not None).lower()
    return query in haystack


def filter_checks(query: str, config: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    needle = (query or "").strip().lower()
    if not needle:
        return [dict(item) for item in CHECKS]
    results: list[dict[str, Any]] = []
    for item in CHECKS:
        umbral = threshold_for(item["check_id"], config) if config else ""
        if _matches(
            needle,
            item["check_id"],
            item["nombre"],
            item["bloque"],
            item["que_valida"],
            item["por_que_rag"],
            item["accion"],
            umbral,
        ):
            results.append(dict(item))
    return results


def filter_glossary(query: str) -> list[dict[str, Any]]:
    needle = (query or "").strip().lower()
    if not needle:
        return [dict(item) for item in GLOSSARY]
    results: list[dict[str, Any]] = []
    for item in GLOSSARY:
        if _matches(needle, item["id"], item["nombre"], item["definicion"], *item["aliases"]):
            results.append(dict(item))
    return results
