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

## Conteos y actualización periódica

Se añaden dos estudios aislados, ejecutables desde la raíz del repositorio:

```bash
python -m research.compare_counts --data reports/local/datos_para_evaluar.csv
python -m research.compare_refresh --data reports/local/datos_para_evaluar.csv
```

El primero compara, por objetivo, la selección actual con selección por MAE total de validación, referencia móvil, mayor recencia y cara a cara de la estadística. En las variables cara a cara se conservan hasta cinco encuentros previos y se excluyen encuentros con estadísticas incompletas para ambos equipos, sin sustituir valores ausentes por ceros. Las tres ventanas anteriores usan fechas con esa estadística disponibles antes de la prueba final (cortes de entrenamiento/validación/prueba 40/55/70 %, 55/70/85 % y 70/85/100 %). La prueba final conserva exactamente los cortes globales del modelo actual. No compara objetivos en muestras diferentes para favorecer una variante.

La actualización periódica ensaya una frecuencia fija trimestral UTC. Para cada trimestre se reservan las últimas veinte fechas anteriores conocidas de Champions para selección y calibración; el ajuste de parámetros termina antes de esas fechas. Pronostica el trimestre usando solo forma de días anteriores y sin reajustar parámetros con los resultados del mismo trimestre. Las ventanas de contraste son las anteriores; para 1X2 se conservan las del primer estudio.

Se reportan errores por equipo/total, desviación Poisson, cobertura y amplitud de intervalos; para goles también acierto 1X2 y log loss. El bootstrap conserva juntos los partidos del mismo día. Los conteos incorporan además un límite unilateral conservador de la reducción de MAE para la familia de 24 comparaciones (seis objetivos por cuatro alternativas). No elimina dependencia entre días ni convierte esta búsqueda retrospectiva en una confirmación prospectiva.

**Superar el filtro de reducción de MAE no autoriza una activación:** reducir el error medio de rojas puede empeorar la estimación de conteos raros. Hay que comprobar también desviación Poisson, amplitud de intervalos, tamaño práctico de la ventaja y rendimiento en períodos anteriores. Los scripts siempre dejan `activated=False`; ningún informe sustituye modelos de producción. No se activa una variante por un porcentaje final aislado.

Los datos e informes de una cuenta de API permanecen fuera de Git. El único resultado distribuido con este repositorio sigue siendo el de la muestra pública de OpenFootball; no extrapolarlo a otra instalación.
