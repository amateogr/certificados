# certfolio

Sitio web de certificados **100 % automático**: subes un PDF/imagen o pegas un enlace, y una IA extrae
título, institución, fechas, área y habilidades; el sitio se redespliega solo. Sin servidor propio, sin costes.

```
 inbox/*.pdf|png|jpg  ─┐                                   ┌─ data/certificates/<id>.json
 issue con enlace https ┴─► GitHub Actions ─► extracción ──┤─ data/thumbs/<id>.webp
                          (pipeline.yml)      con IA        └─ data/originals/<id>.pdf
                                 │
                                 └─► python -m certfolio build ─► public/ ─► GitHub Pages
```

## Puesta en marcha (≈10 min)

| # | Paso |
|---|------|
| 1 | Crea un repo en GitHub (público para Pages gratis) y sube el contenido de esta carpeta a `main`. |
| 2 | *Settings → Pages → Source:* **GitHub Actions**. |
| 3 | *Settings → Actions → General → Workflow permissions:* **Read and write**. |
| 4 | Edita `config.json` (título, nombre, enlaces). Lista de dominios permitidos para enlaces en `url_allowlist`. |
| 5 | Sube un certificado a `inbox/` (web de GitHub: *Add file → Upload files*) **o** abre un issue con la plantilla "Añadir certificado". |
| 6 | Espera 2–4 min. El sitio queda en `https://<usuario>.github.io/<repo>/`. |

La IA por defecto es **GitHub Models** con el `GITHUB_TOKEN` del propio workflow: no necesitas crear claves.
Alternativa: Gemini (`CERTFOLIO_PROVIDER=gemini` + secret `GEMINI_API_KEY`, y añadir esa variable al job).

## Qué extrae

`título · institución · fecha de emisión · vencimiento · área (13 categorías) · tipo (certificado, curso, especialización, certificado profesional, insignia, reconocimiento) · habilidades · ID de credencial ·
URL de verificación · idioma · resumen` + una **confianza por campo**.

* Si algún campo clave tiene confianza < `min_confidence` (0.7), falta, o no aparece en el texto fuente, el registro
  se guarda como `needs-review` y **no se publica**. Revisa `data/certificates/<id>.json`, corrígelo y ejecuta
  `python -m certfolio approve <id>` (o edita `"status": "ok"`).
* Lo que no está en el documento queda `null`: nunca se inventa.
* Los duplicados se detectan por hash del archivo (o de la URL).
* Si el ID de credencial del archivo coincide con un registro existente (≥ 6 caracteres), el archivo se **adjunta** a ese registro (miniatura + original) en vez de crear uno nuevo; ver `inbox/README.md`.

## Importar tu CV (cursos, especializaciones, anexos, reconocimientos)

```bash
python scripts/import_cv.py CV_ES.md CV_ES.pdf     # idempotente; mismo camino de validación que el resto
```

* Tablas del CV → un registro por fila. Los cursos `↳` quedan dentro de su especialización/certificado profesional (`parents`); un curso compartido por dos programas tiene ambos padres.
* Anexos del PDF (páginas 8–20) → un registro por anexo con miniatura y original. "Olimpiadas y Reconocimientos" → registros de tipo reconocimiento/curso.
* Sin red ni LLM: título, institución y fecha salen **textualmente del CV**; el área y las habilidades de las filas con URL se **derivan del título** (confianza 0.5). No se visitaron las URLs de Coursera/HackerRank/Credly: esas filas no tienen miniatura ni verificación independiente; "Verificar credencial" apunta al enlace de tu CV.
* El taller "Ciencia Viva" no indica institución en el CV: queda sin emisor (publicado a propósito); complétalo en `data/certificates/<id>.json`.
* En el sitio los cursos de especializaciones se ocultan por defecto (casilla "Mostrar cursos dentro de especializaciones"); búsqueda y filtros sí los incluyen.

## Comandos locales

```bash
pip install -r requirements-dev.txt && python -m pytest && npm test   # 169 tests Python + 15 JS
python scripts/make_demo.py && python -m http.server -d dist-demo      # demo con datos FICTICIOS
python -m certfolio list | validate | approve <id>
GITHUB_TOKEN=... python -m certfolio ingest-url https://www.credly.com/badges/...
```

