# Calendario y estadísticas en Streamlit Cloud

El aviso «históricos abiertos» con 1.247 resultados y un objetivo entrenado corresponde al ejemplo. Configurar claves por sí solo no ejecutaba la sincronización. Ahora existe una actualización de servidor con activación privada.

1. Entra a <https://share.streamlit.io/> con la cuenta propietaria.
2. Abre **⋮ → Settings → Secrets** de tu app.
3. Conserva tus claves y añade las variables directamente, sin una sección `[secrets]`:

```toml
SOCCERS_API_KEY = "PEGA_TU_CLAVE_PRIVADA"
FOOTBALL_DATA_TOKEN = "PEGA_TU_TOKEN_PRIVADO"
SOCCERS_DAILY_BUDGET = "90"
CHAMPIONS_AUTO_SYNC = true
```

4. Pulsa **Save**. La app debe desplegar la rama `main` y `streamlit_app.py` de este repositorio.
5. Usa **Reboot app** una vez y abre la app. Espera a que termine «Preparando datos y modelo del servidor…»; la primera carga puede tardar varios minutos.

El servidor consulta cinco temporadas de Champions en SoccersAPI, las ocho ligas configuradas en el adaptador de football-data.org y contexto de hasta cinco próximos encuentros. Respeta los límites y pausas del adaptador existente. No cambia algoritmos ni activa experimentos cara a cara. Las métricas se recalculan según los datos recibidos; no se promete un número fijo de partidos ni seis objetivos si falta cobertura.

## Comprobar el resultado

En **Estado de los datos** se reflejan los resultados descargados. **Próximos partidos** muestra encuentros futuros que devuelvan los proveedores. **Evaluación** indica qué estadísticas tienen suficiente historial. Si aparece «no se leyeron claves válidas», revisa sus nombres y valores en Secrets sin compartirlos. Si SoccersAPI no tiene permiso, selecciona la competición masculina **539** en Leagues de tu cuenta.

Un proveedor rechazado no elimina datos recibidos del otro. Un fallo total se reintenta como máximo una vez por hora; tras recibir datos completos o parciales, la espera es de 12 horas. La caché del modelo se revisa cada hora de uso. La reserva transaccional en SQLite impide que visitas simultáneas inicien dos descargas en la misma base. No hay botones públicos para actualizar ni para acceder a claves.

## Cuota y almacenamiento

Esta opción consulta las APIs y comparte cuota con tu instalación de Windows. Cada instalación contabiliza solo sus propias llamadas; el proveedor determina la cuota real. El límite local no garantiza 90 llamadas globales entre varios computadores ni después de perder el disco.

La base, caché y modelos permanecen en el servidor y fuera de Git. Si Cloud pierde su disco, se vuelve a descargar y entrenar. Los snapshots previos que solo existían en ese disco no se recuperan. La comprobación necesita visitas: no hay tarea programada mientras la app está dormida. No reinicies repetidamente para intentar forzar descargas.

El uso local conserva su funcionamiento cuando la opción no está activada. Para desactivarla en la nube, cambia a `CHAMPIONS_AUTO_SYNC = false` y reinicia; los datos recibidos siguen disponibles mientras se conserve el disco.

Guía oficial de secretos privados: <https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management>.
