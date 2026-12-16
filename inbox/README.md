# inbox/

Suelta aquí tus certificados (`.pdf`, `.png`, `.jpg`, `.webp`, máx. 10 MB) y haz commit a `main`
(desde la web de GitHub: *Add file → Upload files*).

En unos minutos el pipeline extrae los datos, los guarda en `data/`, borra el archivo de esta carpeta y
publica el sitio. Si un archivo no se puede procesar, pasa a `inbox/failed/` con un `.error.txt`.

## Si la credencial ya está en el sitio (importada desde el CV)

Sube el PDF/PNG igualmente: si el **ID de credencial** que lee la IA (p. ej. el código de verificación de Coursera
o el ID de HackerRank) coincide con un registro existente, el archivo **se adjunta a ese registro** (miniatura +
original) y conserva su especialización/curso padre. **El archivo manda sobre el CV/enlace**: título, institución,
fechas, área, habilidades y resumen se reemplazan por lo leído del archivo (solo si esa lectura es fiable; si no, se
conservan los datos previos y solo se adjunta el archivo). No se crea un duplicado. Subir el mismo archivo otra vez
tampoco duplica.

* Sin ID de credencial legible (o de menos de 6 caracteres) no se puede emparejar: se crearía un registro nuevo.
  En ese caso, borra el registro viejo en `data/certificates/<id>.json` o no subas ese archivo.
* **No vuelvas a subir los anexos 1–12** (Busuu, Santander, Anthropic, diploma de inglés): ya tienen miniatura.
* Lotes de ~20–30 archivos por commit: los límites de GitHub Models no están verificados.
