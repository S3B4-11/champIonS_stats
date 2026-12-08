"""Chequeo preventivo del repositorio: nunca imprime posibles valores secretos."""

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCKED = {".env", ".streamlit/secrets.toml"}
PATTERN = re.compile(r"(?:SOCCERS_API_KEY|FOOTBALL_DATA_TOKEN)\s*[=:]\s*['\"]([^'\"\n]+)['\"]")


def main():
    run = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    failures = []
    for name in run.stdout.decode().split("\0"):
        if not name:
            continue
        path = Path(name)
        private_env = path.name.startswith(".env") and path.name != ".env.example"
        if (
            name in BLOCKED
            or private_env
            or path.name == "secrets.toml"
            or path.name.endswith((".joblib", ".sqlite", ".db", ".pem", ".key"))
        ):
            failures.append(name)
            continue
        try:
            text = (ROOT / path).read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
        for match in PATTERN.finditer(text):
            value = match[1].upper()
            if len(value) >= 12 and not any(
                s in value for s in ["PEGA_", "TU_", "TEST_", "EXAMPLE"]
            ):
                failures.append(name)
                break
    if failures:
        print("Revisión fallida: posibles archivos privados o claves en:")
        for name in sorted(set(failures)):
            print(" - " + name)
        return 1
    print(
        "Revisión superada: sin archivos privados conocidos ni asignaciones de claves detectadas."
    )
    print("Este chequeo no sustituye revisar el diff ni rotar una clave que se haya expuesto.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
