# Habilidades oficiales de Coursera/edX (diseño corto)

## Intención
Las habilidades de las tarjetas de Coursera/edX salen hoy de analizar la imagen del certificado: incompletas y duplicadas
(298 habilidades distintas, muchas equivalentes: "Cybersecurity"/"Ciberseguridad"). Coursera ya publica "Skills you will gain"
y "Tools you'll learn". Objetivo: usar esa lista oficial, limpia y sin repetidas, y reprocesar los 146 registros Coursera existentes.

## Objetivos / no objetivos
- Objetivo: skills y tools oficiales por curso/especialización; dedupe y unificación es/en; reproceso de lo existente; fallo seguro.
- No objetivo: login, navegador headless, saltarse bloqueos, usar LLM para esto, traducir habilidades al español.
- Anti-objetivo: inventar o mezclar habilidades; que las del OCR/imagen contaminen las oficiales.

## Enfoques considerados
1. Solo automático (leer la página): rápido, pero depende de que la página sea legible sin JS y de que no bloquee; frágil.
2. Solo manual (pegar el texto): fiable, pero 146 copias a mano.
3. **Ambos con el mismo parser (elegido por el usuario, "por si alguno falla").**

## Diseño
- Detección por host de `verification_url`: coursera.org, edx.org / credentials.edx.org (edX = mejor esfuerzo; hoy 0 registros edX).
- **Automático** (`certfolio/webskills.py`): `safe_fetch` existente (anti-SSRF, UA `certfolio/1.0`), pausa ≥3 s, sin reintentos agresivos.
  Extrae texto de la página de verificación; si no trae las secciones, sigue al enlace del curso/especialización.
  Datos estructurados (JSON embebido) primero, texto visible como respaldo. 403/429/JS-only/sin secciones => no cambia nada y se informa.
- **Manual**: `data/skills_paste.txt`, bloques `## <título o ID de credencial>` + texto pegado de la página; mismo parser de texto
  (`Skills you will gain` / `Tools you'll learn`). Gana sobre el automático.
- Prioridad: manual > web > imagen. Las de imagen solo quedan si no hay nada oficial. Nuevo `skills_source` (manual|web|image) y campo `tools`.
- **Normalización** (build, sin tocar registros): `data/skill_aliases.json` con semilla incluida (es->en, siglas); comparación sin
  mayúsculas/acentos; nombre canónico = el de Coursera. Facetas y búsqueda usan el canónico.
- Comandos: `python -m certfolio enrich-skills` (simulación) y `--apply`, `--only ID`, `--debug-dir`. Workflow manual `enrich.yml`
  (Run workflow) que corre en Actions y hace commit; también se ejecuta al ingerir un registro Coursera/edX nuevo.
- UI: la fila "Habilidades" muestra las oficiales; nueva fila "Herramientas" en el diálogo; las herramientas también se buscan.
- Seguridad: texto pasa por `clean_text`, máximo de longitud y cantidad; solo https a hosts de la lista; nada se renderiza con innerHTML.

## Riesgos / a cargo del constructor
- No he podido ver el HTML real de Coursera desde el entorno de desarrollo; los tests usarán fixtures sintéticos y la primera
  ejecución real en Actions es la prueba. `--debug-dir` guarda lo descargado para ajustar el parser. La ruta manual es la red de seguridad.
- Los términos de uso de Coursera pueden restringir el acceso automatizado; por eso: baja frecuencia, solo páginas públicas, sin evasión.
