"""WebSocket connection manager for live multi-agent workflow monitoring."""

from collections import defaultdict
from typing import Any, Dict, List
from fastapi import WebSocket


class WorkflowWSManager:
    def __init__(self) -> None:
        self._connections: Dict[str, List[WebSocket]] = defaultdict(list)

    async def connect(self, job_id: str, websocket: WebSocket) -> None:
        await websocket.accept()
        self._connections[job_id].append(websocket)

    def disconnect(self, job_id: str, websocket: WebSocket) -> None:
        if websocket in self._connections.get(job_id, []):
            self._connections[job_id].remove(websocket)

    async def broadcast(self, job_id: str, event: Dict[str, Any]) -> None:
        dead: List[WebSocket] = []
        for ws in self._connections.get(job_id, []):
            try:
                await ws.send_json(event)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(job_id, ws)


ws_manager = WorkflowWSManager()
