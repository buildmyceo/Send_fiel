#!/usr/bin/env python3
"""QRDrop — Zero-dependency local Wi-Fi file & text sharing across Mac, PC, iOS, and Android.

Usage:
    python3 qrdrop.py                     # Start server, print QR in terminal, open PC dashboard
    python3 qrdrop.py photo.jpg doc.pdf   # Pre-share files from PC and show Download QR
    python3 qrdrop.py --lock              # Require QR token / 4-digit PIN on mobile devices
    python3 qrdrop.py --dir ~/Desktop     # Save received mobile files to custom folder
"""

from __future__ import annotations

import argparse
import functools
import http.cookies
import http.server
import ipaddress
import json
import mimetypes
import os
import pathlib
import platform
import queue
import re
import secrets
import shutil
import socket
import socketserver
import struct
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import uuid
import webbrowser
import zipfile
import zlib
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Tuple

from qr_gen import qr_to_svg, qr_to_terminal

APP_DIR = pathlib.Path(__file__).resolve().parent
WEB_DIR = APP_DIR / "web"
DEFAULT_PORT = 8765
CHUNK_SIZE = 65536
DOWNLOAD_CHUNK_SIZE = 131072
MAX_UPLOAD_CHUNK_BYTES = 50 * 1024 * 1024


# ---------------------------------------------------------------------------
# Minimal PNG App Icon Generator (pure stdlib zlib + struct)
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=4)
def generate_app_icon_png(size: int) -> bytes:
    """Generate a crisp RGBA PNG app icon of `size x size` pixels."""
    w = h = size
    cx = (w - 1) / 2.0
    cy = (h - 1) / 2.0
    radius = size * 0.22

    # Precompute rounded-rect SDF and sleek transfer/QR glyph
    raw = bytearray()
    for y in range(h):
        raw.append(0)  # PNG filter type 0 (None)
        dy = abs(y - cy) - (h / 2.0 - radius)
        t = y / max(1, h - 1)
        # Signature warm editorial orange (#EE6A1F -> #DF5D14)
        bg_r = int(238 + (223 - 238) * t)
        bg_g = int(106 + (93 - 106) * t)
        bg_b = int(31 + (20 - 31) * t)

        for x in range(w):
            dx = abs(x - cx) - (w / 2.0 - radius)
            outside = (max(dx, 0.0) ** 2 + max(dy, 0.0) ** 2) ** 0.5 + min(max(dx, dy), 0.0) - radius
            alpha = int(max(0.0, min(1.0, 0.5 - outside)) * 255)
            if alpha == 0:
                raw.extend((0, 0, 0, 0))
                continue

            # Normalized coordinates [-1, 1]
            nx = (x - cx) / (size * 0.5)
            ny = (y - cy) / (size * 0.5)

            # White emblem: stylized QR corner brackets + bi-directional arrows
            in_glyph = False
            # Outer QR bracket corners
            ax, ay = abs(nx), abs(ny)
            if 0.42 <= max(ax, ay) <= 0.56 and min(ax, ay) >= 0.22:
                in_glyph = True
            # Up arrow (left side)
            if -0.22 <= nx <= -0.10 and -0.14 <= ny <= 0.28:
                in_glyph = True
            if -0.32 <= ny <= -0.10 and abs(nx + 0.16) <= (ny + 0.32) * 0.95:
                in_glyph = True
            # Down arrow (right side)
            if 0.10 <= nx <= 0.22 and -0.28 <= ny <= 0.14:
                in_glyph = True
            if 0.10 <= ny <= 0.32 and abs(nx - 0.16) <= (0.32 - ny) * 0.95:
                in_glyph = True

            if in_glyph:
                raw.extend((255, 255, 255, alpha))
            else:
                raw.extend((bg_r, bg_g, bg_b, alpha))

    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


# ---------------------------------------------------------------------------
# Network / LAN IP Detection
# ---------------------------------------------------------------------------

def _get_default_route_ip() -> Optional[str]:
    """Return the preferred outbound LAN IPv4 address without sending network traffic."""
    for target in ("10.255.255.255", "192.168.1.1", "8.8.8.8"):
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            sock.connect((target, 1))
            ip = sock.getsockname()[0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                return ip
        except OSError:
            pass
        finally:
            sock.close()
    return None


def _enum_interface_ips() -> List[Tuple[str, str]]:
    """Collect active non-loopback IPv4 interface names and addresses across macOS/Linux/Windows."""
    found: List[Tuple[str, str]] = []
    system = platform.system()

    try:
        if system in ("Darwin", "FreeBSD") or shutil.which("ifconfig"):
            out = subprocess.check_output(["ifconfig"], text=True, stderr=subprocess.DEVNULL, timeout=3)
            iface = "net"
            for line in out.splitlines():
                if line and not line[0].isspace():
                    iface = line.split(":", 1)[0].split()[0]
                m = re.search(r"\binet\s+(\d+\.\d+\.\d+\.\d+)\b", line)
                if m:
                    found.append((iface, m.group(1)))
        elif system == "Linux" and shutil.which("ip"):
            out = subprocess.check_output(["ip", "-4", "-o", "addr", "show"], text=True, stderr=subprocess.DEVNULL, timeout=3)
            for line in out.splitlines():
                parts = line.split()
                if len(parts) >= 4:
                    iface = parts[1]
                    ip = parts[3].split("/", 1)[0]
                    found.append((iface, ip))
        elif system == "Windows":
            out = subprocess.check_output(["ipconfig"], text=True, stderr=subprocess.DEVNULL, timeout=3)
            iface = "Adapter"
            for line in out.splitlines():
                if line and not line[0].isspace() and line.rstrip().endswith(":"):
                    iface = line.rstrip(" :\r\n")
                m = re.search(r"IPv4[^:]*:\s*(\d+\.\d+\.\d+\.\d+)", line)
                if m:
                    found.append((iface, m.group(1)))
    except Exception:
        pass

    # Fallback via hostname resolution
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            found.append(("host", ip))
    except OSError:
        pass

    return found


def detect_lan_endpoints(port: int) -> List[Dict[str, object]]:
    """Return prioritized candidate URLs reachable by phones/PCs on the same Wi-Fi."""
    default_ip = _get_default_route_ip()
    candidates: Dict[str, str] = {}

    if default_ip:
        candidates[default_ip] = "Primary Wi-Fi / LAN"

    virtual_prefixes = ("lo", "utun", "tun", "tap", "docker", "veth", "br-", "virbr", "awdl", "llw", "anpi", "bridge")
    for iface, ip in _enum_interface_ips():
        try:
            addr = ipaddress.IPv4Address(ip)
        except ValueError:
            continue
        if addr.is_loopback or addr.is_link_local or addr.is_multicast:
            continue
        if ip not in candidates:
            low = iface.lower()
            if any(low.startswith(p) for p in virtual_prefixes):
                continue
            label = f"{iface} ({ip})" if iface != "host" else f"LAN ({ip})"
            candidates[ip] = label

    endpoints: List[Dict[str, object]] = []
    # Sort so primary default_ip comes first, then private RFC1918 subnets
    def sort_key(item: Tuple[str, str]) -> Tuple[int, str]:
        ip = item[0]
        if ip == default_ip:
            return (0, ip)
        addr = ipaddress.IPv4Address(ip)
        return (1 if addr.is_private else 2, ip)

    for idx, (ip, label) in enumerate(sorted(candidates.items(), key=sort_key)):
        endpoints.append({
            "id": f"ip_{idx}",
            "host": ip,
            "url": f"http://{ip}:{port}",
            "label": f"{label} · {ip}" if ip == default_ip else label,
            "primary": idx == 0,
            "kind": "ip",
        })

    # Add mDNS .local endpoint (great for installed Home Screen apps across IP changes)
    hostname = socket.gethostname()
    if hostname:
        mdns_host = hostname if hostname.endswith(".local") else f"{hostname}.local"
        endpoints.append({
            "id": "mdns",
            "host": mdns_host,
            "url": f"http://{mdns_host}:{port}",
            "label": f"Auto Name · {mdns_host}",
            "primary": len(endpoints) == 0,
            "kind": "mdns",
        })

    if not endpoints:
        endpoints.append({
            "id": "local",
            "host": "127.0.0.1",
            "url": f"http://127.0.0.1:{port}",
            "label": "Localhost only",
            "primary": True,
            "kind": "local",
        })
    return endpoints


# ---------------------------------------------------------------------------
# Helpers & Data Models
# ---------------------------------------------------------------------------

def sanitize_filename(name: str) -> str:
    """Strip directory traversal and unsafe control characters from uploaded filenames."""
    if not name:
        return "unnamed_file"
    # Handle Windows or POSIX path separators sent by different browsers
    base = name.replace("\\", "/").split("/")[-1]
    base = re.sub(r"[\x00-\x1f\x7f<>:\"|?*]", "_", base).strip()
    base = base.lstrip(".")
    if not base or base in (".", ".."):
        return "unnamed_file"
    return base[:200]


def unique_path(directory: pathlib.Path, filename: str) -> pathlib.Path:
    """Return a non-colliding file path inside `directory`."""
    directory.mkdir(parents=True, exist_ok=True)
    stem = pathlib.Path(filename).stem
    suffix = pathlib.Path(filename).suffix
    candidate = directory / filename
    counter = 1
    while candidate.exists():
        candidate = directory / f"{stem} ({counter}){suffix}"
        counter += 1
    return candidate


def format_bytes(num: int) -> str:
    size = float(num)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024.0 or unit == "TB":
            return f"{size:.1f} {unit}" if unit != "B" else f"{int(size)} B"
        size /= 1024.0
    return f"{num} B"


def open_in_file_manager(path: pathlib.Path) -> bool:
    """Open `path` in Finder (macOS), Explorer (Windows), or xdg-open (Linux)."""
    try:
        system = platform.system()
        if system == "Darwin":
            subprocess.Popen(["open", str(path)])
        elif system == "Windows":
            os.startfile(str(path))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(path)])
        return True
    except Exception:
        return False


