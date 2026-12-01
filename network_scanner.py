import asyncio
import ipaddress
import json
import socket
import subprocess
from pathlib import Path
from typing import Any

DEVICES_FILE = Path(__file__).parent / "devices.json"

# Häufige MAC-Präfixe (OUI) für schnelle Geräte-/Herstellererkennung im LAN
OUI_PREFIXES: dict[str, tuple[str, str]] = {
    # Xiaomi
    "00:9E:C8": ("Xiaomi", "smartphone"),
    "04:CF:8C": ("Xiaomi", "smartphone"),
    "14:F6:5A": ("Xiaomi", "smartphone"),
    "18:59:36": ("Xiaomi", "smartphone"),
    "28:6C:07": ("Xiaomi", "smartphone"),
    "34:80:B3": ("Xiaomi", "smartphone"),
    "38:A4:ED": ("Xiaomi", "smartphone"),
    "50:64:2B": ("Xiaomi", "smartphone"),
    "58:44:98": ("Xiaomi", "smartphone"),
    "64:09:80": ("Xiaomi", "smartphone"),
    "64:B4:73": ("Xiaomi", "smartphone"),
    "64:CC:2E": ("Xiaomi", "smartphone"),
    "74:23:44": ("Xiaomi", "smartphone"),
    "78:11:DC": ("Xiaomi", "smartphone"),
    "7C:1D:D9": ("Xiaomi", "smartphone"),
    "8C:BE:BE": ("Xiaomi", "smartphone"),
    "98:FA:E3": ("Xiaomi", "smartphone"),
    "A4:50:46": ("Xiaomi", "smartphone"),
    "B0:E2:35": ("Xiaomi", "smartphone"),
    "C4:0B:CB": ("Xiaomi", "smartphone"),
    "D4:97:0B": ("Xiaomi", "smartphone"),
    "F0:B4:29": ("Xiaomi", "smartphone"),
    "F4:8B:32": ("Xiaomi", "smartphone"),
    "F8:A4:5F": ("Xiaomi", "smartphone"),
    # Apple
    "00:1C:B3": ("Apple", "laptop"),
    "3C:15:C2": ("Apple", "laptop"),
    "A4:83:E7": ("Apple", "laptop"),
    "F0:18:98": ("Apple", "smartphone"),
    # Samsung
    "00:16:32": ("Samsung", "smartphone"),
    "50:01:BB": ("Samsung", "smartphone"),
    "84:25:DB": ("Samsung", "smartphone"),
    "AC:5F:3E": ("Samsung", "smartphone"),
    # Raspberry Pi
    "B8:27:EB": ("Raspberry Pi", "server"),
    "DC:A6:32": ("Raspberry Pi", "server"),
    "E4:5F:01": ("Raspberry Pi", "server"),
    "2C:CF:67": ("Raspberry Pi", "server"),
    # AVM / FRITZ!Box
    "00:04:0E": ("AVM FRITZ!Box", "router"),
    "24:65:11": ("AVM FRITZ!Box", "router"),
    "38:10:D5": ("AVM FRITZ!Box", "router"),
    "44:4E:6D": ("AVM FRITZ!Box", "router"),
    "7C:FF:4D": ("AVM FRITZ!Box", "router"),
    "98:9B:CB": ("AVM FRITZ!Box", "router"),
    "C8:0E:14": ("AVM FRITZ!Box", "router"),
    "E0:28:6D": ("AVM FRITZ!Box", "router"),
    # Intel / Realtek / Laptops
    "00:1B:21": ("Intel", "laptop"),
    "48:51:B7": ("Intel", "laptop"),
    "80:86:F2": ("Intel", "laptop"),
    "D4:3D:7E": ("Micro-Star / PC", "laptop"),
    "00:E0:4C": ("Realtek", "laptop"),
}

COMMON_PORTS: dict[int, str] = {
    22: "SSH",
    80: "HTTP",
    443: "HTTPS",
    5555: "ADB",
    5900: "VNC",
    8080: "HTTP-Alt",
}


