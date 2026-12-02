import hashlib
from pathlib import Path

from scripts.validate_data import EXPECTED_SCHEMA_TABLES, run_validation

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def _hash_raw_files() -> dict[str, str]:
    return {
        path.name: hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(RAW_DIR.iterdir())
        if path.is_file()
    }


def test_validation_runs_and_reports_zero_errors(tmp_path):
    before = _hash_raw_files()
    report = run_validation(RAW_DIR, tmp_path)
    after = _hash_raw_files()

    assert report["stats"]["errors"] == 0
    assert report["stats"]["airports"] == 150
    assert report["stats"]["routes"] == 3276
    assert report["stats"]["flights"] == 13815
    assert before == after, "validation must not modify raw data"

    for name in ["network_airports.csv", "network_routes.csv", "flights_validated.csv"]:
        assert (tmp_path / name).is_file()
    assert (tmp_path / "validation_report.json").is_file()
    assert (tmp_path / "validation_report.md").is_file()


def test_identifiers_are_consistent_across_airport_files(tmp_path):
    report = run_validation(RAW_DIR, tmp_path)
    codes = {finding["code"] for finding in report["findings"]["airports"]}
    assert "AIRPORT_DUPLICATE_CODES" not in codes
    assert "STAGED_AIRPORT_CODES" not in codes
    assert "STAGED_AIRPORT_COORDS" not in codes


def test_route_distances_are_haversine_consistent(tmp_path):
    report = run_validation(RAW_DIR, tmp_path)
    codes = {finding["code"] for finding in report["findings"]["routes"]}
    assert "ROUTE_DISTANCE_CONSISTENCY" in codes
    assert "ROUTE_DISTANCE_MISMATCH" not in codes


def test_flight_file_is_classified_as_synthetic(tmp_path):
    report = run_validation(RAW_DIR, tmp_path)
    provenance = report["provenance"]["statement"].lower()
    assert "synthetic" in provenance
    assert "no provenance metadata" in provenance
    codes = {finding["code"] for finding in report["findings"]["flights"]}
    assert "FLIGHT_PROVENANCE_SYNTHETIC" in codes


def test_schema_retains_all_expected_tables():
    schema = (PROJECT_ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    for table in EXPECTED_SCHEMA_TABLES:
        assert f"CREATE TABLE {table}" in schema
    assert "REFERENCES" in schema
