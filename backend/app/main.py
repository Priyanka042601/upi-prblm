"""FastAPI application entrypoint for MuleShield AI."""

from contextlib import asynccontextmanager
import logging

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware

from app.api.accounts_router import router as accounts_router
from app.api.auth_router import router as auth_router
from app.api.cases_router import router as cases_router
from app.api.dashboard_router import router as dashboard_router
from app.api.fraud_router import router as fraud_router
from app.api.graph_router import router as graph_router
from app.api.notifications_router import router as notifications_router
from app.api.tracing_router import router as tracing_router
from app.api.transactions_router import router as transactions_router
from app.config.settings import get_settings
from app.database.session import SessionLocal, init_db
from app.services.fraud_service import bootstrap_demo_environment
from app.services.realtime_simulator import realtime_sim
from app.services.ws_manager import ws_hub

logging.basicConfig(level=logging.INFO)
settings = get_settings()


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    with SessionLocal() as db:
        bootstrap_demo_environment(db)
    yield
    await realtime_sim.stop()


app = FastAPI(
    title="MuleShield AI API",
    description="Graph Neural Network-Based Detection of Mule Accounts in Digital Payment Networks",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router)
app.include_router(dashboard_router)
app.include_router(transactions_router)
app.include_router(accounts_router)
app.include_router(fraud_router)
app.include_router(graph_router)
app.include_router(tracing_router)
app.include_router(cases_router)
app.include_router(notifications_router)


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "muleshield-ai-backend"}


@app.websocket("/ws/live")
async def websocket_live_updates(websocket: WebSocket):
    await ws_hub.connect(websocket)
    try:
        await websocket.send_json({"event": "connected", "data": {"status": "subscribed"}})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await ws_hub.disconnect(websocket)
