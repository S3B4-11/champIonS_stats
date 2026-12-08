"""Interfaz pública con actualización privada opcional en el servidor."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import timedelta
from html import escape

import altair as alt
import numpy as np
import pandas as pd
import streamlit as st

from champions.cloud import sync_cloud
from champions.config import ROOT, database_path
from champions.evaluation import reliability_table, wilson_interval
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
[data-testid="stAppViewContainer"] {background: #0C1423; color: #E7EDF6;}
[data-testid="stHeader"] {background: #0C1423;}
[data-testid="stMetric"] {background: #172338; padding: 18px 20px; border: 1px solid #2B3B55;
 border-radius: 14px;}
[data-testid="stSidebar"] {background: #111D30;}
.eyebrow {color:#62B8FF; font-size:12px; font-weight:700; letter-spacing:2px;}
.subtitle {color:#A4B4CC; max-width:760px; font-size:17px; margin-bottom:24px;}
.team-match {display:flex; align-items:center; gap:16px; padding:18px;
 background:#172338; border:1px solid #2B3B55; border-radius:16px; margin:16px 0;}
.team-badge {display:inline-flex; align-items:center; justify-content:center; min-width:48px;
 height:48px; padding:4px; border-radius:14px; background:#203C5C; color:#8ACFFF; font-weight:800;}
.team-name {font-size:21px; font-weight:750;}
.team-versus {color:#91A4BF; padding:0 10px;}
.footer {color:#A4B4CC; font-size:12px; margin-top:40px; border-top:1px solid #2B3B55;
 padding-top:18px;}
</style>
""",
    unsafe_allow_html=True,
)


@st.cache_resource(ttl=3600, show_spinner="Preparando datos y modelo del servidor…")
def load_project(db_path: str, db_modified: float, model_modified: float):
    del db_modified, model_modified
    store = Store(db_path)
    matches = store.matches()
    if matches.empty:
        store.upsert(pd.read_csv(ROOT / "data" / "sample_champions.csv"))
        matches = store.matches()
    cloud = sync_cloud(store)
    if cloud.get("attempted"):
        matches = store.matches()
    path = ROOT / "artifacts" / "model.joblib"
    if path.exists() and not cloud.get("attempted"):
        bundle = Bundle.load(path)
    else:
        bundle = train(matches, store)
        if cloud["state"] != "disabled":
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, temporary = tempfile.mkstemp(dir=path.parent, suffix=".joblib")
            os.close(fd)
            try:
                bundle.save(temporary)
                os.replace(temporary, path)
            finally:
                if os.path.exists(temporary):
                    os.unlink(temporary)
    return store, matches, bundle, cloud


def predict_view(bundle, matches, fixture, store, simulation=False):
    scope = "simulation" if simulation else "upcoming"
    widget_id = f"{scope}_{fixture['id']}"
    try:
        result = predict(bundle, matches, fixture, store)
    except ValueError as error:
        st.info(str(error))
        return
    home_name, away_name = fixture["home"].title(), fixture["away"].title()
    home_initials = "".join(w[0] for w in home_name.split()[:3])
    away_initials = "".join(w[0] for w in away_name.split()[:3])
    st.markdown(
        f'<div class="team-match"><span class="team-badge">{escape(home_initials)}</span>'
        f'<span class="team-name">{escape(home_name)}</span><span class="team-versus">vs</span>'
        f'<span class="team-badge">{escape(away_initials)}</span>'
        f'<span class="team-name">{escape(away_name)}</span></div>',
        unsafe_allow_html=True,
    )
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
    st.caption("El rendimiento histórico del modelo se consulta en la pestaña Evaluación.")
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
            key=f"score_matrix_{widget_id}",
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
    st.download_button(
        "Descargar pronóstico JSON",
        json.dumps(result, ensure_ascii=False, indent=2),
        file_name="pronostico_champions.json",
        mime="application/json",
        key=f"forecast_download_{widget_id}",
    )


# Acceder al gestor inicializa las variables de raíz también si Cloud usa secretos globales.
try:
    st.secrets.get("CHAMPIONS_AUTO_SYNC", False)
