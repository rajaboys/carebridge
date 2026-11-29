
from fastapi import FastAPI

from app.routers.referrals import router as referrals_router
from app.routers.audit import router as audit_router
from app.routers.patients import router as patients_router


app = FastAPI(
    title="CareBridge API",
    description="FHIR-based Provider Intelligence and Care Coordination",
    version="0.2.0",
)


# Register API routers
app.include_router(referrals_router)
app.include_router(audit_router)
app.include_router(patients_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to CareBridge API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {"status": "healthy"}