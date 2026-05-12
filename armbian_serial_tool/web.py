from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
import asyncio
from typing import Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .models import SerialConfig
from .service import SerialToolService

STATIC_DIR = Path(__file__).with_name("static")


class SerialConfigPayload(BaseModel):
    baudrate: int = Field(default=115200, ge=1)
    bytesize: int = Field(default=8)
    parity: str = Field(default="N")
    stopbits: float = Field(default=1)
    xonxoff: bool = False
    rtscts: bool = False
    dsrdtr: bool = False
    timeout: float = Field(default=0.1, ge=0)


class UpdateConfigPayload(BaseModel):
    alias: Optional[str] = None
    config: SerialConfigPayload


class SessionPayload(BaseModel):
    sessionId: str
    deviceId: str


def create_app(service: Optional[SerialToolService] = None) -> FastAPI:
    serial_service = service or SerialToolService()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        serial_service.start()
        try:
            yield
        finally:
            serial_service.stop()

    app = FastAPI(title="Armbian USB 串口工具", lifespan=lifespan)
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

    def snapshot() -> dict[str, object]:
        return {
            "devices": serial_service.list_devices(),
            "events": serial_service.get_recent_events(),
        }

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(STATIC_DIR / "index.html")

    @app.get("/terminal/{device_id}")
    async def terminal_page(device_id: str) -> FileResponse:
        if serial_service.get_device(device_id) is None:
            raise HTTPException(status_code=404, detail="设备不存在")
        return FileResponse(STATIC_DIR / "terminal.html")

    @app.get("/api/devices")
    async def get_devices() -> dict[str, object]:
        return snapshot()

    @app.post("/api/devices/{device_id}/config")
    async def update_config(device_id: str, payload: UpdateConfigPayload) -> dict[str, object]:
        try:
            updated = serial_service.save_device_config(
                device_id,
                payload.alias,
                SerialConfig.from_dict(payload.config.model_dump()),
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="设备不存在") from exc
        return {"device": updated}

    @app.post("/api/devices/{device_id}/connect", response_model=SessionPayload)
    async def connect(device_id: str) -> SessionPayload:
        try:
            session_id = serial_service.create_web_session(device_id)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail="设备不存在") from exc
        except RuntimeError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"打开串口失败: {exc}") from exc
        return SessionPayload(sessionId=session_id, deviceId=device_id)

    @app.post("/api/sessions/{session_id}/disconnect")
    async def disconnect(session_id: str) -> dict[str, bool]:
        serial_service.close_session(session_id)
        return {"ok": True}

    @app.websocket("/ws/events")
    async def ws_events(websocket: WebSocket) -> None:
        await websocket.accept()
        try:
            while True:
                await websocket.send_json(snapshot())
                await asyncio.sleep(1.0)
        except WebSocketDisconnect:
            return

    @app.websocket("/ws/terminal/{session_id}")
    async def ws_terminal(websocket: WebSocket, session_id: str) -> None:
        session = serial_service.get_session(session_id)
        if session is None:
            await websocket.close(code=4404)
            return
        await websocket.accept()
        try:
            while True:
                if not session.is_alive:
                    await websocket.send_text("\r\n[串口会话已结束]\r\n")
                    break
                for chunk in session.drain_output():
                    await websocket.send_text(chunk)
                try:
                    payload = await asyncio.wait_for(websocket.receive_text(), timeout=0.1)
                except asyncio.TimeoutError:
                    continue
                session.write_text(payload)
        except WebSocketDisconnect:
            return
        finally:
            serial_service.close_session(session_id)

    return app
