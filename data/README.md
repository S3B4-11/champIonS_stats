# Muestra de resultados reales

`sample_champions.csv`: 1.247 partidos de Champions, temporadas 2017/18–2025/26. Fuente: [OpenFootball](https://github.com/openfootball/champions-league), licencia CC0. Solo contiene resultados y metadatos abiertos; las columnas de estadísticas no disponibles están vacías.

`source_manifest.json` conserva las URLs, hashes de los textos y fecha de descarga. Se aplicó la corrección de 90 minutos documentada en `docs/DATOS.md` para Inter–Barcelona del 06/05/2025.

La muestra finaliza el 30/05/2026 y no representa un calendario actual de diciembre de 2026. No contiene lesiones, cuotas, córners, tarjetas ni remates inventados. Sirve para ejecutar la app y reproducir la evaluación inicial de goles.

Para actualizar, configura las claves fuera de Git, ejecuta `audit`, `sync` y `train`. No subas la base SQLite ni respuestas autenticadas a este directorio público.