## Seguridad (resumen; detalle en `docs/DESIGN.md`)

| Amenaza | Mitigación |
|---|---|
| Prompt injection en el PDF/página | Contenido delimitado como no confiable; salida solo JSON validado por esquema; heurística de inyección fuerza revisión; los campos `status`/`id` nunca vienen del modelo |
| Alucinaciones | `title`/`issuer`/`verification_url` deben aparecer en el texto fuente o se marcan/anulan |
| SSRF vía enlace | https + puerto 443 + allowlist de dominios + sin IP literales + todas las IPs resueltas públicas + conexión fijada a la IP validada + redirecciones revalidadas + límite de tamaño/tipo |
| XSS | El front solo usa `textContent`; CSP estricta (`script-src 'self'`, sin inline); rutas de imagen validadas por regex |
| Archivos maliciosos | Extensión = magic bytes, límite 10 MB, PDFs cifrados rechazados, imágenes re-codificadas (sin EXIF) y límite de píxeles |
| Abuso de issues | Solo `author_association == OWNER` dispara ingesta; el cuerpo del issue va por variable de entorno (sin inyección en shell) |
| Secretos | Ninguno en el repo; solo el `GITHUB_TOKEN` efímero con permisos mínimos por job |

## Privacidad y límites

* **Repo público = tus archivos originales son públicos** (`data/originals/`). Los certificados pueden contener datos
  personales. Usa un repo privado + Cloudflare Pages si no quieres eso, o sube solo enlaces. El sitio **no** publica los
  originales salvo `"publish_originals": true`.
* Los límites de cuota de GitHub Models / Gemini / Actions / Pages **no están verificados aquí** y cambian: revísalos
  en la documentación oficial. Con un uso personal (decenas de certificados) deberían bastar holgadamente [no verificado].
* Los nombres/IDs de modelo (`openai/gpt-4.1-mini`, `gemini-2.5-flash`) y los endpoints se escribieron sin acceso a la red
  de producción: si el primer run falla con HTTP 4xx, ajusta `config.json → llm.model` según el catálogo vigente.
* Escaneos sin texto (PDF imagen) y fotos dependen del modelo de visión; por eso la revisión humana es la red de seguridad.
* Hardening recomendado: fija las `uses:` de las Actions por SHA de commit y activa Dependabot.

## Cloudflare Pages (alternativa)

Conecta el repo, *build command* `pip install -r requirements.txt && python -m certfolio build --out public`,
*output* `public`. `site/_headers` ya incluye cabeceras de seguridad. Con repo privado, las originales no se exponen.


## Si los archivos acaban en `inbox/failed/`

1. Abre el `.error.txt` de al lado: ahora indica el estado HTTP, el tipo de contenido y un fragmento de lo que respondió el servidor.
2. Reintento: mueve el archivo de `inbox/failed/` a `inbox/`, borra su `.error.txt` y haz push (prueba primero con UNO).
3. Alternativa a GitHub Models: crea una clave gratuita en https://aistudio.google.com/apikey, guárdala como secreto
   `GEMINI_API_KEY` (*Settings → Secrets and variables → Actions*) y pon `"provider": "gemini"` en `config.json → llm`.

* Límites de la capa gratuita: `llm.min_interval_seconds` (7 s por defecto) espacia las llamadas y un 429 espera 5/20/60 s antes de rendirse.
  Sube lotes de ~25 archivos; lo que no entre en el run se queda en `inbox/` y se procesa en el siguiente.
* Si el run falla en segundos con `GEMINI_API_KEY is not set`, el secreto no existe o no es de tipo *Repository secret* con ese nombre exacto.

## Especializaciones y cursos (`data/curation.json`)

Un archivo nuevo no trae información de a qué especialización pertenece. Se declara a mano en `data/curation.json`
(no lo toca ningún zip ni el pipeline; se aplica solo al construir el sitio, sin modificar los registros):

