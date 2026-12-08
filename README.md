# Champions Stats

Predicciones de UEFA Champions League con Python, SQLite y fuentes gratuitas. Interfaz en español, modelos por estadística y evaluación temporal reproducible.

**Qué calcula:** resultado local/empate/visitante a los 90 minutos, goles, ambos marcan, más/menos de 2,5 goles, córners, amarillas, rojas, remates y remates al arco. Un objetivo se habilita únicamente cuando existe suficiente historial completo para entrenarlo y probarlo.

**Estado de esta versión:** incluye históricos abiertos para probar goles sin claves. Las integraciones de SoccersAPI y football-data.org están implementadas y probadas con respuestas controladas; la cobertura real de tu cuenta debe verificarse con `audit`. Las estadísticas avanzadas requieren tus datos de API. No hay porcentajes de precisión inventados ni resultados garantizados.

## Instalar y ejecutar en Windows

### Opción sencilla sin instalar Git

1. En esta página de GitHub pulsa **Code → Download ZIP**.
2. En Windows pulsa **Extraer todo**. Entra en la carpeta extraída que contiene `README.md` y `pyproject.toml`; no ejecutes los archivos desde dentro del ZIP.
3. Abre `CONFIGURAR_WINDOWS.bat` con doble clic. Instala las dependencias, prepara el ejemplo abierto y abre el `.env` privado para colocar las claves. Necesitas Python 3.11–3.13; se recomienda 3.12.
4. Guarda las claves y ejecuta `ACTUALIZAR_DATOS.bat` para comprobar las APIs, descargar datos y entrenar.
5. Abre `ABRIR_APP.bat`. La aplicación se sirve solo en tu computador.

Los tres archivos se sitúan automáticamente en la carpeta del proyecto. Cada paso se detiene si falla, para evitar que comandos posteriores se ejecuten sobre una instalación incompleta.

### Instalación mediante terminal

Necesitas Git y Python 3.12. Abre PowerShell y ejecuta:

```powershell
git clone https://github.com/S3B4-11/champIonS_stats.git
cd champIonS_stats
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev]"
.\.venv\Scripts\python.exe -m champions setup
notepad .env
```

En **el archivo `.env` de la raíz**, reemplaza solo los valores vacíos:

```dotenv
SOCCERS_API_KEY="PEGA_AQUI_TU_CLAVE_DE_SOCCERSAPI"
FOOTBALL_DATA_TOKEN="PEGA_AQUI_TU_TOKEN_DE_FOOTBALL_DATA_ORG"
CHAMPIONS_DB=data/champions.sqlite
SOCCERS_DAILY_BUDGET=90
```

Guarda y cierra el editor. No edites `.env.example` para colocar claves reales. No pongas claves en archivos Python, README, capturas, issues, commits ni en esta conversación.

Si el programa dice que falta una clave aunque ya la pegaste, abre **`REVISAR_CLAVES.bat`**. Comprueba únicamente la lectura local, sin mostrar claves ni llamar a las APIs. Guarda el `.env` desde **Archivo → Guardar** y asegúrate de que está junto a `ACTUALIZAR_DATOS.bat`, con ese nombre exacto.

Comprueba los accesos, descarga históricos y actualiza los datos:

```powershell
.\.venv\Scripts\python.exe -m champions audit
.\.venv\Scripts\python.exe -m champions openfootball --start 2017 --end 2025
.\.venv\Scripts\python.exe -m champions sync --provider both --context-matches 10
.\.venv\Scripts\python.exe -m champions train
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

`audit` muestra únicamente estado y cobertura, nunca tus claves. Si el acceso a alguna competición es rechazado, ajusta tus selecciones en el panel del proveedor. Los datos avanzados dependen de las temporadas y campos que tu cuenta realmente devuelva. Los comandos `sync` y `audit` consumen cuota; consultar la app no consume API.

En SoccersAPI debes seleccionar explícitamente **UEFA Champions League masculina (539)** en [Leagues](https://admin.soccersapi.com/leagues). `sync --provider both` continúa con el proveedor disponible si el otro falla y muestra los errores sin ocultarlos. También puedes abrir `ACTUALIZAR_SOLO_FOOTBALL_DATA.bat` para actualizar solo calendario y resultados. Consulta `python -m champions soccers-access` para ver las competiciones habilitadas sin mostrar claves.

### Probar sin API

```powershell
.\.venv\Scripts\python.exe -m champions demo
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

Esta prueba usa resultados reales de OpenFootball incluidos bajo CC0. El calendario próximo y las estadísticas avanzadas permanecerán pendientes; los cruces manuales son simulaciones, no partidos confirmados.

