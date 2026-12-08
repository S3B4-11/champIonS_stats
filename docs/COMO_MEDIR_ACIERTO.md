# Cómo comprobar el acierto de tu modelo

Abre **Evaluación**. Los números corresponden al modelo guardado en tu instalación y a su conjunto de prueba, no a un porcentaje publicitario.

## Probabilidad de un partido y acierto del modelo

Si Barcelona tiene 66,2 % de probabilidad de ganar, es una estimación para ese cruce. No dice que el modelo acierte el 66,2 % de todos los partidos. Si el marcador 2–1 tiene 9,5 %, el modelo también contempla otros marcadores; acertar una victoria local no equivale a acertar ese marcador exacto.

El **acierto 1X2** toma el resultado con mayor probabilidad (local, empate o visitante) y cuenta cuántas veces coincide con lo ocurrido. La app muestra aciertos, fallos y tamaño de la prueba. El intervalo Wilson nominal 95 % ayuda a ver cuánto puede variar el porcentaje con una muestra finita; no elimina la dependencia temporal ni garantiza rendimiento futuro.

## Qué mirar en cada estadística

| Resultado | Qué revisar |
|---|---|
| Local / empate / visitante | Acierto 1X2, log loss y Brier; comparar con referencia |
| Más/menos de 2,5 goles | Acierto específico de ese umbral |
| Ambos marcan | Acierto específico de sí/no |
| Goles, córners, tarjetas y remates | MAE por equipo y total, intervalo y cobertura observada |

Por ejemplo, MAE total de córners = 2,1 significa que el total pronosticado se apartó en promedio 2,1 córners del real. No significa 79 % de acierto. Ese 2,1 es un ejemplo, no una cifra atribuida a tu modelo.

Un intervalo nominal 80 % muy amplio puede contener muchos resultados y aportar poca precisión. Mira también su amplitud y el MAE. Las rojas son raras: muchos partidos sin expulsiones pueden producir un porcentaje alto de ceros acertados sin detectar bien las expulsiones.

La columna **Cobertura intervalo ≈80 %** indica qué proporción de los totales reales de prueba quedó dentro de los intervalos calculados. Si muestra 99,4 %, significa que aproximadamente 99 de cada 100 totales reales quedaron dentro del rango; no significa 99,4 % de acierto del valor exacto ni de detección de una roja. Tampoco cuenta repeticiones de una simulación. Estos intervalos se evalúan contra partidos históricos terminados.

## Ver resultados reales frente a estimaciones

En **Comprobar partido por partido**, selecciona una estadística. La tabla muestra fecha, equipos, valor real, estimación y error. Para goles también muestra pronóstico 1X2, resultado observado y si acertó. Puedes descargar un CSV y el informe JSON completo sin exportar claves ni respuestas privadas de las APIs.

El gráfico de probabilidades agrupa partidos por confianza del favorito y la compara con su acierto observado. Un punto por debajo de la diagonal indica exceso de confianza en ese grupo. Revisa su número de partidos; no es una prueba definitiva de calibración.

## Generar el detalle después de actualizar el código

1. Cierra la app con Ctrl+C en su ventana de terminal.
2. Copia el contenido del ZIP actualizado dentro de la carpeta que ya utilizas y reemplaza los archivos de código. Conserva `.env`, `.venv`, `data/champions.sqlite`, `artifacts` y `reports/local`; no están incluidos en el ZIP.
3. Abre **ENTRENAR_MODELO.bat**. Usa los datos ya descargados y no consulta las APIs.
4. Abre **ABRIR_APP.bat** y entra en **Evaluación**.

Un modelo anterior sigue mostrando sus métricas agregadas, pero necesita un nuevo entrenamiento para guardar el detalle por partido. El 55,2 % de la muestra inicial de OpenFootball no describe automáticamente tu modelo posterior, entrenado con datos adicionales de las APIs.

## Alcance de la evidencia

La prueba histórica es una reconstrucción usando información de días anteriores; no es un registro de predicciones publicado antes de los encuentros. No se barajan partidos al azar: se separan fechas de entrenamiento, validación y prueba. Consulta las fechas y el número de partidos en la app.

Tener 6/6 objetivos entrenados significa que se pudieron ajustar seis modelos, no que todos sean igual de fiables. Compara cada uno con la referencia y evalúa nuevos partidos sin reajustar retrospectivamente las predicciones para hacerlas coincidir. Los JSON de futuros pronósticos pueden conservarse antes del inicio y compararse después con los resultados; este panel de evaluación histórica no sustituye esa comprobación prospectiva.

Si quieres comprobar variables nuevas o métodos alternativos con el mismo historial, usa la [exportación de estadísticas](EXPORTAR_PARA_EVALUAR.md). Añadir cara a cara, más variables o un modelo más complejo no garantiza una mejora: hay que compararlos con el actual en fechas posteriores a su entrenamiento.