```json
{"programs":[{"title":"AI For Business","kind":"specialization","issuer":"Wharton Online","publish":true,
  "courses":["AI Fundamentals for Non-Data Scientists","AI Strategy and Governance"]}],
 "approve":["3f40efb6ce53"]}
```

- `programs[].ref|id|title`: la especialización (id de 12 hex, título exacto sin distinguir mayúsculas/acentos, o credential_id).
- `kind`: `specialization` o `professional-certificate`. `issuer` solo rellena si falta. `publish: true` la publica aunque esté en revisión.
- `courses`: ids, títulos o credential_id de los cursos que incluye. Si un curso no se encuentra, `validate`/`build` avisan por stderr (no falla).
- `approve`: ids en `needs-review` que quieres publicar (p. ej. PDFs escaneados, sin capa de texto, que no pasan la verificación).
- Un JSON inválido sí hace fallar `validate` y `build`.

## Duplicados ya guardados

`python scripts/dedupe_existing.py` (simulación) y `python scripts/dedupe_existing.py --apply`: fusiona el registro de archivo
con el de URL (conserva id, `kind` y `parents` del de URL). Desde ahora el pipeline también fusiona solo, tolerando errores de OCR
en el ID de credencial (O/0) o, si no hay ID, por mismo título + emisor.

## Idiomas

La interfaz está en es/en/pt/fr: se detecta con `navigator.languages`, se cambia en el selector (se guarda en `?lang=` y localStorage)
y `<html lang>` se actualiza para que el traductor del navegador funcione sobre el contenido de cada certificado.

## Habilidades oficiales de Coursera / edX

Para registros cuyo `verification_url` es de Coursera o edX, las habilidades salen de la página ("Skills you will gain" y
"Tools you'll learn"), no de la imagen. Prioridad: **manual > web > imagen** (las de imagen se guardan en `skills_image` y solo se muestran si no hay oficiales).

- **Automático al ingerir:** cada registro nuevo de Coursera/edX intenta leer su página (pausa `enrich_pause_seconds`, 3 s). Si falla, queda lo de la imagen.
- **Solo los pendientes:** `python -m certfolio enrich-skills --apply --pending` (omite los que ya tienen habilidades oficiales).
- **Reprocesar todo lo existente:** *Actions → enrich-skills → Run workflow* (hace commit y lanza el deploy). Local: `python -m certfolio enrich-skills` (simulación) y `--apply`; `--only ID`, `--debug-dir DIR` (guarda el HTML descargado), `--report r.json`.
- **Manual (si la web falla o bloquea):** crea `data/skills_paste.txt` con bloques `## <título | ID de credencial | id>` y, debajo, el texto copiado de la página (ver `docs/skills_paste.example.txt`). Gana sobre la web; luego ejecuta `enrich-skills --apply` (local) o el workflow.
- **Duplicados/idiomas:** `certfolio/skill_aliases.json` unifica es/en, siglas, mayúsculas y guiones al construir el sitio. Añade los tuyos en `data/skill_aliases.json` (`{"alias": "Nombre canónico"}`; el tuyo manda).
- **Límites:** solo páginas públicas por https de Coursera/edX; sin login ni evasión de bloqueos (403/429 se reportan y no se reintentan). El soporte de edX es de mejor esfuerzo.

**Regla importante:** en registros de Coursera/edX solo se publican habilidades oficiales (`skills_source` = web/manual). Las deducidas por el modelo desde la imagen
no se muestran (siguen guardadas en el registro). Hasta que corra `enrich-skills` con éxito, esas tarjetas salen sin habilidades.

**Especializaciones sin lista propia:** si la página de verificación de una especialización no trae "Skills you will gain", se muestra la unión (sin repetidos, más frecuentes primero) de las habilidades **oficiales** de sus cursos (`skills_source: web-courses`). Si luego la página sí la trae, esa reemplaza a la derivada.
`--debug-dir DIR` guarda además `DIR/diagnostico.txt` (resumen corto de las páginas sin habilidades) para reportar fallos sin subir el HTML completo.
URLs cortadas por el PDF se reconstruyen con el ID de credencial.
