
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from app.database.db import initialize_database
from app.routers.referrals import router as referrals_router
from app.routers.audit import router as audit_router
from app.routers.patients import router as patients_router


# In the deployment container, the React build will be copied here.
FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Create the SQLite audit table and index at startup.
    initialize_database()
    yield


app = FastAPI(
    title="CareBridge API",
    description="FHIR-based Provider Intelligence and Care Coordination",
    version="0.2.0",
    lifespan=lifespan,
)


# Register API routers before the frontend catch-all.
app.include_router(referrals_router)
app.include_router(audit_router)
app.include_router(patients_router)


@app.get("/health")
def health_check():
    return {"status": "healthy"}


# Serve the React production frontend when available.
if FRONTEND_DIST.is_dir():
    from fastapi.responses import FileResponse

    @app.get("/")
    def frontend_root():
        return FileResponse(FRONTEND_DIST / "index.html")

    app.mount(
        "/assets",
        StaticFiles(directory=FRONTEND_DIST / "assets"),
        name="frontend-assets",
    )
else:
    @app.get("/")
    def root():
        return {
            "message": "Welcome to CareBridge API",
            "status": "running",
        }