"""Backend package of the merged app.

Person 1's modules import with the backend folder on the path (`from auth import ...`,
`from database.connection import ...`). Adding it here, on the first `import backend...`, makes that work for
every entry point (uvicorn backend.main, pytest, scripts), not only when backend/main.py happened to run first.
At the END of the path, so generic names in backend/ (config, database, tests, ...) can't shadow installed packages.
"""
import sys
from pathlib import Path

_BACKEND_DIR = str(Path(__file__).resolve().parent)
if _BACKEND_DIR not in sys.path:
    sys.path.append(_BACKEND_DIR)