except (FileNotFoundError, st.errors.StreamlitSecretNotFoundError):
    pass
path = database_path()
model_path = ROOT / "artifacts" / "model.joblib"
try:
    store, matches, bundle, cloud = load_project(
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
    st.write(f"{len(bundle.models)}/{len(TARGETS)} objetivos entrenados")
    st.caption("Consulta el rendimiento de cada objetivo en Evaluación.")
    st.caption("Último resultado: " + str(finished.date.max().date()))
    st.divider()
    if cloud["state"] == "disabled":
        st.caption(
            "Actualización automática desactivada. Los datos se actualizan desde tu terminal privada."
        )
    else:
        st.caption(
            "Actualización privada del servidor: como máximo cada 12 h con datos recibidos. No se consulta por visitante."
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
        "Estás viendo el ejemplo de históricos abiertos. En Streamlit Cloud, el propietario "
        "debe configurar las claves y CHAMPIONS_AUTO_SYNC = true en Settings → Secrets "
        "para activar la descarga privada. En tu computador puedes usar ACTUALIZAR_DATOS.bat."
    )
if cloud["state"] == "missing_credentials":
    st.warning(
        "Actualización activada, pero no se leyeron claves válidas en el servidor. Revisa Settings → Secrets."
    )
elif cloud["state"] in {"failed", "partial"}:
    st.warning(
        "No se completó el acceso a todos los recursos. Se conservan los datos disponibles. Revisa permisos de Champions y cuota de los proveedores. La descarga tiene límites de frecuencia y no se repite por visitante."
    )
    if "competition_not_allowed" in cloud.get("errors", []):
        st.info(
            "SoccersAPI: selecciona UEFA Champions League masculina (539) en Leagues de tu cuenta."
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
    reference = goal["baseline_result_test"]
    total = int(result["n_matches"])
    correct = round(result["accuracy_1x2"] * total)
    low, high = wilson_interval(correct, total)
    cols = st.columns(3)
    cols[0].metric(
        "Acierto 1X2 en prueba",
        f"{result['accuracy_1x2']:.1%}",
        delta=f"{100 * (result['accuracy_1x2'] - reference['accuracy_1x2']):+.1f} puntos frente a referencia",
    )
    cols[1].metric("Log loss 1X2", f"{result['log_loss_1x2']:.3f}")
    cols[2].metric("Partidos de prueba", result["n_matches"])
    st.write(
        f"**Acertó {correct} de {total} resultados** y falló {total - correct}. "
        "Se elige local, empate o visitante según la mayor probabilidad del modelo."
    )
    st.caption(
        f"Intervalo Wilson nominal 95 % del acierto: {low:.1%}–{high:.1%}. "
        "Es un resumen de esta muestra; no garantiza el rendimiento futuro ni corrige "
        "toda la dependencia temporal entre partidos."
    )
    st.info(
        "Una probabilidad de 66 % para un partido no es un 66 % de acierto global. "
        "El acierto histórico se mide en partidos de prueba; goles, córners y tarjetas "
        "se evalúan además por su error en unidades."
    )
    comparisons = pd.DataFrame(
        [
            {
                "Método": "Modelo seleccionado",
                "Acierto 1X2": result["accuracy_1x2"],
                "Log loss": result["log_loss_1x2"],
                "Brier (0–2)": result["brier_1x2_sum"],
            },
            {
                "Método": "Referencia de medias móviles",
                "Acierto 1X2": reference["accuracy_1x2"],
                "Log loss": reference["log_loss_1x2"],
                "Brier (0–2)": reference["brier_1x2_sum"],
            },
        ]
    )
    st.dataframe(
        comparisons,
        hide_index=True,
        width="stretch",
        column_config={"Acierto 1X2": st.column_config.NumberColumn(format="percent")},
    )
    extra = st.columns(2)
    extra[0].metric("Acierto: más/menos de 2,5 goles", f"{result['accuracy_over_2_5']:.1%}")
    extra[1].metric("Acierto: ambos marcan", f"{result['accuracy_btts']:.1%}")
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
    st.markdown("**Cómo leer el error de las estadísticas**")
    st.write(
        "Si el MAE total de córners es 2,1, el pronóstico se desvió en promedio 2,1 córners "
        "del total real. Es un ejemplo de interpretación: tu valor aparece en la tabla. "
        "Menor error es mejor. Un intervalo muy amplio puede cubrir muchos resultados "
        "sin ser preciso; compara también su amplitud y el MAE."
    )
    st.caption(
        "Las rojas son poco frecuentes: acertar muchos ceros no demuestra que el modelo "
        "identifique bien los partidos con expulsiones."
    )
    st.markdown("**Comprobar partido por partido**")
    objectives = [t for t, entry in r["targets"].items() if entry.get("active")]
    objective = st.selectbox(
        "Estadística de la prueba",
        objectives,
        format_func=lambda t: LABELS[t],
        key="evaluation_objective",
    )
    records = r["targets"][objective].get("backtest", [])
    if records:
        detail = pd.DataFrame(records)
        observed = pd.DataFrame(
            {
                "Fecha": pd.to_datetime(detail.date, utc=True).dt.strftime("%d/%m/%Y"),
                "Local": detail.home.str.title(),
                "Visitante": detail.away.str.title(),
                "Real local": detail.actual_home,
                "Real visitante": detail.actual_away,
                "Estimado local": detail.expected_home.round(2),
                "Estimado visitante": detail.expected_away.round(2),
                "Total real": detail.actual_total,
                "Total estimado": detail.expected_total.round(2),
                "Error total": (detail.actual_total - detail.expected_total).abs().round(2),
            }
        )
        if objective == "goals":
            names = {"home": "Local", "draw": "Empate", "away": "Visitante"}
            observed["Pronóstico 1X2"] = detail.prediction.map(names)
            observed["Resultado real"] = detail.observed.map(names)
            observed["Acertó 1X2"] = detail.correct
        st.dataframe(observed, hide_index=True, width="stretch")
        st.download_button(
            "Descargar prueba por partido (CSV)",
            observed.to_csv(index=False),
            file_name=f"prueba_{objective}.csv",
            mime="text/csv",
            key=f"evaluation_csv_{objective}",
        )
        st.caption(
            "Prueba histórica reconstruida con información de días anteriores. "
            "No equivale a un registro de pronósticos publicados antes de los encuentros."
        )
    else:
        st.info(
            "Tu modelo guardado es anterior al detalle por partido. Actualiza el código y "
            "ejecuta el entrenamiento para generar esta tabla; las métricas anteriores "
            "siguen visibles arriba."
        )
    goal_records = goal.get("backtest", [])
    if goal_records:
        with st.expander("¿Las probabilidades coinciden con lo que ocurrió?"):
            reliability = reliability_table(goal_records)
            line = (
                alt.Chart(pd.DataFrame({"x": [0, 1], "y": [0, 1]}))
                .mark_line(color="#91A4BF", strokeDash=[4, 4])
                .encode(x="x:Q", y="y:Q")
            )
            dots = (
                alt.Chart(reliability)
                .mark_circle(size=100, color="#62B8FF")
                .encode(
                    x=alt.X(
                        "probabilidad_media:Q",
                        title="Probabilidad del favorito",
                        scale=alt.Scale(domain=[0, 1]),
                    ),
                    y=alt.Y(
                        "acierto_observado:Q",
                        title="Acierto observado",
                        scale=alt.Scale(domain=[0, 1]),
                    ),
                    tooltip=[
                        "partidos",
                        alt.Tooltip("probabilidad_media:Q", format=".1%"),
                        alt.Tooltip("acierto_observado:Q", format=".1%"),
                    ],
                )
            )
            st.altair_chart(line + dots, width="stretch", key="reliability_chart")
            st.caption(
                "Cada punto agrupa partidos por probabilidad del favorito. Por debajo de "
                "la diagonal, el modelo mostró más confianza que aciertos en ese grupo. "
                "Grupos pequeños pueden variar mucho."
            )
    st.download_button(
        "Descargar informe de evaluación (JSON)",
        json.dumps(r, ensure_ascii=False, indent=2),
        file_name="evaluacion_modelo.json",
        mime="application/json",
        key="evaluation_report_download",
    )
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
