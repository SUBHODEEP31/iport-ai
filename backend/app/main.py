from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes_agents import router as agents_router
from app.api.routes_health import router as health_router
from app.api.routes_jobs import router as jobs_router
from app.api.routes_system import router as system_router
from app.core.logging import configure_logging

configure_logging()

app = FastAPI(
    title="iPort AI / PortPilot AI",
    version="0.1.0",
    description="Migration intelligence API for mobile app repo analysis and scaffold generation.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(jobs_router)
app.include_router(system_router)
app.include_router(agents_router)
