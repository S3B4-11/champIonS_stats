"""Operaciones privadas de carga y entrenamiento. La app pública es de solo lectura."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

import pandas as pd

from champions.config import (
    ROOT,
    CredentialError,
    configuration_status,
    database_path,
    init_private_env,
)
from champions.model import Bundle, predict, train
from champions.providers import (
    FootballData,
    ProviderError,
    SoccersAPI,
    coverage_report,
    download_openfootball,
    normalize_soccers,
)
from champions.schema import normalize_matches
from champions.storage import Store


def write_json(path: str | Path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding="utf-8"
    )


def season_ids(catalog: dict, count: int) -> list[str]:
    data = catalog.get("data", {})
    seasons = data.get("seasons", [])

    def year(item):
        numbers = re.findall(r"\d+", str(item.get("name", "")))
        n = int(numbers[0]) if numbers else 0
        return n + 2000 if 0 < n < 100 else n

    selected = [str(x["id"]) for x in sorted(seasons, key=year, reverse=True)[:count]]
    current = data.get("id_current_season")
    if current is not None and str(current) not in selected:
        selected.insert(0, str(current))
    if not selected:
        raise ProviderError("soccersapi: la cuenta no devuelve temporadas para Champions.")
    return selected


def sync(store: Store, args) -> list[dict]:
    reports = []
    if args.provider in {"soccers", "both"}:
        client = None
        try:
            client = SoccersAPI(store)
            access = client.access()
            if not access["champions_enabled"]:
                raise ProviderError(
                    "soccersapi: Champions masculina (539) no aparece entre las "
                    "competiciones habilitadas. Revisa Leagues en tu panel.",
                    reason_code="competition_not_allowed",
                )
            ids = (
                args.season_ids.split(",")
                if args.season_ids
                else season_ids(client.league(), args.history_seasons)
            )
            reports.append({"ok": True, **client.sync(ids, args.context_matches)})
        except (CredentialError, ProviderError, ValueError, RuntimeError) as error:
            reports.append(sync_failure("soccersapi", error))
        finally:
            if client is not None:
                client.close()
    if args.provider in {"football-data", "both"}:
        client = None
        try:
            client = FootballData(store)
            for competition in args.competitions.split(","):
                code = competition.strip()
                try:
                    reports.append({"ok": True, **client.sync(code, args.season)})
                except (CredentialError, ProviderError, ValueError, RuntimeError) as error:
                    reports.append(
                        {**sync_failure("football-data.org", error), "competition": code}
                    )
        except (CredentialError, ProviderError, ValueError, RuntimeError) as error:
            reports.append(sync_failure("football-data.org", error))
        finally:
            if client is not None:
                client.close()
    return reports


def sync_failure(provider: str, error: Exception) -> dict:
    safe = isinstance(error, (CredentialError, ProviderError))
    return {
        "ok": False,
        "provider": provider,
        "reason": str(error) if safe else "No se pudo completar la importación de este recurso.",
        "reason_code": getattr(error, "reason_code", None) or getattr(error, "code", None),
    }


def sync_has_data(reports: list[dict]) -> bool:
    return any(
        r.get("ok")
        and (r.get("matches", 0) > 0 or any(s.get("matches", 0) > 0 for s in r.get("seasons", [])))
        for r in reports
    )


def audit(store: Store) -> dict:
    report = {
        "note": "Prueba autenticada por el propietario. No muestra claves ni datos personales."
    }
    # Cada proveedor se comprueba aunque el otro falle.
    for name, cls in [("soccersapi", SoccersAPI), ("football-data.org", FootballData)]:
        client = None
        try:
            client = cls(store)
            if name == "soccersapi":
                access = client.access()
                if not access["champions_enabled"]:
                    report[name] = {
                        "ok": False,
                        "access": access,
                        "reason": "Champions masculina (539) no está habilitada en la cuenta.",
                    }
                    continue
                catalog = client.league()
                ids = season_ids(catalog, 2)
                seasons = []
                for sid in ids:
                    payload = client.season(sid)
                    frame = normalize_soccers(payload)
                    seasons.append(
                        {
                            "season_id": sid,
                            "plan": payload.get("meta", {}).get("plan"),
                            "coverage": coverage_report(frame) if not frame.empty else {},
                        }
                    )
                report[name] = {
                    "ok": True,
                    "access": access,
                    "seasons": seasons,
                    "context": "Bajas y cuotas requieren sync --context-matches N.",
                }
            else:
                result = client.sync()
                report[name] = {"ok": True, **result}
        except CredentialError as error:
            report[name] = {
                "ok": False,
                "error_type": "configuracion_local",
                "code": error.code,
                "reason": str(error),
            }
        except ProviderError as error:
            # ProviderError se construye solo con mensajes seguros, nunca con el cuerpo remoto.
            report[name] = {"ok": False, "error_type": "proveedor", "reason": str(error)}
        except (ValueError, RuntimeError):
            report[name] = {
                "ok": False,
                "reason": "Revisa clave, acceso a Champions y cuota en tu panel.",
            }
        finally:
            if client is not None:
                client.close()
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Champions Stats · datos y modelos gratuitos")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("setup", help="Crear .env privado sin sobrescribirlo")
    sub.add_parser("diagnose", help="Revisar .env sin mostrar claves ni consultar APIs")
    sub.add_parser("audit", help="Comprobar ambas APIs sin imprimir sus claves")
    sub.add_parser("soccers-access", help="Listar las competiciones habilitadas sin mostrar claves")
    sub.add_parser("coverage", help="Cobertura real de los datos cargados")
    sub.add_parser("demo", help="Cargar históricos CC0 incluidos y entrenar sin claves")
    op = sub.add_parser("openfootball", help="Descargar históricos CC0 de Champions")
    op.add_argument("--start", type=int, default=2017)
    op.add_argument("--end", type=int, default=2025)
    imp = sub.add_parser("import-csv", help="Importar un CSV según docs/DATOS.md")
    imp.add_argument("file")
    sy = sub.add_parser("sync", help="Actualizar APIs; ejecutar solo desde tu terminal privada")
    sy.add_argument("--provider", choices=["soccers", "football-data", "both"], default="both")
    sy.add_argument("--season-ids", help="IDs de SoccersAPI separados por coma")
    sy.add_argument("--history-seasons", type=int, choices=range(1, 11), default=5)
    sy.add_argument("--competitions", default="CL,PL,PD,BL1,SA,FL1,PPL,DED")
    sy.add_argument("--season", type=int, help="Año inicial en football-data.org; omitido = actual")
    sy.add_argument(
        "--context-matches",
        type=int,
        choices=range(0, 21),
        default=0,
        help="Futuros partidos a consultar para bajas/cuotas; 2 llamadas por partido",
    )
    tr = sub.add_parser("train", help="Entrenar y medir en prueba temporal")
    tr.add_argument("--output", default="artifacts/model.joblib")
    pr = sub.add_parser("predict", help="Pronosticar un futuro partido por ID interno")
    pr.add_argument("match_id")
    pr.add_argument("--model", default="artifacts/model.joblib")
    args = parser.parse_args(argv)
    if args.command == "diagnose":
        result = configuration_status()
        print(json.dumps(result, ensure_ascii=False, indent=2))
        if not result["listo"]:
            sys.exit(2)
        return
    if args.command == "setup":
        created = init_private_env()
        print(
            "Archivo privado .env creado. Edita SOCCERS_API_KEY y FOOTBALL_DATA_TOKEN en él."
            if created
            else ".env ya existe; se conservó sin leer ni mostrar sus claves."
        )
        print("Ubicación: " + str(ROOT / ".env"))
        return
    try:
        store = Store(database_path())
        if args.command == "audit":
            result = audit(store)
            write_json("reports/local/api_audit.json", result)
        elif args.command == "soccers-access":
            client = SoccersAPI(store)
            try:
                result = client.access()
            finally:
                client.close()
        elif args.command == "coverage":
            result = coverage_report(store.matches())
        elif args.command == "openfootball":
            if not 2011 <= args.start <= args.end <= pd.Timestamp.now().year:
                raise ValueError("Rango de temporadas inválido.")
            result = download_openfootball(
                store, [f"{y}-{(y + 1) % 100:02}" for y in range(args.start, args.end + 1)]
            )
            write_json("reports/local/openfootball_import.json", result)
        elif args.command == "import-csv":
            result = {"imported": store.upsert(normalize_matches(pd.read_csv(args.file)))}
        elif args.command == "sync":
            result = sync(store, args)
            write_json("reports/local/sync.json", result)
        elif args.command in {"train", "demo"}:
            if args.command == "demo":
                store.upsert(pd.read_csv(ROOT / "data" / "sample_champions.csv"))
            bundle = train(store.matches(), store)
            bundle.save(args.output if args.command == "train" else "artifacts/model.joblib")
            result = bundle.report
            write_json("reports/local/evaluation.json", result)
        else:
            matches = store.matches()
            found = matches.loc[matches.id.eq(args.match_id)]
            if found.empty or found.iloc[0].status != "SCHEDULED":
                raise ValueError("Selecciona el ID de un partido programado en tu base.")
            fixture = found.iloc[0].to_dict()
            if fixture["date"] <= pd.Timestamp.now(tz="UTC"):
                raise ValueError("El partido ya comenzó; no se registra como predicción previa.")
            bundle = Bundle.load(args.model)
            result = predict(bundle, matches, fixture, store)
            store.save_prediction(args.match_id, bundle.report["model_id"], result)
            write_json(f"reports/local/prediction_{args.match_id}.json", result)
        display = result
        if args.command in {"train", "demo"}:
            # El detalle completo queda en el artefacto y en evaluation.json, sin inundar CMD.
            display = {
                **result,
                "targets": {
                    name: {key: value for key, value in entry.items() if key != "backtest"}
                    for name, entry in result["targets"].items()
                },
            }
        print(json.dumps(display, ensure_ascii=False, indent=2, allow_nan=False))
        if args.command == "sync":
            if not sync_has_data(result):
                print(
                    "Ningún proveedor seleccionado entregó partidos. Revisa los errores.",
                    file=sys.stderr,
                )
                sys.exit(2)
            if any(not r.get("ok") for r in result):
                print(
                    "Actualización parcial: se conservaron los datos disponibles. "
                    "Los recursos rechazados se indican arriba."
                )
        if args.command == "audit" and not all(
            result[name]["ok"] for name in ("soccersapi", "football-data.org")
        ):
            sys.exit(2)
    except (ProviderError, ValueError, RuntimeError, FileNotFoundError) as error:
        print(f"No se completó la operación: {error}", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