def load_saved_devices() -> dict[str, dict[str, Any]]:
    if not DEVICES_FILE.exists():
        return {}
    try:
        return json.loads(DEVICES_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_device_meta(mac_or_ip: str, meta: dict[str, Any]) -> dict[str, dict[str, Any]]:
    data = load_saved_devices()
    existing = data.get(mac_or_ip, {})
    existing.update(meta)
    data[mac_or_ip] = existing
    DEVICES_FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    return data


def get_local_network_info() -> dict[str, Any]:
    """Ermittelt eigene IP, Interface und Default-Gateway."""
    local_ip = "127.0.0.1"
    prefix_len = 24
    interface = ""
    gateway = ""

    try:
        route_out = subprocess.check_output(
            ["ip", "-j", "route", "show", "default"], text=True, timeout=2
        )
        routes = json.loads(route_out)
        if routes:
            gateway = routes[0].get("gateway", "")
            interface = routes[0].get("dev", "")
    except Exception:
        pass

    try:
        addr_out = subprocess.check_output(["ip", "-j", "-4", "addr", "show"], text=True, timeout=2)
        ifaces = json.loads(addr_out)
        for iface in ifaces:
            if iface.get("ifname") == "lo":
                continue
            if interface and iface.get("ifname") != interface:
                continue
            for info in iface.get("addr_info", []):
                if info.get("family") == "inet":
                    local_ip = info.get("local", local_ip)
                    prefix_len = int(info.get("prefixlen", 24))
                    interface = iface.get("ifname", interface)
                    break
    except Exception:
        pass

    return {
        "local_ip": local_ip,
        "prefix_len": prefix_len,
        "interface": interface,
        "gateway": gateway,
    }


def _guess_vendor_and_type(mac: str, hostname: str, ip: str, gateway: str) -> tuple[str, str]:
    if ip == gateway and gateway:
        return ("Router / Gateway", "router")
    if mac:
        prefix = mac.upper()[:8]
        if prefix in OUI_PREFIXES:
            return OUI_PREFIXES[prefix]
        # Prüfe Locally Administered MAC (2. Zeichen ist 2, 6, A oder E -> z.B. Smartphone Random MAC)
        second_char = mac.upper()[1:2]
        if second_char in {"2", "6", "A", "E"}:
            return ("Zufällige MAC (Mobilgerät)", "smartphone")

    low_host = hostname.lower()
    if any(k in low_host for k in ("xiaomi", "redmi", "poco", "mi-", "android", "iphone", "galaxy", "pixel")):
        return ("Smartphone", "smartphone")
    if any(k in low_host for k in ("fritz", "router", "gateway", "unifi", "openwrt")):
        return ("Router", "router")
    if any(k in low_host for k in ("macbook", "laptop", "thinkpad", "desktop", "pc")):
        return ("Laptop / PC", "laptop")
    return ("Unbekannt", "device")


async def _ping_host(ip: str, sem: asyncio.Semaphore) -> tuple[str, bool, float | None]:
    async with sem:
        try:
            proc = await asyncio.create_subprocess_exec(
                "ping", "-c", "1", "-W", "1", ip,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.DEVNULL,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=1.5)
            if proc.returncode == 0:
                text = stdout.decode(errors="ignore")
                latency = None
                for token in text.split():
                    if token.startswith("time="):
                        try:
                            latency = float(token.split("=", 1)[1])
                        except ValueError:
                            pass
                return ip, True, latency
        except Exception:
            pass
        return ip, False, None


async def _check_port(ip: str, port: int) -> int | None:
    try:
        conn = asyncio.open_connection(ip, port)
        reader, writer = await asyncio.wait_for(conn, timeout=0.35)
        writer.close()
        try:
            await writer.wait_closed()
        except Exception:
            pass
        return port
    except Exception:
        return None


async def _scan_ports(ip: str) -> list[dict[str, Any]]:
    tasks = [_check_port(ip, port) for port in COMMON_PORTS]
    results = await asyncio.gather(*tasks)
    return [
        {"port": p, "service": COMMON_PORTS[p]}
        for p in results
        if p is not None
    ]


def _resolve_hostname(ip: str) -> str:
    try:
        name, _, _ = socket.gethostbyaddr(ip)
        return name
    except Exception:
        return ""


def _read_arp_neighbors() -> dict[str, dict[str, str]]:
    neighbors: dict[str, dict[str, str]] = {}
    try:
        out = subprocess.check_output(["ip", "-j", "neigh", "show"], text=True, timeout=2)
        entries = json.loads(out)
        for entry in entries:
            ip = entry.get("dst", "")
            if not ip or ":" in ip:  # nur IPv4
                continue
            mac = entry.get("lladdr", "")
            state = ",".join(entry.get("state", []))
            if state == "FAILED" and not mac:
                continue
            neighbors[ip] = {
                "mac": mac.upper() if mac else "",
                "state": state,
                "dev": entry.get("dev", ""),
            }
    except Exception:
        pass
    return neighbors


def discover_mdns_adb() -> dict[str, list[dict[str, Any]]]:
    """Findet ADB Wireless Debugging Dienste im LAN via avahi-browse."""
    found: dict[str, list[dict[str, Any]]] = {"connect": [], "pairing": []}
    for key, service in [("connect", "_adb-tls-connect._tcp"), ("pairing", "_adb-tls-pairing._tcp")]:
        try:
            out = subprocess.check_output(
                ["avahi-browse", "-rpt", service],
                text=True,
                timeout=2.5,
                stderr=subprocess.DEVNULL,
            )
            for line in out.splitlines():
                if not line.startswith("="):
                    continue
                parts = line.split(";")
                if len(parts) >= 9:
                    # =;iface;proto;name;type;domain;hostname;address;port;txt
                    proto = parts[2]
                    if proto != "IPv4":
                        continue
                    found[key].append({
                        "name": parts[3],
                        "hostname": parts[6],
                        "ip": parts[7],
                        "port": int(parts[8]),
                    })
        except Exception:
            pass
    return found


async def scan_network(active_sweep: bool = True) -> dict[str, Any]:
    net = get_local_network_info()
    local_ip = net["local_ip"]
    gateway = net["gateway"]

    # Bei großen Netzen wie /21 begrenzen wir den aktiven Ping-Sweep auf das /24 um die eigene IP
    # (und falls das Gateway in einem anderen /24 liegt, auch darauf), damit der Scan in ~1.5s fertig ist.
    if active_sweep and local_ip != "127.0.0.1":
        sweep_net = ipaddress.ip_network(f"{local_ip}/24", strict=False)
        targets = [str(ip) for ip in sweep_net.hosts()]
        if gateway and ipaddress.ip_address(gateway) not in sweep_net:
            gw_net = ipaddress.ip_network(f"{gateway}/24", strict=False)
            targets.extend(str(ip) for ip in gw_net.hosts())
        sem = asyncio.Semaphore(64)
        await asyncio.gather(*[_ping_host(ip, sem) for ip in targets])

    neighbors = _read_arp_neighbors()
    # Eigenes Gerät sicherstellen
    if local_ip != "127.0.0.1" and local_ip not in neighbors:
        neighbors[local_ip] = {"mac": "", "state": "LOCAL", "dev": net["interface"]}

    saved = load_saved_devices()

    # Parallel Ping + Portscan + Hostname für bekannte Nachbarn
    ips = sorted(neighbors.keys(), key=lambda x: tuple(int(p) for p in x.split(".")))
    ping_sem = asyncio.Semaphore(32)
    ping_results = await asyncio.gather(*[_ping_host(ip, ping_sem) for ip in ips])
    ping_map = {ip: (alive, lat) for ip, alive, lat in ping_results}

    port_results = await asyncio.gather(*[_scan_ports(ip) for ip in ips])
    port_map = dict(zip(ips, port_results))

    loop = asyncio.get_running_loop()
    hostnames = await asyncio.gather(*[loop.run_in_executor(None, _resolve_hostname, ip) for ip in ips])
    host_map = dict(zip(ips, hostnames))

    devices: list[dict[str, Any]] = []
    for ip in ips:
        n_info = neighbors[ip]
        mac = n_info["mac"]
        alive, latency = ping_map.get(ip, (False, None))
        is_self = ip == local_ip
        if is_self:
            alive = True

        hostname = host_map.get(ip, "")
        vendor, dev_type = _guess_vendor_and_type(mac, hostname, ip, gateway)
        ports = port_map.get(ip, [])
        if any(p["port"] == 5555 for p in ports) and dev_type == "device":
            dev_type = "smartphone"

        meta_key = mac or ip
        custom = saved.get(meta_key) or saved.get(ip) or {}

        devices.append({
            "ip": ip,
            "mac": mac,
            "hostname": hostname,
            "custom_name": custom.get("name", ""),
            "custom_type": custom.get("type", ""),
            "vendor": vendor,
            "device_type": custom.get("type") or ("laptop" if is_self else dev_type),
            "online": alive or n_info["state"] in {"REACHABLE", "DELAY", "LOCAL"},
            "latency_ms": latency,
            "arp_state": n_info["state"],
            "ports": ports,
            "is_self": is_self,
            "is_gateway": ip == gateway,
        })

    # Online-Geräte zuerst
    devices.sort(key=lambda d: (not d["online"], not d["is_self"], tuple(int(p) for p in d["ip"].split("."))))

    return {
        "network": net,
        "devices": devices,
        "mdns_adb": discover_mdns_adb(),
    }


def send_wake_on_lan(mac: str) -> bool:
    clean = mac.replace(":", "").replace("-", "").strip()
    if len(clean) != 12:
        raise ValueError("Ungültige MAC-Adresse")
    magic = bytes.fromhex("FF" * 6 + clean * 16)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(magic, ("255.255.255.255", 9))
    return True
