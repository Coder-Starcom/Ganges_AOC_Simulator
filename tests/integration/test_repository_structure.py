import py_compile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_legacy_modules_import_without_database():
    from legacy.aoc.engines import demand_simulator, pathfinder, stress_test_bookings, topology

    assert callable(pathfinder.compute_edge_weights)
    assert callable(topology.analyze_network_topology)
    assert callable(stress_test_bookings.execute_atomic_booking)
    assert callable(demand_simulator.run_overclocked_simulator)


def test_application_entrypoint_compiles():
    py_compile.compile(str(PROJECT_ROOT / "app.py"), doraise=True)


def test_expected_directories_and_raw_data_exist():
    for relative in [
        "api",
        "data/raw",
        "data/processed",
        "data/scenarios",
        "data/config",
        "database",
        "docs",
        "legacy/aoc",
        "optimisation",
        "scripts",
        "simulation/flights",
        "simulation/infrastructure",
        "simulation/operations",
        "tests/api",
        "tests/flights",
        "tests/infrastructure",
        "tests/operations",
        "tests/optimisation",
        "tests/simulation",
    ]:
        assert (PROJECT_ROOT / relative).is_dir(), relative
    for name in [
        "airports_config.json",
        "global_graph_nodes_clean.csv",
        "staged_airports.csv",
        "staged_flights.csv",
        "staged_routes.csv",
    ]:
        assert (PROJECT_ROOT / "data" / "raw" / name).is_file()


def test_env_is_not_tracked_and_template_has_no_secret():
    gitignore = (PROJECT_ROOT / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert ".env" in gitignore
    template = (PROJECT_ROOT / ".env.example").read_text(encoding="utf-8")
    assert "user:password" in template
    assert "neon.tech" not in template


def test_database_schema_was_not_modified_into_a_migration():
    schema = (PROJECT_ROOT / "database" / "schema.sql").read_text(encoding="utf-8")
    assert "CREATE TABLE airports" in schema
    assert "CREATE TABLE tickets" in schema
    assert "unique_flight_seat" in schema
