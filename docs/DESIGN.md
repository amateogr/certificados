# Diseño — certfolio

## Decisiones (tomadas por el implementador, con motivo)

| Decisión | Elección | Por qué | Alternativa |
|---|---|---|---|
| Hosting | GitHub Pages desplegado por Actions | Cero cuentas extra, gratis, integrado con el repo | Cloudflare Pages (carpeta `public/` portable; `site/_headers` incluido) |
| Backend | Ninguno; Python en CI | Sin servidor que mantener ni atacar | Workers + KV (más piezas) |
| Base de datos | JSON versionado en git | Auditable, diffs revisables, gratis | D1/Supabase (cuentas, cuotas) |
| IA | GitHub Models con `GITHUB_TOKEN` | Sin claves nuevas; visión incluida | Gemini free tier (`CERTFOLIO_PROVIDER=gemini`) |
| Front | HTML/CSS/JS sin build | Superficie mínima, CSP estricta posible | Framework (más dependencias) |
| Dependencias | `pypdf`, `Pillow` (+ `pdftoppm` del runner) | Mínimas y conocidas | OCR local (tesseract): más lento |

## Flujo

1. Disparadores: push a `main` (procesa `inbox/`), issue etiquetado `certificado` (solo OWNER), manual.
2. `sources.py` valida tipo por *magic bytes*, extrae texto (PDF) / re-codifica imagen / descarga HTML con `netguard`.
3. `llm.py` llama al proveedor; `parse_model_json` exige un objeto JSON.
4. `schema.normalize_record` **nunca confía en el modelo**: whitelist de claves, saneo de texto, fechas parciales ISO,
   categoría cerrada, URL https, grounding contra el texto fuente, confianza por campo, `status` decidido localmente.
5. `store.py` escribe JSON atómico + miniatura WebP; `build_index` publica solo `status == ok` y solo campos públicos.
6. El front consume `data/certificates.json`; filtros con estado en la URL (`#q=…&cat=…&c=<id>`).

## Modelo de amenazas

| Amenaza | Vector | Mitigación | Test |
|---|---|---|---|
| Prompt injection | Texto oculto en PDF/HTML | Delimitadores `<document>`, instrucción de no obedecer, JSON-only, heurística → `needs-review`, `status`/`id` ignorados del modelo | `test_extract`, `test_sanitize` |
| Alucinación | Modelo inventa título/URL | Grounding (título, emisor, URL) + confianza | `test_schema` |
| SSRF / rebinding | URL en issue | allowlist, IPs públicas, conexión fijada a IP validada, redirecciones revalidadas | `test_netguard` |
| XSS almacenado | Título con `<script>` en el certificado | Saneo en servidor + `textContent` + CSP | Playwright (sonda XSS) |
| Path traversal | `id` hostil | `^[0-9a-f]{12}$` en todo acceso; nombres de salida derivados del hash | `test_store` |
| Archivo malicioso | Polyglot / bomba de descompresión | Magic bytes, límites de tamaño y píxeles, re-codificación | `test_sources` |
| Inyección en CI | Cuerpo del issue | Pasado por `env`, nunca `${{ }}` en `run` | revisión de `pipeline.yml` |
| Abuso de cuota | Issues de terceros | Solo OWNER + etiqueta | `pipeline.yml` |
| Spoofing visual | Caracteres bidi/control | Eliminados en `clean_text` | `test_sanitize` |

## Riesgos abiertos

* Poppler (`pdftoppm`) procesa PDFs no confiables: corre en el runner efímero con timeout de 30 s.
* No se verificó la autenticidad real de las credenciales (solo se enlaza la URL de verificación).
* Un modelo que mienta de forma coherente con un documento falsificado no se detecta: el campo `verification_url` existe para eso.
* Fechas de cuota/limites de los proveedores: ver README.

## Importación del CV

* `kind` y `parents` los fija solo el llamador de confianza (`normalize_record(kind=, parents=)`); lo que diga el modelo se ignora.
* `cvimport.py` valida el markdown (https, fechas reales, sin hijos huérfanos); `cvenrich.py` deriva área/habilidades solo del título.
* Las filas con URL usan el texto de su fila del CV como fuente (base del *grounding*); no se hace ninguna petición de red.