### Linux / macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -e '.[dev]'
.venv/bin/python -m champions setup
# Edita .env con tu editor, sin pegar claves en comandos.
.venv/bin/python -m champions audit
.venv/bin/python -m champions sync --provider both --context-matches 10
.venv/bin/python -m champions train
.venv/bin/python -m streamlit run streamlit_app.py
```

## Cómo se protegen las claves

| Entorno | Dónde colocarlas | Qué publicar |
|---|---|---|
| Tu computador | `.env`, creado por `python -m champions setup` | Código y plantillas con valores vacíos |
| Servidor con terminal | Variables de entorno del proveedor de hosting | Ningún archivo con claves |
| Streamlit Community Cloud | App settings → Secrets; formato TOML de `.streamlit/secrets.example.toml` | Nunca `secrets.toml` |
| GitHub Actions (opcional) | Settings → Secrets and variables → Actions | Nombres de secretos en el workflow, nunca valores |

`.gitignore` excluye `.env`, `secrets.toml`, la base SQLite, la caché, snapshots y modelos locales. Las claves viajan en **cabeceras HTTPS**, no en URLs. No se imprimen errores remotos, cabeceras ni respuestas completas. La interfaz no ofrece controles públicos para sincronizar, entrenar, cargar archivos o ingresar claves. El servidor puede actualizarse con activación privada del propietario. El script de comprobación impide subir los archivos privados conocidos.

En Linux/macOS `setup` crea `.env` con permisos `600`. En Windows conserva el archivo dentro de tu usuario privado. Esto reduce exposición accidental; no protege frente a un equipo o cuenta ya comprometidos. Si una clave se publica, revócala en el proveedor y genera otra: borrar la línea del último commit no elimina el historial.

Consulta [docs/CLAVES_Y_EJECUCION.md](docs/CLAVES_Y_EJECUCION.md) para instrucciones detalladas, despliegue y actualización segura.

### Publicar con datos actuales en Streamlit Cloud

En **Settings → Secrets**, conserva tus dos claves y añade `CHAMPIONS_AUTO_SYNC = true` como variable de raíz. Guarda y reinicia la app desde **Reboot app**. El servidor sincroniza las APIs, entrena con los datos recibidos y comparte el resultado entre visitantes. No basta con guardar las claves sin activar este proceso. Ver [instrucciones de Streamlit Cloud](docs/STREAMLIT_CLOUD.md).

## Modelo y evaluación

Abre **Evaluación** para ver aciertos/fallos 1X2, comparación con referencia, errores por estadística y prueba partido por partido descargable. La probabilidad mostrada para un encuentro no es el porcentaje global de acierto. Ver [cómo medir el acierto](docs/COMO_MEDIR_ACIERTO.md). Tras actualizar el código, ejecuta `ENTRENAR_MODELO.bat` para generar el nuevo detalle usando tus datos existentes, sin consultar APIs.

Para comparar posibles mejoras con tus propios históricos, **`EXPORTAR_DATOS_EVALUACION.bat`** genera un CSV de estadísticas sin claves, caché ni respuestas de API. No consulta proveedores ni cambia el modelo. Ver [cómo exportar los datos para evaluar mejoras](docs/EXPORTAR_PARA_EVALUAR.md).

- Variables de forma con ventanas móviles, fuerza Elo, localía, sede neutral y días desde el último partido **conocido**. Se beneficia de resultados de ligas nacionales además de Champions.
- Se comparan medias móviles, regresión Poisson y `HistGradientBoostingRegressor` con pérdida Poisson. Cada objetivo elige su modelo con datos de validación.
- Partición cronológica por fechas de Champions: 60 % entrenamiento, 20 % validación, 20 % prueba. Ningún partido del mismo día alimenta las variables de otro ese día.
- Corrección Dixon–Coles de marcadores bajos ajustada en validación. Resultado 1X2, ambos marcan y totales se calculan desde la misma distribución conjunta.
- MAE por equipo y total, desviación Poisson, log loss, Brier y acierto 1X2. Se compara con una referencia; un modelo complejo no se considera mejor automáticamente.
- Intervalos empíricos de cobertura objetivo 80 %, calculados en validación y medidos en prueba. Son aproximaciones; en series temporales su cobertura puede cambiar.
- Bajas/cuotas solo se utilizan como variables tras reunir al menos 100 partidos de entrenamiento con snapshots observados antes del inicio. Hasta entonces se muestran como contexto cuando existen, sin ajustes arbitrarios.

Los parámetros del artefacto evaluado no se reajustan con el conjunto de prueba. Los resultados recientes sí actualizan las variables móviles para las predicciones siguientes. Esto mantiene trazabilidad entre el artefacto y sus métricas.

## Comandos útiles

```bash
python -m champions coverage
python -m champions sync --provider soccers --history-seasons 5 --context-matches 5
python -m champions sync --provider football-data --competitions CL,PL,PD,BL1,SA,FL1,PPL,DED
python -m champions import-csv ruta/al/archivo.csv
python -m champions train
python -m champions predict ID_INTERNO_DEL_PARTIDO
python -m pytest -q
python -m ruff check .
python scripts/check_secrets.py
```

Los informes se guardan en `reports/local/` y los pronósticos CLI se registran en SQLite con modelo y fecha. No se envían a servicios externos. Los nombres de equipos se normalizan mediante un catálogo explícito; revisa aliases antes de mezclar fuentes adicionales.

## Datos y costos

SoccersAPI publica un plan gratuito de 3 competiciones y 100 consultas/día; football-data.org incluye Champions y varias ligas en su plan gratuito con 10 consultas/minuto. OpenFootball aporta históricos abiertos. La caché local dura 6 horas para temporadas de API y el presupuesto predeterminado de SoccersAPI es 90/día, dejando margen. El contador es por instalación; si usas la misma clave en otras instalaciones o aplicaciones, también consumen su cuota real.

Ver [docs/FUENTES.md](docs/FUENTES.md) para alcance, precios revisados el 08/12/2026 y licencias; [docs/DATOS.md](docs/DATOS.md) para el contrato de datos y limitaciones; y [docs/METODOLOGIA.md](docs/METODOLOGIA.md) para la evaluación.

Proyecto independiente, sin afiliación con UEFA. El código usa licencia MIT. Las licencias de los datos son independientes y no se redistribuyen respuestas privadas de API.
