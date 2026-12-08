# Fuentes comprobadas y costos

Revisión documental y de páginas públicas: **08/12/2026**. Los planes pueden cambiar. Esta revisión no equivale a una prueba autenticada de las cuentas del propietario: ejecutar `python -m champions audit` después de configurar sus dos claves.

| Fuente | Oferta publicada | Uso en este proyecto |
|---|---|---|
| SoccersAPI | Free: 3 competiciones elegibles, 100 consultas/día, sin tarjeta; datasets Standard sujetos a cobertura | Estadísticas detalladas, calendario y contexto previo |
| football-data.org | Free: Champions y otras competiciones, 10 consultas/minuto, resultados/calendarios con retraso | Calendario y resultados de Champions y ligas nacionales |
| OpenFootball | Resultados y calendarios de dominio público, CC0 | Históricos incluidos y descargables, sin claves |
| The Odds API | 500 créditos/mes; cuotas actuales de Champions; históricos de cuotas de pago | Alternativa opcional, sin cliente implementado en esta versión |
| API-Football | Free: 100/día, temporadas Year−4 a Year−2; en 2026: 2022, 2023, 2024. Pro: USD16/mes, 7.500/día | Reserva de pago, sin cliente implementado |
| Sportmonks | Free danesa/escocesa; Starter desde EUR29/mes para 5 competiciones; determinados extras aparte | Reserva de pago, sin cliente implementado |

SoccersAPI mostró en su configurador **EUR20/mes para tres competiciones** (precio normal, antes de IVA), con promoción inicial aparte. No se contrata ningún servicio desde el programa.

## Documentación primaria

- [SoccersAPI: planes/precios](https://soccersapi.com/pricing)
- [SoccersAPI: permisos por plan](https://docs.soccersapi.com/guides/plans-and-data-access/)
- [SoccersAPI: cobertura](https://soccersapi.com/coverage) — Champions masculina ID 539; no confundir con Women o SRL/simulación.
- [SoccersAPI: partidos por temporada](https://docs.soccersapi.com/fixtures/season/)
- [SoccersAPI: estadísticas](https://docs.soccersapi.com/stats/match/)
- [SoccersAPI: bajas](https://docs.soccersapi.com/fixtures/match_sidelined/)
- [SoccersAPI: cuotas previas](https://docs.soccersapi.com/fixtures/match_odds/)
- [SoccersAPI: condiciones](https://soccersapi.com/terms)
- [football-data.org: planes](https://www.football-data.org/pricing)
- [football-data.org: cobertura](https://www.football-data.org/coverage)
- [football-data.org: recurso Match](https://docs.football-data.org/general/v4/match.html)
- [football-data.org: registro/condiciones](https://www.football-data.org/client/register)
- [OpenFootball: Champions](https://github.com/openfootball/champions-league)
- [OpenFootball: licencia](https://github.com/openfootball/champions-league/blob/master/LICENSE.md)
- [The Odds API: Champions](https://the-odds-api.com/sports/champions-league-odds.html)
- [The Odds API: planes](https://the-odds-api.com/)
- [API-Football: precios](https://www.api-football.com/pricing)
- [API-Football: temporadas gratuitas en 2026](https://www.api-football.com/news/post/how-to-get-all-data-from-a-league-with-api-football)
- [Sportmonks: planes y extras](https://www.sportmonks.com/football-api/)

## Uso y redistribución

El código es MIT; los datos tienen licencias independientes. Solo se incluye la muestra de resultados CC0 de OpenFootball. SQLite, caché, snapshots y respuestas autenticadas están excluidos del repositorio. Las condiciones de SoccersAPI contienen restricciones de uso público/redistribución y exigen atribución; una API accesible no concede automáticamente permiso para publicar su base completa. Hay que revisar el alcance autorizado antes de distribuir datos o modelos derivados públicamente. La app no ofrece descargar respuestas crudas de proveedores.

Football-data.co.uk es un servicio distinto de football-data.org. [Su página de datos](https://football-data.co.uk/data) declara que el uso gratuito no está destinado a productos de entrenamiento mediante bots/scrapers/IA. Por eso no se automatiza su descarga ni se usa como dataset de entrenamiento en esta entrega.