def pick_free_port(preferred: int) -> int:
    """Return `preferred` if bindable, else find the next free port."""
    for offset in range(0, 50):
        port = preferred + offset
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("0.0.0.0", 0))
        return s.getsockname()[1]


@dataclass
class SharedItem:
    id: str
    kind: str  # "file" or "text"
    name: str
    size: int
    mime: str
    batch_id: str
    sender_id: str
    sender_name: str
    target: str  # "pc", "all", or specific device_id
    saved_to_pc: bool
    created_at: float
    path: Optional[str] = None
    is_temp: bool = False
    text: Optional[str] = None

    def to_public_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "kind": self.kind,
            "name": self.name,
            "size": self.size,
            "sizeLabel": format_bytes(self.size) if self.kind == "file" else f"{len(self.text or '')} chars",
            "mime": self.mime,
            "batchId": self.batch_id,
            "senderId": self.sender_id,
            "senderName": self.sender_name,
            "target": self.target,
            "savedToPc": self.saved_to_pc,
            "savedPath": self.path if self.saved_to_pc else None,
            "createdAt": self.created_at,
            "text": self.text,
            "downloadUrl": f"/api/files/{self.id}",
            "previewUrl": f"/api/files/{self.id}?inline=1",
        }


@dataclass
class ChunkedUploadSession:
    id: str
    file_name: str
    expected_size: int
    chunk_size: int
    total_chunks: int
    batch_id: str
    target: str
    sender_id: str
    sender_name: str
    save_to_pc: bool
    dest_dir: pathlib.Path
    part_path: pathlib.Path
    received_chunks: set = field(default_factory=set)
    write_lock: threading.Lock = field(default_factory=threading.Lock)


@dataclass
class ConnectedDevice:
    id: str
    name: str
    kind: str  # "ios", "android", "mac", "windows", "linux", "web"
    ip: str
    connected_at: float
    is_host: bool = False

    def to_public_dict(self) -> Dict[str, object]:
        return {
            "id": self.id,
            "name": self.name,
            "kind": self.kind,
            "ip": self.ip,
            "connectedAt": self.connected_at,
            "isHost": self.is_host,
        }


class TunnelManager:
    """Manage an optional cloudflared quick HTTPS tunnel for bypassing LAN/VPN/AP-isolation blocks."""

    def __init__(self, state: "AppState") -> None:
        self.state = state
        self._lock = threading.Lock()
        self._proc: Optional[subprocess.Popen] = None
        self._thread: Optional[threading.Thread] = None

    @staticmethod
    def is_available() -> bool:
        return shutil.which("cloudflared") is not None

    def start(self) -> None:
        if not self.is_available():
            self.state.set_tunnel_state("error", None, "cloudflared is not installed on this PC")
            return
        with self._lock:
            if self._proc and self._proc.poll() is None:
                return
            # Automatically lock with QR token + 4-digit PIN whenever exposing a public tunnel URL
            if not self.state.lock_enabled:
                self.state.set_lock(True)
            self.state.set_tunnel_state("starting", None, None)
            cmd = [
                "cloudflared",
                "tunnel",
                "--no-autoupdate",
                "--url",
                f"http://127.0.0.1:{self.state.port}",
            ]
            self._proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                bufsize=1,
            )
            proc = self._proc
            self._thread = threading.Thread(target=self._watch_output, args=(proc,), daemon=True)
            self._thread.start()

    def _watch_output(self, proc: subprocess.Popen) -> None:
        found_url = None
        try:
            assert proc.stdout is not None
            for line in proc.stdout:
                m = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
                if m:
                    found_url = m.group(0)
                    self.state.set_tunnel_state("active", found_url, None)
            rc = proc.wait()
            with self._lock:
                is_current = self._proc is proc
            if is_current and found_url is None:
                self.state.set_tunnel_state("error", None, f"Tunnel exited (code {rc})")
            elif is_current:
                self.state.set_tunnel_state("off", None, None)
        except Exception as exc:
            self.state.set_tunnel_state("error", None, str(exc))

    def stop(self) -> None:
        with self._lock:
            proc = self._proc
            self._proc = None
        if proc and proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.kill()
        self.state.set_tunnel_state("off", None, None)


