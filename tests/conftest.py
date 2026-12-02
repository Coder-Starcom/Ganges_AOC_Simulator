"""Shared test configuration.

An empty DATABASE_URL keeps import tests from ever contacting a real database.
``database.config.load_dotenv`` does not override pre-existing environment values.
"""

import os
import sys
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "")

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
