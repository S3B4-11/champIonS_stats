# Protocolo de evaluación

## Objetivos separados

Se aprende la media de cada conteo por equipo: goles, córners, amarillas, rojas, remates y remates al arco. La selección no es un clasificador que memoriza el resultado del partido completo. Los modelos candidatos son una referencia móvil, regresión Poisson regularizada y gradient boosting con pérdida Poisson. No se exige que gane el algoritmo más complejo.

Se necesitan al menos 120 partidos completos para entrenamiento y 20 en validación y prueba por objetivo. Se admiten resultados de ligas domésticas para entrenamiento; selección y prueba se miden en Champions. La cantidad de equipos/partidos y el alcance temporal del conjunto de prueba importan tanto como el porcentaje de acierto.

## Separación temporal

Las fechas únicas de Champions se dividen 60/20/20, no se barajan al azar. Se mantienen juntos local y visitante. Para cada día se crean primero las variables de todos los partidos y después se incorporan sus resultados. El historial de días anteriores de validación/prueba puede alimentar la forma del día siguiente: es evaluación secuencial con resultados ya conocidos, no pronóstico de toda la temporada desde el primer día.

Los parámetros se ajustan solo en entrenamiento. El modelo se selecciona por desviación Poisson de validación. La correlación Dixon–Coles y los intervalos se ajustan en validación; el conjunto de prueba no participa en esas decisiones. Selección y calibración comparten validación, lo que puede optimizar de más ese bloque; por eso se reporta por separado la prueba final.

El artefacto conserva esos parámetros sin reajustarlos con la prueba. Así las métricas corresponden al protocolo del modelo entregado. Una futura versión puede evaluar múltiples ventanas temporales y reajustar un modelo de producción, manteniendo ese informe separado.

## Variables

Forma suavizada en las últimas 5/10 observaciones, Elo de resultados previos, localía, sede neutral, cantidad de partidos conocidos y días desde la última observación. La contracción hacia la media histórica reduce extremos de muestras pequeñas. La media de las características se calcula solo con partidos anteriores. La imputación y el escalado se aprenden solo en entrenamiento.

Elo comienza con un prior común. Si se añaden muchas ligas sin suficientes cruces internacionales, las escalas entre ligas pueden estar mal identificadas. La versión inicial no modela transferencias, alineación esperada, calidad individual de bajas, cambios de entrenador, árbitro ni ventaja agregada de la eliminatoria como variables específicas.

Bajas/cuotas requieren snapshots realmente previos. Se exige historial mínimo por variable; una baja no reduce automáticamente la probabilidad por un porcentaje arbitrario. Su aportación debe medirse al acumular datos.

## Distribución de goles

Se calculan probabilidades de marcadores con dos medias Poisson y corrección Dixon–Coles en 0–0, 0–1, 1–0 y 1–1. Se acota la corrección para conservar probabilidades no negativas. La matriz incluye una cola adaptativa, se normaliza y de ella se derivan todos los mercados de goles para mantener coherencia.

La fórmula es un supuesto, no demuestra que los goles reales sean exactamente Poisson. Las dependencias de partido y colas pueden estar mal ajustadas. Referencia primaria: Dixon y Coles (1997), [DOI 10.1111/1467-9876.00065](https://doi.org/10.1111/1467-9876.00065).

## Métricas

| Métrica | Interpretación |
|---|---|
| Acierto 1X2 | Porcentaje en que el resultado de mayor probabilidad coincide con el observado |
| Log loss 1X2 | Penaliza probabilidades equivocadas, especialmente el exceso de confianza; menor es mejor |
| Brier 1X2 (suma de clases) | Error cuadrático de probabilidades, rango 0–2; menor es mejor |
| MAE por equipo / total | Error absoluto medio en unidades de la estadística |
| Desviación Poisson | Criterio para comparar medias de conteo; no certifica la distribución |
| Cobertura de intervalo | Fracción real de totales que cayeron dentro del intervalo nominal |

Los intervalos usan el cuantil conservador del error absoluto en validación, separados para local, visitante y total. El intervalo del total se calibra sobre errores del total, no sumando extremos de intervalos marginales. El redondeo entero puede aumentar la cobertura. La dependencia temporal rompe las garantías de un conformal intercambiable: aquí se presentan como aproximados y se mide su cobertura de prueba.

No se reporta un porcentaje global que mezcle goles, córners, tarjetas y remates. Tampoco se interpreta buen resultado histórico como rentabilidad o acierto garantizado en los siguientes partidos.

## Reproducibilidad y límites

Semilla fija para pruebas y boosting, fechas del protocolo en el informe, hash del conjunto de características, SQLite local y procedencia de datos. Las dependencias tienen rangos acotados; `requirements-tested.txt` registra las versiones directas utilizadas en la revisión de esta entrega. Cambiar datos, aliases o versiones puede cambiar métricas.

Las pruebas sintéticas verifican código y seguridad; nunca se presentan como evidencia de precisión deportiva. El informe de muestra usa únicamente resultados reales abiertos y declara su cobertura. Falta una prueba autenticada de las cuentas del propietario y una evaluación de estadísticas avanzadas con sus datos reales.
