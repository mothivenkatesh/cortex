"""Agent chat endpoints — REST and WebSocket."""

from __future__ import annotations

import json
import uuid

from fastapi import APIRouter, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

router = APIRouter(prefix="/agent", tags=["agent"])


class ChatRequest(BaseModel):
    message: str
    session_id: str = ""
    mode: str = None  # Optional skill mode (lead_gen, partner_recruit, research, outreach)


@router.get("/modes")
async def list_modes(request: Request) -> dict:
    agent = request.app.state.cortex.agent
    return {"modes": agent.list_modes()}


@router.post("/chat")
async def chat(body: ChatRequest, request: Request) -> dict:
    agent = request.app.state.cortex.agent
    session_id = body.session_id or uuid.uuid4().hex[:8]
    response = await agent.chat(body.message, session_id, mode=body.mode)
    return {
        "session_id": session_id,
        "mode": body.mode,
        "response": response,
    }


@router.websocket("/ws/{session_id}")
async def websocket_chat(websocket: WebSocket, session_id: str, request: Request = None):
    await websocket.accept()
    agent = websocket.app.state.cortex.agent

    try:
        while True:
            data = await websocket.receive_text()
            msg = json.loads(data)
            user_message = msg.get("message", "")
            mode = msg.get("mode")

            async for event in agent.chat_stream(user_message, session_id):
                await websocket.send_json(event)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({"type": "error", "message": str(e)})
        except Exception:
            pass
