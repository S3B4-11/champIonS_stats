# Comparación experimental de acierto 1X2

Este estudio no se importa desde la aplicación y no sustituye el modelo guardado. No consulta APIs. Se ejecuta con estadísticas locales y guarda el informe en `reports/local/`.

## Resultado disponible: solo OpenFootball

Se compararon variantes sobre los **1.247 partidos** de la muestra abierta incluida. La prueba final común comprende **279 partidos**, desde el 11/12/2024. Estos datos no son los 2.956 partidos de la instalación del propietario, y estos porcentajes no reemplazan su 52,8 % observado.

| Variante | Acierto final 1X2 | Log loss final | Ventanas anteriores ganadas al actual |
|---|---:|---:|---:|
| Método actual | 55,20 % (154/279) | 0,94284 | Referencia |
| Añadir cara a cara | 54,84 % (153/279) | 0,94562 | 0/3 |
| Mayor peso a resultados recientes | 54,84 % (153/279) | 0,94327 | 1/3 |
| Clasificador directo 1X2 | 59,14 % (165/279) | 0,95379 | 2/3 |
| Mezcla 50 % actual + 50 % clasificador | 57,71 % (161/279) | 0,94158 | 2/3 |

Menor log loss es mejor. El clasificador acertó más resultados finales, pero empeoró la calidad probabilística medida por log loss. La mezcla es una candidata para seguir comprobando: el intervalo de la mejora en las tres ventanas anteriores incluye cero, aproximadamente **−0,71 a +3,12 puntos porcentuales**. Ninguna variante supera todos los criterios exploratorios. **No se activó ninguna.** El cara a cara ensayado no mejoró el acierto final; no hay evidencia para incorporarlo en producción.

Los resultados completos están en [results/openfootball_comparison.json](results/openfootball_comparison.json), junto con el hash del CSV. Solo se publican agregados de la muestra abierta. No se suben datos de cuentas de API.

## Qué se comparó

- Mismos tres modelos de goles y selección por desviación Poisson en validación que el código actual; corrección de marcadores bajos ajustada en validación.
- Cara a cara: hasta cinco encuentros previos entre los equipos en los últimos tres años, goles a favor/en contra, puntos, número de encuentros y antigüedad. Peso temporal con semivida de un año. No utiliza resultados del día pronosticado. Es una variante concreta; no prueba que todos los enfoques cara a cara sean inútiles.
- Recencia: semivida de un año para el peso de entrenamiento, frente a dos años del método actual.
- Clasificador 1X2: regresión logística sobre las variables previas de ambos equipos; regularización elegida por log loss de validación entre dos valores fijados. Mezcla con peso fijo 50/50, sin optimizarlo en prueba.

Las tres pruebas temporales consecutivas usan los tramos 50–60 %, 60–70 % y 70–80 % de fechas de Champions. Sus entrenamientos terminan respectivamente al 40 %, 50 % y 60 %. Se reserva el tramo 80–100 % para una comparación final con entrenamiento 0–60 % y validación 60–80 %. Las variables móviles pueden actualizarse con resultados anteriores ya conocidos durante una ventana; los parámetros no se reajustan con sus resultados de prueba.

El intervalo de la diferencia de aciertos usa bootstrap pareado por día UTC, con semilla 42 y 2.000 réplicas; conserva juntos los partidos de ese día. Es una aproximación que no elimina toda dependencia entre fechas ni corrige la comparación de varias alternativas. Los criterios exploratorios exigen ganar al menos dos ventanas anteriores, límite inferior positivo para su diferencia conjunta, mayor acierto final y log loss final no peor. No constituyen una garantía de mejora futura ni una prueba confirmatoria independiente: las comparaciones son retrospectivas.

El estudio se limita a 1X2 a partir de goles. No demuestra mejoras de córners, tarjetas o remates. No reconstruye bajas/cuotas que no están presentes como snapshots previos en el CSV.

## Reproducir

Desde la raíz del proyecto, con las dependencias instaladas:

```bash
python research/compare_accuracy.py --data data/sample_champions.csv
```

Para una exportación local del propietario, que debe permanecer fuera de Git:

```bash
python research/compare_accuracy.py --data reports/local/datos_para_evaluar.csv
```

El resultado se guarda en `reports/local/accuracy_study.json`. No reutilizar el informe público para anunciar la precisión de otro conjunto, ni elegir cambios de producción solo por el mejor porcentaje de esta comparación. Una eventual activación requiere estudiar los datos reales y confirmar con fechas posteriores.
