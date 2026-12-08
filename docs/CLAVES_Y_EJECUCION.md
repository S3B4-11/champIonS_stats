# Dónde colocar tus dos claves

## Si Windows dice que Git no se reconoce

El proyecto no se ha descargado. No continúes ejecutando los comandos de instalación en `C:\Users\Sebastian` ni en otra carpeta personal: allí no está `pyproject.toml`.

Descarga **Code → Download ZIP** desde el repositorio, usa **Extraer todo** y entra en la carpeta que contiene `README.md`. Ejecuta `CONFIGURAR_WINDOWS.bat` con doble clic. Este archivo cambia por sí mismo a la carpeta correcta y crea allí el entorno y `.env`.

Si ya escribiste tus claves en un `.env` creado por error en `C:\Users\Sebastian`, mueve ese archivo con el Explorador a la carpeta del proyecto extraído antes de ejecutar la configuración. El instalador conservará su contenido. No hace falta copiar ni mostrar las claves por terminal. Un `.venv` creado por error fuera del proyecto no se utiliza; no necesitas eliminarlo para continuar.

## 1. En tu computador

### Si aparece «No runtime installed that matches 3.12»

Tienes el lanzador/gestor de Python, pero no encuentra el intérprete 3.12. El configurador actualizado comprueba intérpretes 3.12, 3.13 y 3.11 ejecutando código real; no se basa solo en `--version`.

Si no tienes ninguna de esas versiones, en **Símbolo del sistema** ejecuta:

```bat
py install 3.12
```

