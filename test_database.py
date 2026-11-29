
import sys
from pathlib import Path

# Add the backend directory to Python's module search path
PROJECT_ROOT = Path(__file__).resolve().parent
BACKEND_DIR = PROJECT_ROOT / "backend"

sys.path.insert(0, str(BACKEND_DIR))

from app.database.db import (
    initialize_database,
    DATABASE_PATH,
)

initialize_database()

print("Database initialized successfully!")
print(f"Database location: {DATABASE_PATH}")
