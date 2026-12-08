"""Interfaz pública: sin llamadas de API, formularios de claves ni cargas de modelos."""

from __future__ import annotations

from datetime import timedelta

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from champions.config import ROOT, database_path
from champions.model import Bundle, predict, train
from champions.probability import score_matrix
from champions.providers import coverage_report
from champions.schema import LABELS, TARGETS, match_id
from champions.storage import Store

st.set_page_config(page_title="Champions Stats · Match intelligence", layout="wide")
st.markdown(
    """
<style>
.block-container {max-width: 1220px; padding-top: 2.6rem;}
h1 {font-weight: 760; letter-spacing: -1.7px;}
h2, h3 {letter-spacing: -.5px;}
[data-testid="stMetric"] {background: white; padding: 18px 20px; border: 1px solid #E1E7F2;
 border-radius: 14px;}
[data-testid="stSidebar"] {background: #EEF2FA;}
.eyebrow {color:#2848CF; font-size:12px; font-weight:700; letter-spacing:2px;}
.subtitle {color:#64718B; max-width:760px; font-size:17px; margin-bottom:24px;}
.footer {color:#78839B; font-size:12px; margin-top:40px; border-top:1px solid #DEE5F1;
 padding-top:18px;}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_resource(show_spinner="Preparando el modelo con históricos abiertos…")
def load_project(db_path: str, db_modified: float, model_modified: float):
    del db_modified, model_modified
    store = Store(db_path)
    matches = store.matches()
    if matches.empty:
        store.upsert(pd.read_csv(ROOT / "data" / "sample_champions.csv"))
        matches = store.matches()
    path = ROOT / "artifacts" / "model.joblib"
    bundle = Bundle.load(path) if path.exists() else train(matches, store)
    return store, matches, bundle


def predict_view(bundle, matches, fixture, store, simulation=False):
    try:
        result = predict(bundle, matches, fixture, store)
    except ValueError as error:
        st.info(str(error))
        return
    st.subheader(f"{fixture['home'].title()} · {fixture['away'].title()}")
    label = "Simulación de un cruce" if simulation else "Partido programado"
    date = pd.Timestamp(fixture["date"]).tz_convert("America/Santiago")
    st.caption(f"{label} · {date:%d/%m/%Y %H:%M} (Chile) · 90 minutos + descuentos")
    for warning in result["warnings"]:
        st.warning(warning)
    if "markets" not in result:
        st.info("No hay historial suficiente para calcular los mercados de goles.")
        return
    markets = result["markets"]
    cols = st.columns(3)
    for col, key, title in zip(
        cols, ["home", "draw", "away"], ["Gana local", "Empate", "Gana visitante"], strict=True
    ):
        col.metric(title, f"{markets[key]:.1%}")
    st.caption("Probabilidades estimadas del resultado a los 90 minutos. No equivalen a certeza.")
    left, right = st.columns([1.5, 1])
    with left:
        st.markdown("**Estadísticas estimadas**")
        records = []
        for target in TARGETS:
            item = result["targets"].get(target)
            if item:
                lo, hi = item["interval80"]["total"]
                records.append(
                    {
                        "Estadística": LABELS[target],
                        "Local": round(item["home"], 2),
                        "Visitante": round(item["away"], 2),
                        "Total": round(item["total"], 2),
                        "Intervalo total ≈80 %": f"{lo}–{hi}",
                    }
                )
        st.dataframe(pd.DataFrame(records), hide_index=True, width="stretch")
        st.caption(
            "Los valores son medias, por eso tienen decimales. Intervalos estimados con "
            "errores de validación; revisa su cobertura real en Evaluación."
        )
        if result["unavailable"]:
            st.info(
                "Pendientes de datos suficientes: "
                + ", ".join(LABELS[k].lower() for k in result["unavailable"])
            )
    with right:
        st.markdown("**Goles y marcadores**")
        st.metric("Más de 2,5 goles", f"{markets['over_2_5']:.1%}")
        st.metric("Ambos marcan", f"{markets['btts']:.1%}")
        st.dataframe(
            pd.DataFrame(
                [
                    {
                        "Marcador": f"{r['home']}–{r['away']}",
                        "Probabilidad": f"{r['probability']:.1%}",
                    }
                    for r in result["scorelines"]
                ]
            ),
            hide_index=True,
            width="stretch",
        )
    with st.expander("Distribución de marcadores"):
        goal = result["targets"]["goals"]
        matrix = score_matrix(goal["home"], goal["away"], bundle.rho)[:7, :7]
        h, a = np.indices(matrix.shape)
        data = pd.DataFrame(
            {"Local": h.ravel(), "Visitante": a.ravel(), "Probabilidad": matrix.ravel()}
        )
        st.altair_chart(
            alt.Chart(data)
            .mark_rect(cornerRadius=4)
            .encode(
                x=alt.X("Visitante:O"),
                y=alt.Y("Local:O", sort="descending"),
                color=alt.Color("Probabilidad:Q", scale=alt.Scale(scheme="blues")),
                tooltip=["Local", "Visitante", alt.Tooltip("Probabilidad:Q", format=".1%")],
            )
            .properties(height=300),
            width="stretch",
        )
        st.caption(
            "Se muestran marcadores de 0 a 6. Las probabilidades incluyen también la cola mayor."
        )
    context = store.context(
        fixture["id"], min(pd.Timestamp.now(tz="UTC"), pd.Timestamp(fixture["date"])).isoformat()
    )
    with st.expander("Contexto y trazabilidad"):
        st.write("Modelo:", bundle.report["model_id"])
        st.write("Último resultado cargado:", pd.Timestamp(bundle.report["last_result"]).date())
        prematch = context.get("prematch", {})
        values = prematch.get("data", {})
        if all(k in values for k in ["market_home", "market_draw", "market_away"]):
            st.write("Probabilidades implícitas de cuotas, normalizadas sin margen:")
            st.dataframe(
                pd.DataFrame(
                    {
                        "Resultado": ["Local", "Empate", "Visitante"],
                        "Probabilidad": [
                            values[k] for k in ["market_home", "market_draw", "market_away"]
                        ],
                    }
                ),
                hide_index=True,
                width="stretch",
            )
        if not values:
            st.caption("Sin snapshot previo de bajas/cuotas disponible para este cruce.")
        trained_context = bundle.report["targets"]["goals"].get("context_features", [])
        if not trained_context:
            st.caption(
                "El modelo de goles todavía no aprendió efectos de bajas/cuotas: faltan "
                "snapshots históricos previos suficientes. No aplica penalizaciones inventadas."
            )
    # Solo el pronóstico; nunca exportamos la base, snapshots remotos o variables de entorno.
    import json

    st.download_button(
        "Descargar pronóstico JSON",
        json.dumps(result, ensure_ascii=False, indent=2),
        file_name="pronostico_champions.json",
        mime="application/json",
    )


path = database_path()
model_path = ROOT / "artifacts" / "model.joblib"
try:
    store, matches, bundle = load_project(
        str(path),
        path.stat().st_mtime if path.exists() else 0,
        model_path.stat().st_mtime if model_path.exists() else 0,
    )
except (ValueError, OSError):
    st.error("No se pudo cargar el proyecto. Ejecuta python -m champions demo desde tu terminal.")
    st.stop()

finished = matches.loc[matches.status.eq("FINISHED")]
with st.sidebar:
    st.markdown("### CHAMPIONS / STATS")
    st.caption("Match intelligence · v0.1")
    st.divider()
    st.markdown("**Estado de los datos**")
    st.write(f"{len(finished):,} resultados cargados")
    st.write(f"{len(bundle.models)}/{len(TARGETS)} objetivos con modelo")
    st.caption("Último resultado: " + str(finished.date.max().date()))
    st.divider()
    st.caption(
        "Actualiza datos y entrena desde tu terminal privada. Esta interfaz no realiza "
        "consultas a las APIs ni administra credenciales."
    )

st.markdown(
    '<div class="eyebrow">CHAMPIONS LEAGUE · PREDICTIVE ANALYTICS</div>', unsafe_allow_html=True
)
st.title("El próximo partido, en probabilidades.")
st.markdown(
    '<div class="subtitle">Resultado, goles y estadísticas con historial verificable. '
    "Cada estimación muestra qué datos la respaldan.</div>",
    unsafe_allow_html=True,
)
if set(matches.source) == {"openfootball"}:
    st.info(
        "Estás viendo históricos abiertos. Configura las APIs y sincroniza para cargar próximos "
        "partidos y entrenar córners, tarjetas y remates."
    )
upcoming_tab, simulation_tab, evaluation_tab, data_tab = st.tabs(
    ["Próximos partidos", "Explorar un cruce", "Evaluación", "Datos y método"]
)

with upcoming_tab:
    upcoming = matches.loc[
        matches.competition.eq("CL")
        & matches.status.eq("SCHEDULED")
        & (matches.date > pd.Timestamp.now(tz="UTC"))
    ].sort_values("date")
    if upcoming.empty:
        st.subheader("Calendario pendiente de sincronizar")
        st.write(
            "Carga el calendario actual con las APIs para seleccionar un partido real. "
            "Mientras tanto puedes explorar una simulación con los equipos del histórico."
        )
    else:
        selected = st.selectbox(
            "Partido",
            upcoming.id,
            format_func=lambda mid: (
                lambda m: f"{m.date:%d/%m} · {m.home.title()} – {m.away.title()}"
            )(upcoming.loc[upcoming.id.eq(mid)].iloc[0]),
        )
        predict_view(
            bundle, matches, upcoming.loc[upcoming.id.eq(selected)].iloc[0].to_dict(), store
        )

with simulation_tab:
    st.subheader("Explorar un cruce")
    st.caption(
        "Simulación: este selector no afirma que exista un partido programado entre los equipos."
    )
    teams = sorted(set(finished.home) | set(finished.away))
    c1, c2, c3 = st.columns([1, 1, 1])
    home = c1.selectbox(
        "Local", teams, index=teams.index("real madrid") if "real madrid" in teams else 0
    )
    away_options = [t for t in teams if t != home]
    away = c2.selectbox(
        "Visitante",
        away_options,
        index=away_options.index("bayern munich") if "bayern munich" in away_options else 0,
    )
    first = max(
        pd.Timestamp.now(tz="UTC").date() + timedelta(days=1),
        finished.date.max().date() + timedelta(days=1),
    )
    date = c3.date_input(
        "Fecha de simulación", first, min_value=first, max_value=first + timedelta(days=90)
    )
    neutral = st.checkbox("Sede neutral")
    fixture = {
        "id": match_id("CL", str(date), home, away),
        "date": pd.Timestamp(date, tz="UTC") + pd.Timedelta(hours=20),
        "home": home,
        "away": away,
        "competition": "CL",
        "neutral": neutral,
    }
    predict_view(bundle, matches, fixture, store, simulation=True)

with evaluation_tab:
    st.subheader("Resultados fuera de muestra")
    r = bundle.report
    st.write(
        f"Validación desde {pd.Timestamp(r['validation_start']):%d/%m/%Y}. "
        f"Prueba final desde {pd.Timestamp(r['test_start']):%d/%m/%Y}."
    )
    goal = r["targets"]["goals"]
    result = goal["result_test"]
    cols = st.columns(3)
    cols[0].metric("Acierto 1X2 en prueba", f"{result['accuracy_1x2']:.1%}")
    cols[1].metric("Log loss 1X2", f"{result['log_loss_1x2']:.3f}")
    cols[2].metric("Partidos de prueba", result["n_matches"])
    st.caption(
        "1X2 = local/empate/visitante. Menor log loss y menor MAE son mejores. "
        "Estos resultados históricos no garantizan el rendimiento futuro."
    )
    rows = []
    for key, entry in r["targets"].items():
        if entry["active"]:
            rows.append(
                {
                    "Objetivo": LABELS[key],
                    "Modelo": entry["selected"],
                    "MAE total": round(entry["test"]["mae_total"], 3),
                    "MAE referencia": round(entry["baseline_test"]["mae_total"], 3),
                    "Cobertura intervalo ≈80 %": f"{entry['test']['interval80_total_coverage']:.1%}",
                    "Prueba (partidos)": entry["test_matches"],
                }
            )
        else:
            rows.append({"Objetivo": LABELS[key], "Modelo": "Pendiente de históricos"})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")
    with st.expander("Informe completo"):
        st.json(bundle.report)

with data_tab:
    st.subheader("Cobertura real")
    cov = coverage_report(matches)
    st.dataframe(
        pd.DataFrame(
            [
                {
                    "Estadística": LABELS[t],
                    "Local con dato": cov["observed_values"]["home_" + t],
                    "Visitante con dato": cov["observed_values"]["away_" + t],
                }
                for t in TARGETS
            ]
        ),
        hide_index=True,
        width="stretch",
    )
    st.markdown("**Cómo se evalúa**")
    st.write(
        "Los partidos se ordenan por fecha. El entrenamiento usa el primer 60 % de las "
        "fechas, la selección y calibración el siguiente 20 %, y la prueba el último 20 %. "
        "Los partidos de un mismo día comparten el historial del día anterior."
    )
    st.write(
        "Se comparan una referencia de medias móviles, regresión Poisson y gradient boosting. "
        "Cada estadística conserva el modelo con menor desviación Poisson en validación."
    )
    st.write(
        "Las tarjetas amarillas y rojas se modelan por separado. Las prórrogas y penales "
        "no forman parte del resultado 1X2; estadísticas ambiguas de 120 minutos se excluyen."
    )
    st.caption(
        "Datos abiertos: OpenFootball (CC0). Integraciones privadas: SoccersAPI y "
        "football-data.org. Proyecto independiente, sin afiliación con UEFA."
    )

st.markdown(
    '<div class="footer">CHAMPIONS STATS · Estimaciones estadísticas, no resultados '
    "garantizados. La calidad depende de la cobertura y actualidad de los datos.</div>",
    unsafe_allow_html=True,
)
