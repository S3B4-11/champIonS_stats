"""Exportación privada de estadísticas, sin credenciales ni respuestas de API."""

from pathlib import Path

import pandas as pd

from champions.config import ROOT, database_path
from champions.schema import STAT_COLUMNS
from champions.storage import Store

EXPORT_COLUMNS = [
    "date",
    "competition",
    "home",
    "away",
    "status",
    "neutral",
    "stage",
    "season",
    *STAT_COLUMNS,
]


def export_matches(matches: pd.DataFrame, destination: Path) -> int:
    if matches.empty:
        raise ValueError("No hay partidos en esta base para comparar.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    # Lista cerrada. Nunca serializar el payload, snapshots, configuración o cabeceras.
    matches.reindex(columns=EXPORT_COLUMNS).to_csv(destination, index=False)
    return len(matches)


def main():
    destination = ROOT / "reports" / "local" / "datos_para_evaluar.csv"
    count = export_matches(Store(database_path()).matches(), destination)
    print(f"Exportados {count} partidos con estadísticas.")
    print("Archivo: " + str(destination))
    print("No incluye claves, URL de peticiones, caché, jugadores ni snapshots privados.")


if __name__ == "__main__":
    main()
