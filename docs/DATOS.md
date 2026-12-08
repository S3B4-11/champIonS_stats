# Contrato y calidad de datos

## Unidades y tiempo

Cada fila representa un partido. Los goles y el resultado 1X2 corresponden a **90 minutos más descuentos**, sin prórroga ni tanda de penales. Las estadísticas de juego deben usar el mismo período. Una media estimada de goles no es un xG observado calculado a partir de tiros.

`date` debe ser una fecha ISO con zona horaria, preferentemente UTC (`2026-12-09T20:00:00Z`). Si solo se conoce el día, se representa a medianoche UTC, se usa el historial del día anterior y no se afirma una hora real de inicio. OpenFootball no aporta aquí una zona de sus horarios; sus registros se importan solo por día.

## CSV de importación

Campos obligatorios:

| Campo | Descripción |
|---|---|
| `date` | Fecha/hora ISO |
| `competition` | `CL` para Champions; códigos estables para ligas |
| `home`, `away` | Nombres de equipos diferentes |
| `status` | `FINISHED`, `SCHEDULED`, `POSTPONED`, `CANCELLED` |
| `home_goals`, `away_goals` | Enteros ≥0 obligatorios para `FINISHED`; vacíos para futuros |

Estadísticas opcionales, con prefijo `home_` y `away_`:

| Sufijo | Unidad | Campo SoccersAPI |
|---|---|---|
| `corners` | Córners | `corners` |
| `yellow_cards` | Amarillas reportadas | `yellowcards` |
| `red_cards` | Rojas reportadas | `redcards` |
| `shots` | Remates totales | `shots_total` |
| `shots_on_target` | Remates al arco | `shots_on_target` |

No se agregan automáticamente `yellowredcards` a `redcards`: una doble amarilla y una roja directa pueden tener definiciones distintas según proveedor/mercado. La app no afirma replicar las reglas de liquidación de una casa de apuestas. Verifica las definiciones antes de hacer comparaciones entre fuentes.

Otros campos: `neutral` (`true`/`false`), `stage`, `season`, `source`, `external_id` y `observed_at`. Los campos ausentes permanecen vacíos; no significan cero. Remates al arco mayores que remates totales, conteos negativos y partidos duplicados se rechazan.

```csv
date,competition,home,away,status,home_goals,away_goals,home_corners,away_corners,neutral
2024-01-01T20:00:00Z,CL,Equipo A,Equipo B,FINISHED,2,1,6,4,false
```

El ejemplo es ilustrativo, no un partido real ni parte del entrenamiento incluido.

## Integración de fuentes

Identificador natural: competición + día UTC + equipo local canónico + equipo visitante canónico. Los aliases están en `champions/schema.py`. Se conserva además el ID de cada proveedor, para actualizar partidos aplazados sin duplicarlos. La prioridad por defecto es CSV del propietario > SoccersAPI > football-data.org > OpenFootball; un campo nulo no borra un valor anterior conocido.

**Límite:** la prioridad de la fila no es una auditoría por campo. Fechas que crucen el día UTC, nombres no contemplados y sedes neutrales no documentadas pueden requerir corrección explícita. Revisa duplicados al ampliar los aliases. El modelo no resuelve nombres similares por coincidencia aproximada.

## Prórroga y curación

- football-data.org: se usa `regularTime` cuando `duration` indica prórroga/penales. Si ese marcador no está, se excluye el partido en lugar de usar `fullTime` de 120 minutos.
- SoccersAPI: goles desde `ft_score`; en presencia de `et_score` o `ps_score` se excluyen las estadísticas agregadas, porque pueden incluir 120 minutos.
- OpenFootball: se extrae el marcador de 90 minutos explícito en `a.e.t. (90', descanso)`. Si es ambiguo se excluye y se registra en el informe.
- Corrección comprobada: Inter–Barcelona del 06/05/2025 aparece 4–3 en el TXT sin marca de prórroga. Para 90 minutos se corrige a 3–3, según el [informe UEFA](https://www.uefa.com/newsfiles/UCL/2025/2044859_FR.pdf). La regla solo aplica si la fuente conserva exactamente el dato erróneo.

El informe de descarga guarda URL, fecha de consulta, hash SHA-256 del texto, partidos declarados/interpretados y exclusiones. Esto permite detectar cambios; no certifica que todos los datos comunitarios sean correctos.

## Bajas, cuotas y datos desconocidos

Se guardan snapshots con `observed_at`. Solo se aceptan como variables los observados antes del inicio y dentro de las 48 horas previas. Bajas/cuotas consultadas después del partido no se reintroducen como si fueran información previa. Listas de bajas vacías se tratan como desconocidas porque también pueden indicar falta de cobertura.

Se guarda el número de bajas reportadas, no una penalización inventada por jugador. No se estima aún el impacto individual de un titular, posición, minutos o reemplazo. Las probabilidades de cuotas 1X2 se normalizan por bookmaker para remover el margen simple y luego se promedian; no equivalen a probabilidades verdaderas conocidas.

El modelo conserva esas variables solo cuando cuenta con 100 partidos de entrenamiento con datos previos. Hasta entonces se presentan como contexto; acumular snapshots desde hoy no permite reconstruir años de lesiones históricas fiables de inmediato.

## Alcance pendiente de datos reales

El paquete incluido permite medir goles. Córners, tarjetas y remates están implementados, pero se entrenan únicamente cuando tus fuentes devuelven datos suficientes. Descanso significa días desde el último partido **cargado**; sin todas las competiciones no es el descanso real. Los equipos con menos de tres partidos conocidos no reciben pronóstico; los de muestra reducida o datos con más de 45 días de antigüedad muestran una advertencia.
