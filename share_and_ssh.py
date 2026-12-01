import asyncio
import io
import json
import time
from pathlib import Path
from typing import Any

import asyncssh
import qrcode
import qrcode.image.svg
from fastapi import WebSocket, WebSocketDisconnect

BASE_DIR = Path(__file__).parent
SHARED_DIR = BASE_DIR / "shared_files"
SHARED_DIR.mkdir(exist_ok=True)
CLIPBOARD_FILE = BASE_DIR / "clipboard.json"

_share_clients: set[WebSocket] = set()


def _load_clipboard() -> dict[str, Any]:
    if not CLIPBOARD_FILE.exists():
        return {"text": "", "updated_at": 0}
    try:
        return json.loads(CLIPBOARD_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"text": "", "updated_at": 0}


def get_clipboard() -> dict[str, Any]:
    return _load_clipboard()


async def set_clipboard(text: str) -> dict[str, Any]:
    data = {"text": text, "updated_at": time.time()}
    CLIPBOARD_FILE.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    await broadcast_share({"type": "clipboard", "clipboard": data})
    return data


def list_shared_files() -> list[dict[str, Any]]:
    files: list[dict[str, Any]] = []
    for p in sorted(SHARED_DIR.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
        if p.is_file():
            st = p.stat()
            files.append({
                "name": p.name,
                "size": st.st_size,
                "modified": st.st_mtime,
            })
    return files


def safe_shared_path(filename: str) -> Path:
    clean = Path(filename).name
    if not clean or clean in {".", ".."}:
        raise ValueError("Ungültiger Dateiname")
    return SHARED_DIR / clean


async def broadcast_share(payload: dict[str, Any]) -> None:
    dead: list[WebSocket] = []
    for ws in list(_share_clients):
        try:
            await ws.send_json(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _share_clients.discard(ws)


async def handle_share_ws(websocket: WebSocket) -> None:
    await websocket.accept()
    _share_clients.add(websocket)
    try:
        await websocket.send_json({
            "type": "init",
            "clipboard": get_clipboard(),
            "files": list_shared_files(),
        })
        while True:
            msg = await websocket.receive_json()
            if msg.get("type") == "clipboard":
                await set_clipboard(str(msg.get("text", "")))
    except WebSocketDisconnect:
        pass
    except Exception:
        pass
    finally:
        _share_clients.discard(websocket)


def generate_qr_svg(url: str) -> str:
    img = qrcode.make(url, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode("utf-8")


async def handle_ssh_ws(websocket: WebSocket) -> None:
    """Interaktives SSH-Terminal über WebSocket."""
    await websocket.accept()
    conn = None
    process = None
    try:
        init_msg = await websocket.receive_json()
        host = str(init_msg.get("host", "")).strip()
        port = int(init_msg.get("port", 22))
        username = str(init_msg.get("username", "")).strip()
        password = str(init_msg.get("password", ""))
        cols = int(init_msg.get("cols", 90))
        rows = int(init_msg.get("rows", 28))

        if not host or not username:
            await websocket.send_json({"type": "error", "data": "Host und Benutzername erforderlich."})
            await websocket.close()
            return

        conn = await asyncssh.connect(
            host,
            port=port,
            username=username,
            password=password if password else None,
            known_hosts=None,
            connect_timeout=8,
        )
        process = await conn.create_process(
            term_type="xterm-256color",
            term_size=(cols, rows),
        )
        await websocket.send_json({"type": "status", "data": f"Verbunden mit {username}@{host}:{port}\r\n"})

        async def pump_stdout() -> None:
            assert process is not None
            while True:
                chunk = await process.stdout.read(4096)
                if not chunk:
                    break
                await websocket.send_json({"type": "output", "data": chunk})

        async def pump_stderr() -> None:
            assert process is not None
            while True:
                chunk = await process.stderr.read(4096)
                if not chunk:
                    break
                await websocket.send_json({"type": "output", "data": chunk})

        async def pump_ws() -> None:
            assert process is not None
            while True:
                msg = await websocket.receive_json()
                mtype = msg.get("type")
                if mtype == "input":
                    process.stdin.write(str(msg.get("data", "")))
                elif mtype == "resize":
                    process.change_terminal_size(int(msg.get("cols", 90)), int(msg.get("rows", 28)))

        await asyncio.wait(
            [
                asyncio.create_task(pump_stdout()),
                asyncio.create_task(pump_stderr()),
                asyncio.create_task(pump_ws()),
            ],
            return_when=asyncio.FIRST_COMPLETED,
        )
    except WebSocketDisconnect:
        pass
    except Exception as exc:
        try:
            await websocket.send_json({"type": "error", "data": f"SSH-Fehler: {exc}"})
        except Exception:
            pass
    finally:
        if process is not None:
            process.close()
        if conn is not None:
            conn.close()
