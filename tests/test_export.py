import pandas as pd

from scripts.export_evaluation_data import EXPORT_COLUMNS, export_matches


def test_export_uses_allowlist_and_excludes_secrets_and_raw_payloads(tmp_path):
    frame = pd.DataFrame(
        [
            {
                "date": "2026-01-01",
                "home": "Team A",
                "away": "Team B",
                "api_key": "PRIVATE_TEST_DO_NOT_EXPORT",
                "payload": "PRIVATE_TEST_RAW_RESPONSE",
                "Authorization": "PRIVATE_TEST_HEADER",
            }
        ]
    )
    path = tmp_path / "private" / "matches.csv"
    assert export_matches(frame, path) == 1
    content = path.read_text()
    assert "PRIVATE_TEST" not in content
    assert list(pd.read_csv(path).columns) == EXPORT_COLUMNS