Es el comando del Python Install Manager para instalar ese intérprete. Espera a que termine, cierra la ventana anterior del configurador y abre `CONFIGURAR_WINDOWS.bat` de nuevo. No necesitas desinstalar otra versión ni introducir claves para instalar Python. Referencia: [Python en Windows](https://docs.python.org/3.14/using/windows.html).

Si el configurador informa que un `.venv` existente es incompatible, renombra únicamente esa carpeta como `.venv_anterior` y vuelve a configurarlo. Conserva el archivo `.env`. El instalador no elimina entornos ni claves automáticamente.

Dentro de la carpeta descargada `champIonS_stats`, después de instalar las dependencias:

```powershell
.\.venv\Scripts\python.exe -m champions setup
notepad .env
```

Se crea **`.env` al lado de `streamlit_app.py` y `README.md`**. Es un archivo privado, no una carpeta. Reemplaza los dos valores y guarda:

```dotenv
SOCCERS_API_KEY="PEGA_TU_CLAVE_DE_SOCCERSAPI"
FOOTBALL_DATA_TOKEN="PEGA_TU_TOKEN_DE_FOOTBALL_DATA_ORG"
CHAMPIONS_DB=data/champions.sqlite
SOCCERS_DAILY_BUDGET=90
```

La primera corresponde a `api.soccersapi.com`. La segunda corresponde a `api.football-data.org`; no es una clave de API-Football/API-Sports, que es otro proveedor.

No escribas las claves como argumentos de PowerShell: quedarían en su historial. El editor privado evita eso. Tampoco las pongas en `.env.example`: esa plantilla sí está publicada.

Comprueba que los archivos privados se ignoran:

```powershell
git check-ignore .env .streamlit/secrets.toml
```

La salida debe mostrar ambos nombres. No hace falta mostrar su contenido. `setup` nunca sobrescribe un `.env` existente.

## 2. Probar las cuentas

### Revisar primero si el programa está leyendo las claves

Abre **`REVISAR_CLAVES.bat`** con doble clic. Esta revisión no consulta las APIs ni gasta cuota. Muestra la carpeta exacta, si existe `.env`, posibles nombres incorrectos como `.env.txt` y el estado de cada variable. No muestra valores, fragmentos ni longitudes de claves.

- `missing_value`: esa variable está ausente o vacía en la configuración que está leyendo el programa.
- `placeholder`: aún empieza con texto de ejemplo (`PEGA_`, `TU_CLAVE`, `AQUI_TU_`...). Reemplaza **todo** lo que está entre comillas, sin conservar el texto de ejemplo.
- `whitespace`: se pegaron espacios internos, saltos de línea o instrucciones junto a la clave.
- `listo: true`: ambas claves se leyeron localmente. Solo una consulta autenticada puede confirmar que el proveedor las acepta.

En el `.env` de la misma carpeta que `ACTUALIZAR_DATOS.bat`, guarda con **Ctrl+S**. El nombre debe ser exactamente `.env`, no `.env.example`, `.env.txt` ni `.env.env`. Se admiten UTF-8, UTF-8 con BOM y UTF-16 con BOM de Bloc de notas. Las claves se releen al consultar la configuración, sin conservar una copia anterior en las variables del proceso.

Después abre `ACTUALIZAR_DATOS.bat`. La actualización comprueba cada proveedor de forma independiente: si uno falla, conserva sus errores y continúa con los recursos disponibles del otro. Si ninguno entrega partidos, se detiene. El comando `audit` sigue siendo estricto y devuelve un error si falla cualquiera de las dos cuentas.

### Si SoccersAPI devuelve 403

Revisa [Leagues en tu cuenta](https://admin.soccersapi.com/leagues) y selecciona **UEFA Champions League masculina (539)**. Las tres competiciones del plan gratuito no se seleccionan automáticamente. Un 403 puede corresponder a competición, operación o datos adicionales; el programa distingue los mensajes documentados sin imprimir respuestas privadas.

Puedes comprobar el catálogo habilitado con `python -m champions soccers-access`. Esta consulta muestra solo plan y competiciones; fuerza una lectura nueva para reflejar los cambios que acabas de guardar en el panel.

Mientras se resuelve el acceso, abre `ACTUALIZAR_SOLO_FOOTBALL_DATA.bat`, o ejecuta `python -m champions sync --provider football-data` y luego `python -m champions train`. Ese modo actualiza resultados y calendario; no habilita por sí solo córners, tarjetas o remates sin sus históricos detallados.

```powershell
.\.venv\Scripts\python.exe -m champions audit
```

Este comando comprueba Champions en ambos proveedores y contabiliza los campos recibidos. No muestra claves, cabeceras ni respuestas remotas completas. El informe queda en `reports/local/api_audit.json`, excluido de Git. En football-data.org también incorpora los partidos consultados a SQLite.

En SoccersAPI selecciona la Champions masculina (catálogo público: ID 539) dentro de tus tres competiciones gratuitas. El programa pide las temporadas disponibles a tu propia cuenta; no supone IDs de temporadas a partir del año.

- Acceso rechazado: revisa que la clave esté activa y Champions habilitada en el panel.
- Cero datos en una estadística: el endpoint permitido no garantiza cobertura. Revisa temporadas adicionales; un vacío no se convierte en cero.
- Cuota agotada: espera la renovación del proveedor. No generes claves o cuentas para eludirla. La caché reduce consultas repetidas durante seis horas.
- `audit` con `ok: true` indica que se obtuvo el recurso, no certifica precisión ni completitud de cada campo.

## 3. Cargar, entrenar y abrir

```powershell
.\.venv\Scripts\python.exe -m champions openfootball --start 2017 --end 2025
.\.venv\Scripts\python.exe -m champions sync --provider both --context-matches 10
.\.venv\Scripts\python.exe -m champions coverage
.\.venv\Scripts\python.exe -m champions train
.\.venv\Scripts\python.exe -m streamlit run streamlit_app.py
```

La sincronización importa por defecto hasta cinco temporadas de SoccersAPI y la temporada actual de Champions y ligas nacionales gratuitas de football-data.org. Cada partido futuro consultado para bajas/cuotas consume dos llamadas adicionales; `--context-matches 10` añade hasta veinte. La cuenta y tus otras aplicaciones comparten la cuota real; el contador local no conoce otros consumos.

Si la API no devuelve históricos detallados, el modelo no puede aprender córners, tarjetas o remates: verifica `coverage`. Selecciona temporadas explícitas con `--season-ids ID1,ID2` si el catálogo de tu cuenta las ofrece. No compres un plan hasta revisar este informe.

## 4. Si publicas en Streamlit Community Cloud

Sin activación privada, la app usa la base y modelo del servidor o el ejemplo incluido. Tu base del computador no se copia al desplegar. No hay botón público para gastar tu cuota ni entrenar repetidamente.

Para activar la sincronización privada implementada, configura **App settings → Secrets** (o **Advanced settings → Secrets** al desplegar):

```toml
SOCCERS_API_KEY = "PEGA_TU_CLAVE_PRIVADA"
FOOTBALL_DATA_TOKEN = "PEGA_TU_TOKEN_PRIVADO"
SOCCERS_DAILY_BUDGET = "90"
CHAMPIONS_AUTO_SYNC = true
```

No subas `.streamlit/secrets.toml` al repositorio. Las variables de raíz en los secretos de Streamlit están disponibles en el servidor como variables de entorno. La guía oficial: <https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management>.

Guarda y usa **Reboot app** una vez. En el primer acceso, el servidor descarga los históricos/calendario permitidos y entrena. Se permite un intento cada 12 horas tras recibir datos y una hora tras un fallo total. La caché se comparte entre visitantes. Se comprueba al utilizar la app, no mediante un cron mientras está dormida. Consulta [STREAMLIT_CLOUD.md](STREAMLIT_CLOUD.md).

**Persistencia:** SQLite y los modelos ignorados no se publican al hacer `git push`. Si el hosting pierde su disco se reconstruyen desde las APIs con la opción activada, consumiendo cuota otra vez; los snapshots privados perdidos no se recuperan. La cuota real es compartida con tu computador y el contador local no conoce ese consumo. Evita reinicios repetidos. Nunca soluciones esto subiendo tu base o claves a GitHub.

## 5. Comprobación antes de subir cambios

```powershell
.\.venv\Scripts\python.exe scripts/check_secrets.py
git status --short
git diff --cached --stat
```

El proyecto excluye archivos privados conocidos y usa cabeceras HTTPS. Aun así, tu computador, cuenta GitHub y cuenta del hosting deben estar protegidos. Si expones una clave, revócala y genera otra en el panel correspondiente. Eliminar el archivo del último commit no elimina las versiones anteriores.
