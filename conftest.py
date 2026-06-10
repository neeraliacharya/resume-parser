"""Root conftest — put the project root on sys.path so that tests can import
from the ``app`` package without needing a pip-installed package."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
