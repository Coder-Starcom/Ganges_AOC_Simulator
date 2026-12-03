import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_simulation_imports_no_database_or_frontend():
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys; import simulation.runner; "
            "print('streamlit' in sys.modules, 'psycopg2' in sys.modules, "
            "'sqlalchemy' in sys.modules)",
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=True,
    )
    assert result.stdout.strip() == "False False False"


def test_simulation_source_does_not_read_the_wall_clock():
    forbidden = ("datetime.now(", "datetime.utcnow(", "date.today(", "time.time(")
    for path in (PROJECT_ROOT / "simulation").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        for token in forbidden:
            assert token not in source, f"{path} uses {token}"
