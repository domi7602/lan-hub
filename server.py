import asyncio
import json
import time
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Response, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import adb_controller as adb
import network_scanner as scanner
import share_and_ssh as share

BASE_DIR = Path(__file__).parent
STATIC_DIR = BASE_DIR / "static"
BRIDGE_FILE = BASE_DIR / "bridge_state.json"

app = FastAPI(title="LAN Device Hub & Xiaomi Wireless Remote")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class DeviceMetaRequest(BaseModel):
    key: str
    name: str = ""
    type: str = ""


class WolRequest(BaseModel):
    mac: str


class PairRequest(BaseModel):
    host: str
    port: int
    code: str


class ConnectRequest(BaseModel):
    host: str
    port: int = 5555


class TapRequest(BaseModel):
    x: int
    y: int
    auto_wake: bool = True


class SwipeRequest(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    duration_ms: int = 250
    auto_wake: bool = True


class UnlockRequest(BaseModel):
    pin: str = ""


class KeyRequest(BaseModel):
    keycode: str | int


class TextRequest(BaseModel):
    text: str


class LaunchRequest(BaseModel):
    package: str


class TapElementRequest(BaseModel):
    query: str


class MacroRequest(BaseModel):
    steps: list[dict[str, Any]]


class ClipboardRequest(BaseModel):
    text: str


class BridgeReportRequest(BaseModel):
    device_name: str = "Xiaomi / Android"
    battery: dict[str, Any] | None = None
    location: dict[str, Any] | None = None
    wifi: dict[str, Any] | None = None
    notifications: list[dict[str, Any]] | None = None
    note: str = ""


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


# ---------------- LAN Scanner ----------------

@app.get("/api/network/scan")
async def api_network_scan(sweep: bool = True) -> dict[str, Any]:
    return await scanner.scan_network(active_sweep=sweep)


@app.post("/api/network/device-meta")
async def api_save_device_meta(req: DeviceMetaRequest) -> dict[str, Any]:
    data = scanner.save_device_meta(req.key, {"name": req.name, "type": req.type})
    return {"ok": True, "devices": data}


@app.post("/api/network/wol")
async def api_wol(req: WolRequest) -> dict[str, Any]:
    try:
        scanner.send_wake_on_lan(req.mac)
        return {"ok": True, "message": f"Wake-on-LAN Paket an {req.mac} gesendet."}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ---------------- ADB & Agenten-Endpunkte ----------------

@app.get("/api/adb/status")
async def api_adb_status() -> dict[str, Any]:
    installed = adb.is_adb_installed()
    devices = await adb.list_devices() if installed else []
    mdns = scanner.discover_mdns_adb()
    return {
        "adb_installed": installed,
        "scrcpy_installed": adb.is_scrcpy_installed(),
        "devices": devices,
        "mdns": mdns,
    }


@app.post("/api/adb/pair")
async def api_adb_pair(req: PairRequest) -> dict[str, Any]:
    return await adb.pair_device(req.host, req.port, req.code)


@app.post("/api/adb/connect")
async def api_adb_connect(req: ConnectRequest) -> dict[str, Any]:
    return await adb.connect_device(req.host, req.port)


@app.post("/api/adb/reconnect")
async def api_adb_reconnect() -> dict[str, Any]:
    mdns = scanner.discover_mdns_adb()
    results = []
    for item in mdns.get("connect", []):
        res = await adb.connect_device(item["ip"], item["port"])
        results.append(res)
    return {"ok": any(r.get("ok") for r in results), "results": results, "mdns": mdns}


@app.post("/api/adb/disconnect/{serial:path}")
async def api_adb_disconnect(serial: str) -> dict[str, Any]:
    return await adb.disconnect_device(serial)


@app.get("/api/adb/{serial:path}/info")
async def api_adb_info(serial: str) -> dict[str, Any]:
    return await adb.get_device_info(serial)


@app.get("/api/adb/{serial:path}/screenshot")
async def api_adb_screenshot(serial: str) -> Response:
    png, err = await adb.screencap(serial)
    if png is None:
        raise HTTPException(status_code=502, detail=err)
    return Response(content=png, media_type="image/png", headers={"Cache-Control": "no-store"})


@app.post("/api/adb/{serial:path}/tap")
async def api_adb_tap(serial: str, req: TapRequest) -> dict[str, Any]:
    return await adb.tap(serial, req.x, req.y, auto_wake=req.auto_wake)


@app.post("/api/adb/{serial:path}/swipe")
async def api_adb_swipe(serial: str, req: SwipeRequest) -> dict[str, Any]:
    return await adb.swipe(serial, req.x1, req.y1, req.x2, req.y2, req.duration_ms, auto_wake=req.auto_wake)


@app.post("/api/adb/{serial:path}/unlock")
async def api_adb_unlock(serial: str, req: UnlockRequest) -> dict[str, Any]:
    return await adb.unlock_device(serial, req.pin)


@app.post("/api/adb/{serial:path}/key")
async def api_adb_key(serial: str, req: KeyRequest) -> dict[str, Any]:
    return await adb.keyevent(serial, req.keycode)


@app.post("/api/adb/{serial:path}/text")
async def api_adb_text(serial: str, req: TextRequest) -> dict[str, Any]:
    return await adb.send_text(serial, req.text)


@app.get("/api/adb/{serial:path}/packages")
async def api_adb_packages(serial: str) -> dict[str, Any]:
    pkgs = await adb.list_packages(serial)
    return {"packages": pkgs}


@app.post("/api/adb/{serial:path}/launch")
async def api_adb_launch(serial: str, req: LaunchRequest) -> dict[str, Any]:
    return await adb.launch_package(serial, req.package)


@app.get("/api/adb/{serial:path}/ui-tree")
async def api_adb_ui_tree(serial: str) -> dict[str, Any]:
    return await adb.get_ui_tree(serial)


@app.post("/api/adb/{serial:path}/tap-element")
async def api_adb_tap_element(serial: str, req: TapElementRequest) -> dict[str, Any]:
    return await adb.tap_element(serial, req.query)


@app.post("/api/adb/{serial:path}/macro")
async def api_adb_macro(serial: str, req: MacroRequest) -> dict[str, Any]:
    return await adb.run_macro(serial, req.steps)


@app.post("/api/adb/{serial:path}/scrcpy/start")
async def api_scrcpy_start(serial: str) -> dict[str, Any]:
    return await adb.start_scrcpy(serial)


@app.post("/api/adb/{serial:path}/scrcpy/stop")
async def api_scrcpy_stop(serial: str) -> dict[str, Any]:
    return await adb.stop_scrcpy(serial)


@app.websocket("/ws/screen/{serial:path}")
async def ws_screen(websocket: WebSocket, serial: str, fps: float = 2.0) -> None:
    await websocket.accept()
    delay = max(0.25, min(2.0, 1.0 / max(0.5, fps)))
    try:
        while True:
            png, err = await adb.screencap(serial)
            if png is not None:
                await websocket.send_bytes(png)
            else:
                await websocket.send_json({"error": err})
                await asyncio.sleep(1.5)
                continue
            await asyncio.sleep(delay)
    except WebSocketDisconnect:
        pass
    except Exception:
        pass


# ---------------- Web-Drop & Shared Clipboard ----------------

@app.get("/api/share/files")
async def api_share_files() -> dict[str, Any]:
    return {"files": share.list_shared_files()}


@app.post("/api/share/upload")
async def api_share_upload(file: UploadFile = File(...)) -> dict[str, Any]:
    dest = share.safe_shared_path(file.filename or "upload.bin")
    content = await file.read()
    dest.write_bytes(content)
    files = share.list_shared_files()
    await share.broadcast_share({"type": "files", "files": files})
    return {"ok": True, "filename": dest.name, "size": len(content), "files": files}


@app.get("/api/share/download/{filename}")
async def api_share_download(filename: str) -> FileResponse:
    path = share.safe_shared_path(filename)
    if not path.exists():
        raise HTTPException(status_code=404, detail="Datei nicht gefunden")
    return FileResponse(path, filename=path.name)


@app.delete("/api/share/files/{filename}")
async def api_share_delete(filename: str) -> dict[str, Any]:
    path = share.safe_shared_path(filename)
    if path.exists():
        path.unlink()
    files = share.list_shared_files()
    await share.broadcast_share({"type": "files", "files": files})
    return {"ok": True, "files": files}


@app.get("/api/share/clipboard")
async def api_get_clipboard() -> dict[str, Any]:
    return share.get_clipboard()


@app.post("/api/share/clipboard")
async def api_set_clipboard(req: ClipboardRequest) -> dict[str, Any]:
    return await share.set_clipboard(req.text)


@app.get("/api/share/qr.svg")
async def api_share_qr(url: str = "") -> Response:
    if not url:
        net = scanner.get_local_network_info()
        url = f"http://{net['local_ip']}:8765/?tab=share"
    svg = share.generate_qr_svg(url)
    return Response(content=svg, media_type="image/svg+xml")


@app.websocket("/ws/share")
async def ws_share(websocket: WebSocket) -> None:
    await share.handle_share_ws(websocket)


# ---------------- SSH Web-Terminal ----------------

@app.websocket("/ws/ssh")
async def ws_ssh(websocket: WebSocket) -> None:
    await share.handle_ssh_ws(websocket)


# ---------------- Termux / Handy-Bridge ----------------

def _load_bridge() -> dict[str, Any]:
    if not BRIDGE_FILE.exists():
        return {"devices": {}}
    try:
        return json.loads(BRIDGE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {"devices": {}}


@app.post("/api/bridge/report")
async def api_bridge_report(req: BridgeReportRequest) -> dict[str, Any]:
    data = _load_bridge()
    devices = data.setdefault("devices", {})
    devices[req.device_name] = {
        "device_name": req.device_name,
        "battery": req.battery,
        "location": req.location,
        "wifi": req.wifi,
        "notifications": req.notifications,
        "note": req.note,
        "updated_at": time.time(),
    }
    BRIDGE_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "device": devices[req.device_name]}


@app.get("/api/bridge/status")
async def api_bridge_status() -> dict[str, Any]:
    net = scanner.get_local_network_info()
    return {
        "hub_url": f"http://{net['local_ip']}:8765",
        "data": _load_bridge(),
    }