class AppState:
    """Thread-safe shared state for connected devices, transfer items, and SSE subscribers."""

    def __init__(
        self,
        host_name: str,
        port: int,
        receive_dir: pathlib.Path,
        temp_dir: pathlib.Path,
        lock_enabled: bool = False,
        pin: Optional[str] = None,
    ) -> None:
        self.lock = threading.RLock()
        self.host_name = host_name
        self.host_os = platform.system()
        self.port = port
        self.receive_dir = receive_dir
        self.receive_dir.mkdir(parents=True, exist_ok=True)
        self.temp_dir = temp_dir
        self.temp_dir.mkdir(parents=True, exist_ok=True)

        self.lock_enabled = lock_enabled
        self.access_token = secrets.token_urlsafe(8)
        self.pin = pin or f"{secrets.randbelow(9000) + 1000}"

        self.tunnel_available = TunnelManager.is_available()
        self.tunnel_status = "off"
        self.tunnel_url: Optional[str] = None
        self.tunnel_error: Optional[str] = None
        self.tunnel_manager: Optional[TunnelManager] = None

        self.items: Dict[str, SharedItem] = {}
        self.item_order: List[str] = []
        self.batch_zips: Dict[str, pathlib.Path] = {}
        self.chunk_uploads: Dict[str, ChunkedUploadSession] = {}
        self.devices: Dict[str, ConnectedDevice] = {}
        self.subscribers: Dict[str, queue.Queue] = {}

    def endpoints(self) -> List[Dict[str, object]]:
        eps = detect_lan_endpoints(self.port)
        with self.lock:
            if self.tunnel_status == "active" and self.tunnel_url:
                eps.insert(0, {
                    "id": "tunnel",
                    "host": urllib.parse.urlparse(self.tunnel_url).netloc,
                    "url": self.tunnel_url,
                    "label": f"HTTPS Tunnel (Works Everywhere) · {self.tunnel_url.removeprefix('https://')}",
                    "primary": True,
                    "kind": "tunnel",
                })
                for idx in range(1, len(eps)):
                    eps[idx]["primary"] = False
        return eps

    def snapshot_info(self, include_secrets: bool = False) -> Dict[str, object]:
        with self.lock:
            endpoints = self.endpoints()
            data: Dict[str, object] = {
                "hostName": self.host_name,
                "hostOs": self.host_os,
                "port": self.port,
                "receiveDir": str(self.receive_dir),
                "lockEnabled": self.lock_enabled,
                "tunnelAvailable": self.tunnel_available,
                "tunnelStatus": self.tunnel_status,
                "tunnelUrl": self.tunnel_url,
                "tunnelError": self.tunnel_error,
                "endpoints": endpoints,
                "primaryUrl": endpoints[0]["url"],
                "devices": [d.to_public_dict() for d in self.devices.values()],
                "items": [self.items[i].to_public_dict() for i in reversed(self.item_order) if i in self.items],
            }
            if include_secrets:
                data["accessToken"] = self.access_token
                data["pin"] = self.pin
            return data

    def set_tunnel_state(self, status: str, url: Optional[str], error: Optional[str]) -> None:
        with self.lock:
            self.tunnel_status = status
            self.tunnel_url = url
            self.tunnel_error = error
            payload = {
                "tunnelAvailable": self.tunnel_available,
                "tunnelStatus": self.tunnel_status,
                "tunnelUrl": self.tunnel_url,
                "tunnelError": self.tunnel_error,
                "lockEnabled": self.lock_enabled,
                "endpoints": self.endpoints(),
            }
        self.broadcast("tunnel_updated", payload)

    def register_subscriber(self, client_id: str, device: ConnectedDevice) -> queue.Queue:
        q: queue.Queue = queue.Queue(maxsize=100)
        with self.lock:
            self.subscribers[client_id] = q
            self.devices[device.id] = device
        self.broadcast("devices", {"devices": self.list_devices()})
        return q

    def unregister_subscriber(self, client_id: str, device_id: str) -> None:
        with self.lock:
            self.subscribers.pop(client_id, None)
            # Only remove device if no other active SSE tab shares the same device_id
            still_present = any(cid.startswith(f"{device_id}::") for cid in self.subscribers)
            if not still_present:
                self.devices.pop(device_id, None)
        self.broadcast("devices", {"devices": self.list_devices()})

    def rename_device(self, device_id: str, new_name: str) -> None:
        clean = re.sub(r"[\x00-\x1f\x7f]", "", new_name).strip()[:48]
        if not clean:
            return
        with self.lock:
            if device_id in self.devices:
                self.devices[device_id].name = clean
        self.broadcast("devices", {"devices": self.list_devices()})

    def list_devices(self) -> List[Dict[str, object]]:
        with self.lock:
            return [d.to_public_dict() for d in self.devices.values()]

    def add_item(self, item: SharedItem) -> Dict[str, object]:
        with self.lock:
            self.items[item.id] = item
            self.item_order.append(item.id)
            self.batch_zips.pop(item.batch_id, None)
            pub = item.to_public_dict()
        self.broadcast("item_added", {"item": pub})
        return pub

    def remove_item(self, item_id: str) -> bool:
        with self.lock:
            item = self.items.pop(item_id, None)
            if not item:
                return False
            self.item_order = [x for x in self.item_order if x != item_id]
            self.batch_zips.pop(item.batch_id, None)
            if item.is_temp and item.path:
                try:
                    os.remove(item.path)
                except OSError:
                    pass
        self.broadcast("item_removed", {"id": item_id})
        return True

    def clear_items(self) -> None:
        with self.lock:
            for item in list(self.items.values()):
                if item.is_temp and item.path:
                    try:
                        os.remove(item.path)
                    except OSError:
                        pass
            self.items.clear()
            self.item_order.clear()
            self.batch_zips.clear()
        self.broadcast("cleared", {})

    def set_lock(self, enabled: bool) -> Dict[str, object]:
        with self.lock:
            self.lock_enabled = enabled
            if enabled:
                self.access_token = secrets.token_urlsafe(8)
                self.pin = f"{secrets.randbelow(9000) + 1000}"
            payload = {
                "lockEnabled": self.lock_enabled,
                "accessToken": self.access_token,
                "pin": self.pin,
            }
        self.broadcast("settings_updated", {"lockEnabled": self.lock_enabled})
        return payload

    def set_receive_dir(self, new_dir: str) -> pathlib.Path:
        resolved = pathlib.Path(new_dir).expanduser().resolve()
        resolved.mkdir(parents=True, exist_ok=True)
        with self.lock:
            self.receive_dir = resolved
        self.broadcast("settings_updated", {"receiveDir": str(resolved)})
        return resolved

    def broadcast(self, event: str, data: Dict[str, object]) -> None:
        msg = f"event: {event}\ndata: {json.dumps(data)}\n\n".encode("utf-8")
        with self.lock:
            subs = list(self.subscribers.items())
        for cid, q in subs:
            try:
                q.put_nowait(msg)
            except queue.Full:
                pass


# ---------------------------------------------------------------------------
# HTTP Request Handler
# ---------------------------------------------------------------------------

def _is_loopback_ip(ip: str) -> bool:
    return ip in ("127.0.0.1", "::1", "::ffff:127.0.0.1")


def _parse_multipart_part(headers_bytes: bytes) -> Tuple[Optional[str], Optional[str]]:
    """Extract form field name and optional filename from multipart headers."""
    text = headers_bytes.decode("utf-8", errors="replace")
    field_name = None
    filename = None
    for line in text.split("\r\n"):
        if line.lower().startswith("content-disposition:"):
            m_name = re.search(r'name="([^"]*)"', line)
            if m_name:
                field_name = m_name.group(1)
            m_file = re.search(r'filename="([^"]*)"', line)
            if m_file:
                filename = m_file.group(1)
            m_ext = re.search(r"filename\*=UTF-8''([^\s;]+)", line, re.IGNORECASE)
            if m_ext:
                filename = urllib.parse.unquote(m_ext.group(1))
    return field_name, filename


class QRDropHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "QRDrop/1.0"

    @property
    def state(self) -> AppState:
        return self.server.app_state  # type: ignore[attr-defined]

    def log_message(self, format: str, *args: object) -> None:
        # Keep terminal quiet so the QR code stays clean and legible
        return

    def _client_ip(self) -> str:
        cf_ip = self.headers.get("CF-Connecting-IP")
        if cf_ip:
            return cf_ip.strip()
        xff = self.headers.get("X-Forwarded-For")
        if xff:
            return xff.split(",", 1)[0].strip()
        return self.client_address[0]

    def _is_host_client(self) -> bool:
        if not _is_loopback_ip(self.client_address[0]):
            return False
        # Never treat requests forwarded through cloudflared / reverse proxies as the PC host
        for hdr in ("CF-Connecting-IP", "Cf-Ray", "X-Forwarded-For", "X-Forwarded-Host", "Forwarded"):
            if self.headers.get(hdr):
                return False
        host = (self.headers.get("Host") or "").split(":", 1)[0].strip("[]").lower()
        if host and host not in ("127.0.0.1", "localhost", "::1"):
            return False
        return True

    def _is_authorized(self, query_params: Dict[str, List[str]]) -> bool:
        if not self.state.lock_enabled or self._is_host_client():
            return True
        token = self.state.access_token
        if query_params.get("k", [None])[0] == token:
            return True
        if self.headers.get("X-Auth-Token") == token:
            return True
        cookie_hdr = self.headers.get("Cookie", "")
        if cookie_hdr:
            c = http.cookies.SimpleCookie()
            try:
                c.load(cookie_hdr)
                if "qrdrop_token" in c and c["qrdrop_token"].value == token:
                    return True
            except Exception:
                pass
        return False

    def _send_bytes(
        self,
        status: int,
        content_type: str,
        body: bytes,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        try:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store" if content_type.startswith("application/json") else "public, max-age=60")
            if extra_headers:
                for k, v in extra_headers.items():
                    self.send_header(k, v)
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _send_json(self, status: int, payload: object, extra_headers: Optional[Dict[str, str]] = None) -> None:
        body = json.dumps(payload).encode("utf-8")
        self._send_bytes(status, "application/json; charset=utf-8", body, extra_headers)

    def _read_json_body(self, max_bytes: int = 1024 * 1024) -> Optional[Dict[str, object]]:
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if length <= 0 or length > max_bytes:
            return None
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
            return data if isinstance(data, dict) else None
        except Exception:
            return None

    def _serve_static_file(self, rel_path: str, content_type: str, no_cache: bool = False) -> None:
        full = (WEB_DIR / rel_path).resolve()
        if not full.is_file() or WEB_DIR.resolve() not in full.parents:
            self._send_bytes(404, "text/plain", b"Not Found")
            return
        data = full.read_bytes()
        headers = {"Cache-Control": "no-cache"} if no_cache else {"Cache-Control": "public, max-age=300"}
        self._send_bytes(200, content_type, data, headers)

    def _serve_file_stream(self, item: SharedItem, inline: bool = False) -> None:
        if item.kind != "file" or not item.path:
            self._send_json(404, {"error": "File not found"})
            return
        fpath = pathlib.Path(item.path)
        if not fpath.is_file():
            self._send_json(404, {"error": "File no longer exists on disk"})
            return

        total_size = fpath.stat().st_size
        start = 0
        end = total_size - 1
        status = 200
        range_hdr = self.headers.get("Range")

        if range_hdr and total_size > 0:
            m = re.match(r"bytes=(\d*)-(\d*)", range_hdr.strip())
            if m:
                s_str, e_str = m.groups()
                if s_str and e_str:
                    start, end = int(s_str), min(int(e_str), total_size - 1)
                elif s_str:
                    start = int(s_str)
                elif e_str:
                    start = max(0, total_size - int(e_str))
                if start > end or start >= total_size:
                    self._send_bytes(416, "text/plain", b"Range Not Satisfiable", {"Content-Range": f"bytes */{total_size}"})
                    return
                status = 206

        content_len = (end - start + 1) if total_size > 0 else 0
        disp_type = "inline" if inline else "attachment"
        ascii_name = item.name.encode("ascii", "ignore").decode("ascii").replace('"', "_") or "download"
        utf8_name = urllib.parse.quote(item.name)

        try:
            self.send_response(status)
            self.send_header("Content-Type", item.mime or "application/octet-stream")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(content_len))
            if status == 206:
                self.send_header("Content-Range", f"bytes {start}-{end}/{total_size}")
            self.send_header("Content-Disposition", f'{disp_type}; filename="{ascii_name}"; filename*=UTF-8\'\'{utf8_name}')
            self.send_header("Cache-Control", "no-store")
            self.end_headers()

            if self.command == "HEAD" or content_len == 0:
                return

            with fpath.open("rb") as f:
                f.seek(start)
                remaining = content_len
                while remaining > 0:
                    buf = f.read(min(DOWNLOAD_CHUNK_SIZE, remaining))
                    if not buf:
                        break
                    self.wfile.write(buf)
                    remaining -= len(buf)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    # -----------------------------------------------------------------------
    # GET / HEAD
    # -----------------------------------------------------------------------

    def do_HEAD(self) -> None:
        self.do_GET()

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        # Public static assets & PWA shell
        if path in ("/", "/index.html"):
            extra = None
            k_val = qs.get("k", [None])[0]
            if self.state.lock_enabled and k_val == self.state.access_token:
                extra = {"Set-Cookie": f"qrdrop_token={k_val}; Path=/; SameSite=Lax"}
            full = (WEB_DIR / "index.html").resolve()
            if full.is_file():
                self._send_bytes(200, "text/html; charset=utf-8", full.read_bytes(), extra)
            else:
                self._send_bytes(404, "text/plain", b"index.html missing")
            return
        if path == "/styles.css":
            self._serve_static_file("styles.css", "text/css; charset=utf-8")
            return
        if path == "/app.js":
            self._serve_static_file("app.js", "application/javascript; charset=utf-8", no_cache=True)
            return
        if path == "/sw.js":
            self._serve_static_file("sw.js", "application/javascript; charset=utf-8", no_cache=True)
            return
        if path == "/manifest.json":
            self._serve_static_file("manifest.json", "application/manifest+json; charset=utf-8", no_cache=True)
            return
        if path in ("/icon-180.png", "/apple-touch-icon.png"):
            self._send_bytes(200, "image/png", generate_app_icon_png(180))
            return
        if path == "/icon-192.png":
            self._send_bytes(200, "image/png", generate_app_icon_png(192))
            return
        if path == "/icon-512.png":
            self._send_bytes(200, "image/png", generate_app_icon_png(512))
            return

        # Offline SVG QR Code endpoint
        if path == "/api/qr.svg":
            text = qs.get("text", [""])[0]
            if not text:
                self._send_json(400, {"error": "Missing text parameter"})
                return
            try:
                svg = qr_to_svg(text, module_size=8, border=4).encode("utf-8")
                self._send_bytes(200, "image/svg+xml; charset=utf-8", svg)
            except ValueError as exc:
                self._send_json(400, {"error": str(exc)})
            return

        # Auth check for protected API endpoints
        if path == "/api/info":
            is_host = self._is_host_client()
            if not self._is_authorized(qs):
                self._send_json(200, {
                    "locked": True,
                    "hostName": self.state.host_name,
                    "hostOs": self.state.host_os,
                    "isHost": False,
                })
                return
            info = self.state.snapshot_info(include_secrets=is_host)
            info["locked"] = False
            info["isHost"] = is_host
            self._send_json(200, info)
            return

        if not self._is_authorized(qs):
            self._send_json(401, {"error": "PIN or QR authorization required"})
            return

        if path == "/api/events":
            device_id = qs.get("deviceId", [f"dev_{uuid.uuid4().hex[:8]}"])[0][:64]
            dev_name = qs.get("name", ["Device"])[0][:48]
            dev_kind = qs.get("kind", ["web"])[0][:24]
            client_id = f"{device_id}::{uuid.uuid4().hex[:6]}"
            device = ConnectedDevice(
                id=device_id,
                name=dev_name,
                kind=dev_kind,
                ip=self._client_ip(),
                connected_at=time.time(),
                is_host=self._is_host_client(),
            )
            q = self.state.register_subscriber(client_id, device)
            try:
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Connection", "close")
                self.send_header("X-Accel-Buffering", "no")
                self.end_headers()

                init_data = self.state.snapshot_info(include_secrets=self._is_host_client())
                init_data["isHost"] = self._is_host_client()
                init_data["yourDeviceId"] = device_id
                self.wfile.write(f"event: init\ndata: {json.dumps(init_data)}\n\n".encode("utf-8"))
                self.wfile.flush()

                while True:
                    try:
                        chunk = q.get(timeout=15)
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    except queue.Empty:
                        self.wfile.write(b": ping\n\n")
                        self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, OSError):
                pass
            finally:
                self.state.unregister_subscriber(client_id, device_id)
                self.close_connection = True
            return

        if path.startswith("/api/files/") or path.startswith("/d/"):
            item_id = path.split("/")[-1]
            with self.state.lock:
                item = self.state.items.get(item_id)
            if not item:
                self._send_json(404, {"error": "File not found"})
                return
            inline = qs.get("inline", ["0"])[0] == "1"
            self._serve_file_stream(item, inline=inline)
            return

        if path.startswith("/api/batch/") and path.endswith("/zip"):
            parts = [p for p in path.split("/") if p]
            if len(parts) != 4:
                self._send_json(404, {"error": "Invalid batch path"})
                return
            batch_id = parts[2]
            with self.state.lock:
                batch_files = [
                    self.state.items[i]
                    for i in self.state.item_order
                    if i in self.state.items and self.state.items[i].batch_id == batch_id and self.state.items[i].kind == "file"
                ]
                cached_zip = self.state.batch_zips.get(batch_id)

            if not batch_files:
                self._send_json(404, {"error": "No files in batch"})
                return

            if not cached_zip or not cached_zip.is_file():
                zip_path = self.state.temp_dir / f"batch_{sanitize_filename(batch_id)}.zip"
                used_names: Dict[str, int] = {}
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    for it in batch_files:
                        if it.path and os.path.isfile(it.path):
                            arc = it.name
                            if arc in used_names:
                                used_names[arc] += 1
                                stem = pathlib.Path(arc).stem
                                suf = pathlib.Path(arc).suffix
                                arc = f"{stem} ({used_names[arc]}){suf}"
                            else:
                                used_names[arc] = 0
                            zf.write(it.path, arcname=arc)
                with self.state.lock:
                    self.state.batch_zips[batch_id] = zip_path
                cached_zip = zip_path

            zip_item = SharedItem(
                id=f"zip_{batch_id}",
                kind="file",
                name=f"QRDrop_{batch_id[:8]}.zip",
                size=cached_zip.stat().st_size,
                mime="application/zip",
                batch_id=batch_id,
                sender_id="server",
                sender_name="QRDrop",
                target="all",
                saved_to_pc=False,
                created_at=time.time(),
                path=str(cached_zip),
                is_temp=True,
            )
            self._serve_file_stream(zip_item, inline=False)
            return

        self._send_json(404, {"error": "Not found"})

    # -----------------------------------------------------------------------
    # POST / DELETE
    # -----------------------------------------------------------------------

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/auth":
            body = self._read_json_body()
            pin = str((body or {}).get("pin", "")).strip()
            token = str((body or {}).get("token", "")).strip()
            if not self.state.lock_enabled or pin == self.state.pin or token == self.state.access_token:
                self._send_json(
                    200,
                    {"ok": True, "token": self.state.access_token},
                    {"Set-Cookie": f"qrdrop_token={self.state.access_token}; Path=/; SameSite=Lax"},
                )
            else:
                self._send_json(403, {"ok": False, "error": "Incorrect PIN"})
            return

        if not self._is_authorized(qs):
            self._send_json(401, {"error": "Unauthorized"})
            return

        if path == "/api/upload":
            self._handle_upload(qs)
            return

        if path == "/api/upload/init":
            self._handle_chunk_init()
            return

        if path == "/api/upload/chunk":
            self._handle_chunk_part(qs)
            return

        if path == "/api/upload/complete":
            self._handle_chunk_complete()
            return

        if path == "/api/upload/abort":
            self._handle_chunk_abort()
            return

        if path == "/api/text":
            body = self._read_json_body(max_bytes=2 * 1024 * 1024)
            if not body:
                self._send_json(400, {"error": "Invalid JSON body"})
                return
            text = str(body.get("text", "")).strip()
            if not text:
                self._send_json(400, {"error": "Text cannot be empty"})
                return
            sender_id = str(body.get("senderId", "unknown"))[:64]
            sender_name = str(body.get("senderName", "Device"))[:48]
            target = str(body.get("target", "all"))[:64]
            batch_id = str(body.get("batchId") or uuid.uuid4().hex[:10])[:32]
            first_line = text.splitlines()[0][:40]
            item = SharedItem(
                id=uuid.uuid4().hex[:12],
                kind="text",
                name=first_line if len(text) <= 40 else f"{first_line}...",
                size=len(text.encode("utf-8")),
                mime="text/plain",
                batch_id=batch_id,
                sender_id=sender_id,
                sender_name=sender_name,
                target=target,
                saved_to_pc=False,
                created_at=time.time(),
                text=text,
            )
            pub = self.state.add_item(item)
            self._send_json(200, {"ok": True, "item": pub})
            return

        if path == "/api/device/rename":
            body = self._read_json_body()
            if not body:
                self._send_json(400, {"error": "Invalid JSON"})
                return
            dev_id = str(body.get("deviceId", ""))[:64]
            name = str(body.get("name", ""))[:48]
            self.state.rename_device(dev_id, name)
            self._send_json(200, {"ok": True})
            return

        if path == "/api/clear":
            self.state.clear_items()
            self._send_json(200, {"ok": True})
            return

        # Host-only settings & OS actions (restricted to loopback IP!)
        if path == "/api/open-folder":
            if not self._is_host_client():
                self._send_json(403, {"error": "Host-only action"})
                return
            opened = open_in_file_manager(self.state.receive_dir)
            self._send_json(200, {"ok": opened, "path": str(self.state.receive_dir)})
            return

        if path == "/api/tunnel/start":
            if not self._is_host_client():
                self._send_json(403, {"error": "Host-only action"})
                return
            if self.state.tunnel_manager:
                self.state.tunnel_manager.start()
            self._send_json(200, {
                "ok": True,
                "tunnelStatus": self.state.tunnel_status,
                "lockEnabled": self.state.lock_enabled,
                "accessToken": self.state.access_token,
                "pin": self.state.pin,
            })
            return

        if path == "/api/tunnel/stop":
            if not self._is_host_client():
                self._send_json(403, {"error": "Host-only action"})
                return
            if self.state.tunnel_manager:
                self.state.tunnel_manager.stop()
            self._send_json(200, {"ok": True, "tunnelStatus": self.state.tunnel_status})
            return

        if path == "/api/settings":
            if not self._is_host_client():
                self._send_json(403, {"error": "Host-only action"})
                return
            body = self._read_json_body()
            if not body:
                self._send_json(400, {"error": "Invalid JSON"})
                return
            resp: Dict[str, object] = {"ok": True}
            if "lockEnabled" in body:
                resp.update(self.state.set_lock(bool(body["lockEnabled"])))
            if "receiveDir" in body and isinstance(body["receiveDir"], str) and body["receiveDir"].strip():
                try:
                    new_dir = self.state.set_receive_dir(body["receiveDir"].strip())
                    resp["receiveDir"] = str(new_dir)
                except OSError as exc:
                    self._send_json(400, {"error": f"Cannot use folder: {exc}"})
                    return
            self._send_json(200, resp)
            return

        self._send_json(404, {"error": "Not found"})

    def do_DELETE(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        if not self._is_authorized(qs):
            self._send_json(401, {"error": "Unauthorized"})
            return
        if parsed.path.startswith("/api/items/"):
            item_id = parsed.path.split("/")[-1]
            ok = self.state.remove_item(item_id)
            self._send_json(200 if ok else 404, {"ok": ok})
            return
        self._send_json(404, {"error": "Not found"})

    # -----------------------------------------------------------------------
    # Streaming File Upload (Raw Binary + Chunked + Multipart Fallback)
    # -----------------------------------------------------------------------

    def _stream_body_to_file(self, dest_tmp: pathlib.Path) -> int:
        """Stream request body to `dest_tmp` using Content-Length or chunked encoding."""
        te = (self.headers.get("Transfer-Encoding") or "").lower()
        written = 0

        with dest_tmp.open("wb") as out:
            if "chunked" in te:
                while True:
                    line = self.rfile.readline(65536)
                    if not line:
                        break
                    chunk_size_str = line.split(b";", 1)[0].strip()
                    chunk_len = int(chunk_size_str, 16)
                    if chunk_len == 0:
                        # Consume trailing headers
                        while True:
                            trailer = self.rfile.readline(65536)
                            if not trailer or trailer in (b"\r\n", b"\n"):
                                break
                        break
                    remaining = chunk_len
                    while remaining > 0:
                        buf = self.rfile.read(min(CHUNK_SIZE, remaining))
                        if not buf:
                            raise EOFError("Unexpected EOF during chunked upload")
                        out.write(buf)
                        written += len(buf)
                        remaining -= len(buf)
                    self.rfile.read(2)  # Consume CRLF after chunk
            else:
                length = int(self.headers.get("Content-Length", "0"))
                remaining = length
                while remaining > 0:
                    buf = self.rfile.read(min(CHUNK_SIZE, remaining))
                    if not buf:
                        raise EOFError("Unexpected EOF during upload")
                    out.write(buf)
                    written += len(buf)
                    remaining -= len(buf)
        return written

    def _stream_multipart_to_files(self, boundary: bytes, target_dir: pathlib.Path) -> List[Tuple[str, pathlib.Path, int]]:
        """Stream multipart/form-data file parts cleanly without loading huge files into RAM."""
        length = int(self.headers.get("Content-Length", "0"))
        if length <= 0:
            return []
        # Read entire small payloads or stream bounded parts using delimiter scanning
        delim = b"--" + boundary
        results: List[Tuple[str, pathlib.Path, int]] = []
        remaining = length
        buf = b""

        def read_more() -> bool:
            nonlocal remaining, buf
            if remaining <= 0:
                return False
            chunk = self.rfile.read(min(CHUNK_SIZE, remaining))
            if not chunk:
                remaining = 0
                return False
            remaining -= len(chunk)
            buf += chunk
            return True

        # Seek initial boundary
        while delim not in buf:
            if not read_more():
                return results
        idx = buf.index(delim) + len(delim)
        buf = buf[idx:]

        while True:
            while len(buf) < 2 and read_more():
                pass
            if buf.startswith(b"--"):
                break
            if buf.startswith(b"\r\n"):
                buf = buf[2:]

            # Read part headers
            while b"\r\n\r\n" not in buf:
                if not read_more():
                    return results
            hdr_end = buf.index(b"\r\n\r\n")
            hdr_bytes = buf[:hdr_end]
            buf = buf[hdr_end + 4 :]
            _, raw_filename = _parse_multipart_part(hdr_bytes)

            next_marker = b"\r\n" + delim
            if raw_filename:
                safe_name = sanitize_filename(raw_filename)
                tmp_path = target_dir / f".tmp_{uuid.uuid4().hex}"
                size = 0
                try:
                    with tmp_path.open("wb") as out:
                        while True:
                            pos = buf.find(next_marker)
                            if pos != -1:
                                out.write(buf[:pos])
                                size += pos
                                buf = buf[pos + len(next_marker) :]
                                break
                            # Keep tail bytes in case marker spans chunks
                            keep = len(next_marker)
                            if len(buf) > keep:
                                flush_n = len(buf) - keep
                                out.write(buf[:flush_n])
                                size += flush_n
                                buf = buf[flush_n:]
                            if not read_more():
                                raise EOFError("Incomplete multipart upload")
                    final_path = unique_path(target_dir, safe_name)
                    os.replace(tmp_path, final_path)
                    results.append((safe_name, final_path, size))
                except Exception:
                    tmp_path.unlink(missing_ok=True)
                    raise
            else:
                # Non-file field: discard until next boundary
                while True:
                    pos = buf.find(next_marker)
                    if pos != -1:
                        buf = buf[pos + len(next_marker) :]
                        break
                    if len(buf) > len(next_marker):
                        buf = buf[-len(next_marker) :]
                    if not read_more():
                        return results
        return results

    def _handle_upload(self, qs: Dict[str, List[str]]) -> None:
        target = (self.headers.get("X-Target") or qs.get("target", ["pc"])[0])[:64]
        sender_id = (self.headers.get("X-Sender-Id") or qs.get("senderId", ["unknown"])[0])[:64]
        sender_name = urllib.parse.unquote(self.headers.get("X-Sender-Name") or qs.get("senderName", ["Device"])[0])[:48]
        batch_id = (self.headers.get("X-Batch-Id") or qs.get("batchId", [uuid.uuid4().hex[:10]])[0])[:32]
        save_hdr = (self.headers.get("X-Save-To-PC") or qs.get("saveToPc", [""])[0]).lower()

        save_to_pc = (save_hdr == "true") or (save_hdr != "false" and target in ("pc", "all") and not self._is_host_client())
        dest_dir = self.state.receive_dir if save_to_pc else self.state.temp_dir
        dest_dir.mkdir(parents=True, exist_ok=True)

        ctype = self.headers.get("Content-Type", "")
        created_items: List[Dict[str, object]] = []

        if "multipart/form-data" in ctype.lower():
            m = re.search(r"boundary=([^;\s]+)", ctype)
            if not m:
                self._send_json(400, {"error": "Missing multipart boundary"})
                return
            boundary = m.group(1).strip('"').encode("ascii")
            try:
                uploaded = self._stream_multipart_to_files(boundary, dest_dir)
            except Exception as exc:
                self.close_connection = True
                self._send_json(400, {"error": f"Upload failed: {exc}"})
                return
            for name, final_path, size in uploaded:
                mime, _ = mimetypes.guess_type(name)
                item = SharedItem(
                    id=uuid.uuid4().hex[:12],
                    kind="file",
                    name=name,
                    size=size,
                    mime=mime or "application/octet-stream",
                    batch_id=batch_id,
                    sender_id=sender_id,
                    sender_name=sender_name,
                    target=target,
                    saved_to_pc=save_to_pc,
                    created_at=time.time(),
                    path=str(final_path),
                    is_temp=not save_to_pc,
                )
                created_items.append(self.state.add_item(item))
        else:
            raw_name = urllib.parse.unquote(self.headers.get("X-File-Name") or qs.get("name", ["file"])[0])
            safe_name = sanitize_filename(raw_name)
            tmp_path = dest_dir / f".tmp_{uuid.uuid4().hex}"
            try:
                size = self._stream_body_to_file(tmp_path)
                final_path = unique_path(dest_dir, safe_name)
                os.replace(tmp_path, final_path)
            except Exception as exc:
                tmp_path.unlink(missing_ok=True)
                self.close_connection = True
                self._send_json(400, {"error": f"Upload failed: {exc}"})
                return

            mime, _ = mimetypes.guess_type(safe_name)
            item = SharedItem(
                id=uuid.uuid4().hex[:12],
                kind="file",
                name=safe_name,
                size=size,
                mime=mime or "application/octet-stream",
                batch_id=batch_id,
                sender_id=sender_id,
                sender_name=sender_name,
                target=target,
                saved_to_pc=save_to_pc,
                created_at=time.time(),
                path=str(final_path),
                is_temp=not save_to_pc,
            )
            created_items.append(self.state.add_item(item))

        self._send_json(200, {"ok": True, "items": created_items, "batchId": batch_id})

    # -----------------------------------------------------------------------
    # Chunked Upload Endpoints (Bypasses 100 MB Proxy/Tunnel Body Limits)
    # -----------------------------------------------------------------------

    def _handle_chunk_init(self) -> None:
        body = self._read_json_body(max_bytes=65536)
        if not body:
            self._send_json(400, {"error": "Invalid JSON body"})
            return

        raw_name = str(body.get("fileName") or "file")
        safe_name = sanitize_filename(raw_name)
        try:
            file_size = int(body.get("fileSize", -1))
            chunk_size = int(body.get("chunkSize", 0))
            total_chunks = int(body.get("totalChunks", 0))
        except (TypeError, ValueError):
            self._send_json(400, {"error": "Invalid file size or chunk parameters"})
            return

        if file_size < 0 or chunk_size <= 0 or chunk_size > MAX_UPLOAD_CHUNK_BYTES or total_chunks <= 0:
            self._send_json(400, {"error": "Out-of-range chunk parameters"})
            return
        if file_size == 0:
            if total_chunks != 1:
                self._send_json(400, {"error": "Empty file must have 1 chunk"})
                return
        elif not ((total_chunks - 1) * chunk_size < file_size <= total_chunks * chunk_size):
            self._send_json(400, {"error": "Chunk count does not match fileSize"})
            return

        target = str(body.get("target") or "pc")[:64]
        sender_id = str(body.get("senderId") or "unknown")[:64]
        sender_name = str(body.get("senderName") or "Device")[:48]
        batch_id = str(body.get("batchId") or uuid.uuid4().hex[:10])[:32]
        save_flag = body.get("saveToPc")
        if isinstance(save_flag, bool):
            save_to_pc = save_flag
        else:
            save_to_pc = target in ("pc", "all") and not self._is_host_client()

        dest_dir = self.state.receive_dir if save_to_pc else self.state.temp_dir
        dest_dir.mkdir(parents=True, exist_ok=True)
        upload_id = uuid.uuid4().hex
        part_path = dest_dir / f".part_{upload_id}"
        part_path.write_bytes(b"")

        session = ChunkedUploadSession(
            id=upload_id,
            file_name=safe_name,
            expected_size=file_size,
            chunk_size=chunk_size,
            total_chunks=total_chunks,
            batch_id=batch_id,
            target=target,
            sender_id=sender_id,
            sender_name=sender_name,
            save_to_pc=save_to_pc,
            dest_dir=dest_dir,
            part_path=part_path,
        )
        with self.state.lock:
            self.state.chunk_uploads[upload_id] = session
        self._send_json(200, {"ok": True, "uploadId": upload_id})

    def _handle_chunk_part(self, qs: Dict[str, List[str]]) -> None:
        upload_id = (self.headers.get("X-Upload-Id") or qs.get("uploadId", [""])[0]).strip()
        try:
            index = int(self.headers.get("X-Chunk-Index") or qs.get("index", ["-1"])[0])
        except ValueError:
            index = -1

        with self.state.lock:
            session = self.state.chunk_uploads.get(upload_id)
        if not session:
            self.close_connection = True
            self._send_json(404, {"error": "Upload session not found"})
            return
        if index < 0 or index >= session.total_chunks:
            self.close_connection = True
            self._send_json(400, {"error": "Invalid chunk index"})
            return

        if session.expected_size == 0:
            expected_len = 0
        elif index < session.total_chunks - 1:
            expected_len = session.chunk_size
        else:
            expected_len = session.expected_size - index * session.chunk_size

        try:
            body_len = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            body_len = -1

        if body_len != expected_len or body_len > MAX_UPLOAD_CHUNK_BYTES:
            self.close_connection = True
            self._send_json(400, {"error": f"Expected {expected_len} bytes for chunk {index}, got {body_len}"})
            return

        offset = index * session.chunk_size
        written = 0
        try:
            with session.write_lock:
                with session.part_path.open("r+b") as out:
                    out.seek(offset)
                    remaining = body_len
                    while remaining > 0:
                        buf = self.rfile.read(min(CHUNK_SIZE, remaining))
                        if not buf:
                            raise EOFError("Unexpected EOF during chunk upload")
                        out.write(buf)
                        written += len(buf)
                        remaining -= len(buf)
            if written != expected_len:
                raise EOFError("Incomplete chunk received")
            with session.write_lock:
                session.received_chunks.add(index)
                rec_count = len(session.received_chunks)
        except Exception as exc:
            self.close_connection = True
            self._send_json(400, {"error": f"Chunk failed: {exc}"})
            return

        self._send_json(200, {"ok": True, "index": index, "received": rec_count})

    def _handle_chunk_complete(self) -> None:
        body = self._read_json_body(max_bytes=16384)
        upload_id = str((body or {}).get("uploadId") or "").strip()
        with self.state.lock:
            session = self.state.chunk_uploads.get(upload_id)
        if not session:
            self._send_json(404, {"error": "Upload session not found"})
            return

        with session.write_lock:
            if len(session.received_chunks) != session.total_chunks:
                self._send_json(400, {
                    "error": f"Missing chunks ({len(session.received_chunks)}/{session.total_chunks})"
                })
                return
            actual_size = session.part_path.stat().st_size if session.part_path.is_file() else -1
            if actual_size != session.expected_size:
                self._send_json(400, {
                    "error": f"Size mismatch ({actual_size} != {session.expected_size})"
                })
                return
            final_path = unique_path(session.dest_dir, session.file_name)
            os.replace(session.part_path, final_path)

        with self.state.lock:
            self.state.chunk_uploads.pop(upload_id, None)

        mime, _ = mimetypes.guess_type(session.file_name)
        item = SharedItem(
            id=uuid.uuid4().hex[:12],
            kind="file",
            name=session.file_name,
            size=session.expected_size,
            mime=mime or "application/octet-stream",
            batch_id=session.batch_id,
            sender_id=session.sender_id,
            sender_name=session.sender_name,
            target=session.target,
            saved_to_pc=session.save_to_pc,
            created_at=time.time(),
            path=str(final_path),
            is_temp=not session.save_to_pc,
        )
        pub = self.state.add_item(item)
        self._send_json(200, {"ok": True, "item": pub, "batchId": session.batch_id})

    def _handle_chunk_abort(self) -> None:
        body = self._read_json_body(max_bytes=16384)
        upload_id = str((body or {}).get("uploadId") or "").strip()
        with self.state.lock:
            session = self.state.chunk_uploads.pop(upload_id, None)
        if session:
            session.part_path.unlink(missing_ok=True)
        self._send_json(200, {"ok": True})


class QRDropServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 64

    def __init__(self, server_address: Tuple[str, int], app_state: AppState) -> None:
        self.app_state = app_state
        super().__init__(server_address, QRDropHandler)


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------

def register_cli_files(state: AppState, file_paths: List[str]) -> Optional[str]:
    """Pre-register local files passed on the command line for immediate QR download."""
    valid_paths = [pathlib.Path(p).expanduser().resolve() for p in file_paths if pathlib.Path(p).expanduser().is_file()]
    if not valid_paths:
        return None
    batch_id = uuid.uuid4().hex[:10]
    for fp in valid_paths:
        mime, _ = mimetypes.guess_type(fp.name)
        item = SharedItem(
            id=uuid.uuid4().hex[:12],
            kind="file",
            name=fp.name,
            size=fp.stat().st_size,
            mime=mime or "application/octet-stream",
            batch_id=batch_id,
            sender_id="pc_cli",
            sender_name=state.host_name,
            target="mobile",
            saved_to_pc=False,
            created_at=time.time(),
            path=str(fp),
            is_temp=False,
        )
        state.add_item(item)
    return batch_id


WELCOME_BANNER_LINES = (
    r"  ____  _____ _   _ ____         _____ ___ _     _____ ",
    r" / ___|| ____| \ | |  _ \       |  ___|_ _| |   | ____|",
    r" \___ \|  _| |  \| | | | |      | |_   | || |   |  _|  ",
    r"  ___) | |___| |\  | |_| |      |  _|  | || |___| |___ ",
    r" |____/|_____|_| \_|____/ _____ |_|   |___|_____|_____|",
    r"                         |_____|                       ",
)

RAINBOW_256 = (39, 45, 51, 50, 49, 48, 84, 118, 154, 190, 226, 220, 214, 208, 203, 205, 171, 135, 99, 75)


def _render_banner_frame(shift: int) -> str:
    n = len(RAINBOW_256)
    sub_color = RAINBOW_256[shift % n]
    out_lines = [f"  \x1b[1m\x1b[38;5;{sub_color}mW E L C O M E   T O\x1b[0m"]
    for row_idx, line in enumerate(WELCOME_BANNER_LINES):
        parts = []
        for col_idx, ch in enumerate(line):
            if ch == " ":
                parts.append(" ")
            else:
                color = RAINBOW_256[(col_idx // 3 + row_idx + shift) % n]
                parts.append(f"\x1b[1m\x1b[38;5;{color}m{ch}\x1b[0m")
        out_lines.append("".join(parts))
    return "\n".join(out_lines)


def print_welcome_banner(animate: bool = True) -> None:
    """Display a big colorful animated WELCOME TO SEND_FILE banner in Terminal."""
    if not sys.stdout.isatty() or not animate:
        print("\n  W E L C O M E   T O")
        print("\n".join(WELCOME_BANNER_LINES))
        return

    total_lines = len(WELCOME_BANNER_LINES) + 1  # subtitle + 6 art lines
    sys.stdout.write("\n\x1b[?25l")
    try:
        for frame in range(10):
            rendered = _render_banner_frame(frame)
            if frame > 0:
                sys.stdout.write(f"\x1b[{total_lines}A\r")
            sys.stdout.write(rendered + "\n")
            sys.stdout.flush()
            time.sleep(0.06)
    finally:
        sys.stdout.write("\x1b[?25h")
        sys.stdout.flush()


def main() -> int:
    parser = argparse.ArgumentParser(description="QRDrop — Local Wi-Fi QR file transfer across PC, Mac, iOS, and Android")
    parser.add_argument("files", nargs="*", help="Optional files to immediately share from PC to mobile via QR")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Server port (default: {DEFAULT_PORT})")
    parser.add_argument("--dir", type=str, default=str(pathlib.Path.home() / "Downloads" / "QRDrop"), help="Folder where files from mobile are saved")
    parser.add_argument("--lock", action="store_true", help="Enable QR access token + 4-digit PIN security")
    parser.add_argument("--pin", type=str, default=None, help="Custom 4-digit PIN when --lock is enabled")
    parser.add_argument("--tunnel", action="store_true", help="Start an HTTPS Cloudflare Quick Tunnel (works across VPN/firewall/5G)")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the PC dashboard in your browser")
    parser.add_argument("--no-anim", action="store_true", help="Disable animated welcome banner")
    args = parser.parse_args()

    if platform.system() == "Windows":
        os.system("")  # Enable ANSI colors in Windows Terminal / cmd

    print_welcome_banner(animate=not args.no_anim)

    port = pick_free_port(args.port)
    host_name = socket.gethostname().removesuffix(".local") or "My PC"
    receive_dir = pathlib.Path(args.dir).expanduser().resolve()
    temp_dir = pathlib.Path(tempfile.mkdtemp(prefix="qrdrop_"))

    state = AppState(
        host_name=host_name,
        port=port,
        receive_dir=receive_dir,
        temp_dir=temp_dir,
        lock_enabled=args.lock or args.tunnel,
        pin=args.pin,
    )
    tunnel_manager = TunnelManager(state)
    state.tunnel_manager = tunnel_manager

    if args.tunnel:
        if not tunnel_manager.is_available():
            print("Warning: --tunnel requested, but 'cloudflared' was not found on PATH.")
        else:
            print("Starting Anywhere HTTPS Tunnel (cloudflared)...")
            tunnel_manager.start()
            deadline = time.time() + 12.0
            while time.time() < deadline and state.tunnel_status == "starting":
                time.sleep(0.2)

    batch_id = register_cli_files(state, args.files)
    server = QRDropServer(("0.0.0.0", port), state)

    endpoints = state.endpoints()
    primary_url = str(endpoints[0]["url"])
    token_param = f"&k={state.access_token}" if state.lock_enabled else ""
    if batch_id:
        qr_url = f"{primary_url}/?mode=receive&batch={batch_id}{token_param}"
        qr_label = f"SCAN ON MOBILE TO DOWNLOAD {len(args.files)} FILE(S)"
    else:
        qr_url = f"{primary_url}/?mode=send{token_param}"
        qr_label = "SCAN ON iPHONE OR ANDROID TO SEND FILES TO THIS PC"

    print("=" * 60)
    print(f"  Send_file (QRDrop) running on {host_name} ({platform.system()})")
    print("=" * 60)
    print(f"  PC Dashboard  : http://127.0.0.1:{port}")
    print(f"  Mobile URL    : {primary_url}")
    print(f"  Save Folder   : {receive_dir}")
    if state.lock_enabled:
        print(f"  PIN Lock      : ENABLED (PIN: {state.pin})")
    print("-" * 60)
    print(f"  {qr_label}")
    print(f"  {qr_url}\n")
    try:
        print(qr_to_terminal(qr_url))
    except Exception:
        pass
    print("\n  Tip: If your phone cannot open the local Wi-Fi IP, click")
    print("       'Use HTTPS Tunnel' in the browser dashboard (or run --tunnel).")
    print("  Press Ctrl+C to stop.\n")

    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(f"http://127.0.0.1:{port}")).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping QRDrop...")
    finally:
        tunnel_manager.stop()
        server.shutdown()
        server.server_close()
        with state.lock:
            for sess in list(state.chunk_uploads.values()):
                sess.part_path.unlink(missing_ok=True)
            state.chunk_uploads.clear()
        shutil.rmtree(temp_dir, ignore_errors=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
