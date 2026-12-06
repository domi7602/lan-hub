import asyncio
import os
import re
import shutil
import xml.etree.ElementTree as ET
from typing import Any

_scrcpy_procs: dict[str, asyncio.subprocess.Process] = {}


def is_adb_installed() -> bool:
    return shutil.which("adb") is not None


def is_scrcpy_installed() -> bool:
    return shutil.which("scrcpy") is not None


async def _run_adb(args: list[str], timeout: float = 8.0, binary: bool = False) -> tuple[int, bytes | str, str]:
    if not is_adb_installed():
        return 127, b"" if binary else "", "adb ist nicht installiert (sudo pacman -S android-tools)."
    proc = await asyncio.create_subprocess_exec(
        "adb", *args,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    try:
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        try:
            proc.kill()
        except ProcessLookupError:
            pass
        return 124, b"" if binary else "", "ADB-Befehl Timeout"

    err_str = stderr.decode(errors="replace").strip()
    if binary:
        return proc.returncode or 0, stdout, err_str
    return proc.returncode or 0, stdout.decode(errors="replace").strip(), err_str


async def list_devices() -> list[dict[str, Any]]:
    if not is_adb_installed():
        return []
    rc, out, _ = await _run_adb(["devices", "-l"], timeout=4.0)
    if rc != 0 or not isinstance(out, str):
        return []

    devices: list[dict[str, Any]] = []
    for line in out.splitlines()[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        serial = parts[0]
        state = parts[1] if len(parts) > 1 else "unknown"
        meta = {}
        for token in parts[2:]:
            if ":" in token:
                k, v = token.split(":", 1)
                meta[k] = v

        dev_info: dict[str, Any] = {
            "serial": serial,
            "state": state,
            "model": meta.get("model", "").replace("_", " "),
            "product": meta.get("product", ""),
            "device": meta.get("device", ""),
            "wireless": ":" in serial,
        }
        if state == "device":
            info = await get_device_info(serial)
            dev_info.update(info)
        devices.append(dev_info)
    return devices


async def get_device_info(serial: str) -> dict[str, Any]:
    info: dict[str, Any] = {
        "screen_on": None,
        "battery": None,
        "resolution": None,
        "android_version": None,
        "manufacturer": None,
    }
    # Parallel abfragen für schnelle Antwort
    tasks = {
        "power": _run_adb(["-s", serial, "shell", "dumpsys", "power"], timeout=3.0),
        "battery": _run_adb(["-s", serial, "shell", "dumpsys", "battery"], timeout=3.0),
        "size": _run_adb(["-s", serial, "shell", "wm", "size"], timeout=3.0),
        "props": _run_adb(
            ["-s", serial, "shell", "getprop", "ro.build.version.release"],
            timeout=3.0,
        ),
        "brand": _run_adb(
            ["-s", serial, "shell", "getprop", "ro.product.manufacturer"],
            timeout=3.0,
        ),
        "model": _run_adb(
            ["-s", serial, "shell", "getprop", "ro.product.model"],
            timeout=3.0,
        ),
    }
    results = dict(zip(tasks.keys(), await asyncio.gather(*tasks.values())))

    rc, power_out, _ = results["power"]
    if rc == 0 and isinstance(power_out, str):
        if "mWakefulness=Awake" in power_out or "Display Power: state=ON" in power_out:
            info["screen_on"] = True
        elif "mWakefulness=Asleep" in power_out or "mWakefulness=Dozing" in power_out or "Display Power: state=OFF" in power_out:
            info["screen_on"] = False

    rc, bat_out, _ = results["battery"]
    if rc == 0 and isinstance(bat_out, str):
        m = re.search(r"level:\s*(\d+)", bat_out)
        if m:
            info["battery"] = int(m.group(1))

    rc, size_out, _ = results["size"]
    if rc == 0 and isinstance(size_out, str):
        # Override size bevorzugen, sonst Physical size
        m = re.search(r"(?:Override|Physical) size:\s*(\d+x\d+)", size_out)
        if m:
            info["resolution"] = m.group(1)

    rc, ver_out, _ = results["props"]
    if rc == 0 and isinstance(ver_out, str) and ver_out:
        info["android_version"] = ver_out.strip()

    rc, brand_out, _ = results["brand"]
    if rc == 0 and isinstance(brand_out, str) and brand_out:
        info["manufacturer"] = brand_out.strip()

    rc, model_out, _ = results["model"]
    if rc == 0 and isinstance(model_out, str) and model_out:
        info["model_name"] = model_out.strip()

    return info


async def pair_device(host: str, port: int, code: str) -> dict[str, Any]:
    target = f"{host}:{port}"
    rc, out, err = await _run_adb(["pair", target, code.strip()], timeout=12.0)
    text = f"{out}\n{err}".strip()
    ok = rc == 0 and "Successfully paired" in text
    return {"ok": ok, "message": text or ("Erfolgreich gekoppelt" if ok else "Kopplung fehlgeschlagen")}


async def connect_device(host: str, port: int = 5555) -> dict[str, Any]:
    target = f"{host}:{port}"
    rc, out, err = await _run_adb(["connect", target], timeout=8.0)
    text = f"{out}\n{err}".strip()
    ok = rc == 0 and ("connected to" in text.lower() or "already connected" in text.lower())
    return {"ok": ok, "serial": target, "message": text}


async def disconnect_device(serial: str) -> dict[str, Any]:
    rc, out, err = await _run_adb(["disconnect", serial], timeout=5.0)
    return {"ok": rc == 0, "message": f"{out} {err}".strip()}


async def screencap(serial: str) -> tuple[bytes | None, str]:
    rc, data, err = await _run_adb(["-s", serial, "exec-out", "screencap", "-p"], timeout=6.0, binary=True)
    if rc == 0 and isinstance(data, bytes) and data.startswith(b"\x89PNG"):
        return data, ""
    return None, err or "Screenshot fehlgeschlagen (Gerät offline oder nicht autorisiert)."


def _check_xiaomi_security_error(err: str) -> str:
    if "INJECT_EVENTS" in err or "SecurityException" in err:
        return (
            "Xiaomi blockiert Touch/Tasten! Bitte in den Entwickleroptionen auf dem Smartphone "
            "'USB-Debugging (Sicherheitseinstellungen)' aktivieren."
        )
    return err


async def is_screen_on(serial: str) -> bool | None:
    rc, power_out, _ = await _run_adb(["-s", serial, "shell", "dumpsys", "power"], timeout=3.0)
    if rc == 0 and isinstance(power_out, str):
        if "mWakefulness=Awake" in power_out or "Display Power: state=ON" in power_out:
            return True
        if (
            "mWakefulness=Asleep" in power_out
            or "mWakefulness=Dozing" in power_out
            or "Display Power: state=OFF" in power_out
        ):
            return False
    return None


async def ensure_awake(serial: str) -> bool:
    """Weckt das Gerät aus dem Standby auf, falls der Bildschirm aus ist. Gibt True zurück, wenn geweckt wurde."""
    awake = await is_screen_on(serial)
    if awake is False:
        await _run_adb(["-s", serial, "shell", "input", "keyevent", "224"], timeout=4.0)
        await asyncio.sleep(0.4)
        return True
    return False


async def unlock_device(serial: str, pin: str = "") -> dict[str, Any]:
    """Weckt das Gerät auf, wischt den Sperrbildschirm hoch und gibt optional eine PIN ein."""
    await ensure_awake(serial)
    rc, size_out, _ = await _run_adb(["-s", serial, "shell", "wm", "size"], timeout=3.0)
    w, h = 1080, 2400
    if rc == 0 and isinstance(size_out, str):
        m = re.search(r"(?:Override|Physical) size:\s*(\d+)x(\d+)", size_out)
        if m:
            w, h = int(m.group(1)), int(m.group(2))

    res_swipe = await swipe(serial, w // 2, int(h * 0.82), w // 2, int(h * 0.25), 260, auto_wake=False)
    if not res_swipe["ok"]:
        return res_swipe

    if pin.strip():
        await asyncio.sleep(0.45)
        res_txt = await send_text(serial, pin.strip())
        if not res_txt["ok"]:
            return res_txt
        await asyncio.sleep(0.15)
        res_enter = await keyevent(serial, 66)
        return res_enter
    return {"ok": True}


async def tap(serial: str, x: int, y: int, auto_wake: bool = True) -> dict[str, Any]:
    if auto_wake:
        await ensure_awake(serial)
    rc, out, err = await _run_adb(["-s", serial, "shell", "input", "tap", str(x), str(y)], timeout=4.0)
    return {"ok": rc == 0, "error": _check_xiaomi_security_error(err or str(out)) if rc != 0 else ""}


async def swipe(
    serial: str, x1: int, y1: int, x2: int, y2: int, duration_ms: int = 250, auto_wake: bool = True
) -> dict[str, Any]:
    if auto_wake:
        await ensure_awake(serial)
    rc, out, err = await _run_adb(
        ["-s", serial, "shell", "input", "swipe", str(x1), str(y1), str(x2), str(y2), str(duration_ms)],
        timeout=5.0,
    )
    return {"ok": rc == 0, "error": _check_xiaomi_security_error(err or str(out)) if rc != 0 else ""}


async def keyevent(serial: str, keycode: str | int) -> dict[str, Any]:
    rc, out, err = await _run_adb(["-s", serial, "shell", "input", "keyevent", str(keycode)], timeout=4.0)
    return {"ok": rc == 0, "error": _check_xiaomi_security_error(err or str(out)) if rc != 0 else ""}


async def send_text(serial: str, text: str) -> dict[str, Any]:
    # Android `input text` braucht %s für Leerzeichen und Escaping für Shell-Sonderzeichen
    escaped = (
        text.replace("\\", "\\\\")
        .replace(" ", "%s")
        .replace('"', '\\"')
        .replace("'", "\\'")
        .replace("&", "\\&")
        .replace("|", "\\|")
        .replace(";", "\\;")
        .replace("(", "\\(")
        .replace(")", "\\)")
        .replace("<", "\\<")
        .replace(">", "\\>")
    )
    rc, out, err = await _run_adb(["-s", serial, "shell", "input", "text", escaped], timeout=5.0)
    return {"ok": rc == 0, "error": _check_xiaomi_security_error(err or str(out)) if rc != 0 else ""}


async def list_packages(serial: str) -> list[str]:
    rc, out, _ = await _run_adb(["-s", serial, "shell", "pm", "list", "packages", "-3"], timeout=6.0)
    if rc != 0 or not isinstance(out, str):
        return []
    pkgs = [line.replace("package:", "").strip() for line in out.splitlines() if line.startswith("package:")]
    return sorted(pkgs)


async def launch_package(serial: str, package: str) -> dict[str, Any]:
    rc, out, err = await _run_adb(
        ["-s", serial, "shell", "monkey", "-p", package, "-c", "android.intent.category.LAUNCHER", "1"],
        timeout=6.0,
    )
    return {"ok": rc == 0, "message": f"{out} {err}".strip()}


def _parse_bounds(bounds_str: str) -> tuple[int, int, int, int] | None:
    m = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", bounds_str or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))


async def get_ui_tree(serial: str) -> dict[str, Any]:
    """Liest den semantischen UI-Baum über uiautomator dump aus (ideal für Agenten)."""
    rc, out, err = await _run_adb(
        ["-s", serial, "shell", "uiautomator dump /sdcard/lan_hub_ui.xml && cat /sdcard/lan_hub_ui.xml"],
        timeout=8.0,
    )
    if rc != 0 or not isinstance(out, str) or "<hierarchy" not in out:
        return {"ok": False, "elements": [], "error": err or str(out) or "UI-Dump fehlgeschlagen"}

    xml_start = out.find("<hierarchy")
    xml_text = out[xml_start:]
    elements: list[dict[str, Any]] = []
    try:
        root = ET.fromstring(xml_text)
        for node in root.iter("node"):
            text = (node.attrib.get("text") or "").strip()
            desc = (node.attrib.get("content-desc") or "").strip()
            res_id = (node.attrib.get("resource-id") or "").strip()
            clickable = node.attrib.get("clickable") == "true"
            bounds = _parse_bounds(node.attrib.get("bounds", ""))
            if not bounds:
                continue
            if not (text or desc or clickable):
                continue
            x1, y1, x2, y2 = bounds
            if x2 <= x1 or y2 <= y1:
                continue
            elements.append({
                "text": text,
                "content_desc": desc,
                "resource_id": res_id,
                "class": node.attrib.get("class", ""),
                "clickable": clickable,
                "bounds": [x1, y1, x2, y2],
                "center": [(x1 + x2) // 2, (y1 + y2) // 2],
            })
    except ET.ParseError as exc:
        return {"ok": False, "elements": [], "error": f"XML-Fehler: {exc}"}

    return {"ok": True, "count": len(elements), "elements": elements}


async def tap_element(serial: str, query: str) -> dict[str, Any]:
    """Findet ein UI-Element anhand von Text, Beschreibung oder ID und tippt darauf."""
    tree = await get_ui_tree(serial)
    if not tree.get("ok"):
        return tree
    q = query.strip().lower()
    for elem in tree["elements"]:
        hay = f"{elem['text']} {elem['content_desc']} {elem['resource_id']}".lower()
        if q in hay:
            cx, cy = elem["center"]
            res = await tap(serial, cx, cy, auto_wake=True)
            res["matched"] = elem
            return res
    return {"ok": False, "error": f"Kein Element gefunden für '{query}'"}


async def run_macro(serial: str, steps: list[dict[str, Any]]) -> dict[str, Any]:
    """Führt eine Sequenz von Agenten-/Steuerungsschritten auf dem Gerät aus."""
    results: list[dict[str, Any]] = []
    for idx, step in enumerate(steps):
        action = str(step.get("action", "")).lower()
        res: dict[str, Any] = {"step": idx, "action": action, "ok": True}
        if action == "wake":
            await ensure_awake(serial)
        elif action == "unlock":
            res = await unlock_device(serial, str(step.get("pin", "")))
        elif action == "wait":
            ms = min(15000, max(50, int(step.get("ms", 500))))
            await asyncio.sleep(ms / 1000.0)
        elif action == "tap":
            res = await tap(serial, int(step["x"]), int(step["y"]))
        elif action == "tap_text":
            res = await tap_element(serial, str(step.get("query", "")))
        elif action == "swipe":
            res = await swipe(
                serial,
                int(step["x1"]),
                int(step["y1"]),
                int(step["x2"]),
                int(step["y2"]),
                int(step.get("duration_ms", 250)),
            )
        elif action == "text":
            res = await send_text(serial, str(step.get("text", "")))
        elif action == "key":
            res = await keyevent(serial, step["keycode"])
        elif action == "launch":
            res = await launch_package(serial, str(step.get("package", "")))
        else:
            res = {"ok": False, "error": f"Unbekannte Aktion: {action}"}

        results.append(res)
        if not res.get("ok", True):
            return {"ok": False, "results": results, "failed_step": idx}
    return {"ok": True, "results": results}


async def start_scrcpy(serial: str, no_audio: bool = False) -> dict[str, Any]:
    if not is_scrcpy_installed():
        return {"ok": False, "error": "scrcpy ist nicht installiert (sudo pacman -S scrcpy)."}
    existing = _scrcpy_procs.get(serial)
    if existing and existing.returncode is None:
        return {"ok": True, "message": "scrcpy läuft bereits für dieses Gerät.", "pid": existing.pid}

    args = ["scrcpy", "-s", serial, "--window-title", f"Xiaomi Remote ({serial})"]

    env = os.environ.copy()
    # Unter Wayland kein X11-DISPLAY erzwingen; nur als Fallback ohne Session-Variablen setzen
    if not env.get("WAYLAND_DISPLAY") and not env.get("DISPLAY"):
        env["DISPLAY"] = ":0"
    proc = await asyncio.create_subprocess_exec(
        *args,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        env=env,
    )
    _scrcpy_procs[serial] = proc
    await asyncio.sleep(0.6)
    if proc.returncode is not None:
        err = (await proc.stderr.read()).decode(errors="replace").strip() if proc.stderr else ""
        return {"ok": False, "error": err or f"scrcpy beendet (Code {proc.returncode})"}
    return {"ok": True, "message": "scrcpy 60-FPS Fenster gestartet.", "pid": proc.pid}


async def stop_scrcpy(serial: str) -> dict[str, Any]:
    proc = _scrcpy_procs.get(serial)
    if proc and proc.returncode is None:
        proc.terminate()
        return {"ok": True, "message": "scrcpy gestoppt."}
    return {"ok": True, "message": "Kein aktives scrcpy-Fenster."}
