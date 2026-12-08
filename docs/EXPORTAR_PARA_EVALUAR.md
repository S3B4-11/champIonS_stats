# Exportar estadísticas para comprobar mejoras

Para saber si una variante mejora tu instalación se necesitan los mismos partidos y cortes temporales. Un resultado obtenido con la muestra de OpenFootball no demuestra una mejora sobre tu base ampliada con las APIs.

## Windows sin instalar nada adicional

1. Descarga el ZIP actualizado desde **Code → Download ZIP** y extráelo.
2. Copia **EXPORTAR_DATOS_EVALUACION.bat** y la carpeta **scripts** dentro de la carpeta que ya usas, junto a **ABRIR_APP.bat**. Acepta reemplazar los scripts si Windows lo pregunta. Conserva tus archivos privados y tu instalación actual.
3. Haz doble clic en **EXPORTAR_DATOS_EVALUACION.bat**.
4. Se crea **reports/local/datos_para_evaluar.csv**. Ese es el único archivo que necesitas compartir para este análisis; no compartas `.env`, la base SQLite completa ni la carpeta del proyecto.

La exportación no consulta APIs, no consume cuota y no entrena ni sustituye modelos. Necesita que la instalación y los datos existentes ya funcionen. El archivo queda excluido de Git por la regla `reports/local/`.

## Contenido del CSV

Se permite exclusivamente fecha, competición, equipos, estado, sede neutral, fase, temporada y las estadísticas numéricas de local/visitante: goles, córners, amarillas, rojas, remates y remates al arco. Los campos ausentes se conservan vacíos; no se rellenan estadísticas inventadas.

No se exportan configuración, claves, cabeceras, URL de peticiones, respuestas completas, caché, jugadores ni snapshots de bajas o cuotas. El script tampoco sube el archivo a ningún servicio. Si el modelo incorporaba snapshots históricos de contexto, este CSV por sí solo no permite reproducir esos efectos; el análisis debe señalar esa limitación.

## Cómo comparar sin inflar el acierto

- Usar las mismas fechas y partidos para el modelo actual y las variantes.
- Crear las variables usando solo partidos anteriores; ningún resultado del mismo día puede alimentar otro encuentro de ese día.
- Elegir parámetros con entrenamiento/validación y reservar fechas posteriores para la prueba.
- Revisar varios períodos, número de partidos, incertidumbre de la diferencia y calidad de las probabilidades, además del porcentaje de acierto.
- Para estadísticas de conteo, comparar errores en unidades y amplitud/cobertura de intervalos. Una cobertura alta por sí sola no demuestra precisión.
- Tratar las alternativas comparadas con resultados ya conocidos como experimentales y confirmar cualquier mejora con partidos posteriores.

Este paso prepara una comparación. No activa variables ni promete un porcentaje mayor.
