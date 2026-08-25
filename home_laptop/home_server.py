#!/usr/bin/env python3
"""Home Laptop Vault Server for USB Arcade Trader."""

from __future__ import annotations

import base64
import hashlib
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "server_data"
PUBLIC_DIR = DATA_DIR / "public"
PRIVATE_DIR = DATA_DIR / "private"
TRADES_DIR = DATA_DIR / "trades"
CONFIG_FILE = APP_DIR / "home_server_config.json"
DEFAULT_MASTER_KEY = "change-me-master-key"
HOST = "0.0.0.0"
PORT = 8765


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def ensure_dirs() -> None:
    for directory in (PUBLIC_DIR, PRIVATE_DIR, TRADES_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_config() -> dict[str, str]:
    if not CONFIG_FILE.exists():
        config = {"master_key_hash": hash_key(DEFAULT_MASTER_KEY)}
        CONFIG_FILE.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        return config
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def unique_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / Path(filename).name
    if not destination.exists():
        return destination
    counter = 1
    while True:
        candidate = directory / f"{destination.stem}_{counter}{destination.suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def files_for(category: str) -> list[str]:
    directories = {"public": PUBLIC_DIR, "private": PRIVATE_DIR, "trades": TRADES_DIR}
    return sorted(path.name for path in directories[category].iterdir() if path.is_file())


def file_path(category: str, name: str) -> Path:
    directories = {"public": PUBLIC_DIR, "private": PRIVATE_DIR, "trades": TRADES_DIR}
    candidate = directories[category] / Path(name).name
    if not candidate.is_file():
        raise FileNotFoundError(name)
    return candidate


class VaultHandler(BaseHTTPRequestHandler):
    config: dict[str, str] = {}

    def log_message(self, format: str, *args: object) -> None:
        print(f"{self.client_address[0]} - {format % args}")

    def send_json(self, payload: dict[str, object], status: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self) -> dict[str, object]:
        length = int(self.headers.get("Content-Length", "0"))
        if length == 0:
            return {}
        return json.loads(self.rfile.read(length).decode("utf-8"))

    def require_master(self, payload: dict[str, object]) -> bool:
        master_key = str(payload.get("master_key", ""))
        return hash_key(master_key) == self.config["master_key_hash"]

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        if path == "/api/public":
            self.send_json({"public": files_for("public")})
            return
        if path == "/api/health":
            self.send_json({"ok": True, "name": "Home Laptop Vault"})
            return
        self.send_json({"error": "not found"}, 404)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        payload = self.read_json()
        if path == "/api/trade":
            reward = str(payload.get("reward", ""))
            filename = str(payload.get("filename", "trade.bin"))
            data = base64.b64decode(str(payload.get("data_b64", "")))
            unique_path(TRADES_DIR, filename).write_bytes(data)
            reward_path = file_path("public", reward)
            self.send_json({"filename": reward_path.name, "data_b64": base64.b64encode(reward_path.read_bytes()).decode("ascii")})
            return
        if path == "/api/master/list":
            if not self.require_master(payload):
                self.send_json({"error": "bad master key"}, 403)
                return
            self.send_json({"public": files_for("public"), "private": files_for("private"), "trades": files_for("trades")})
            return
        if path == "/api/master/download":
            if not self.require_master(payload):
                self.send_json({"error": "bad master key"}, 403)
                return
            category = str(payload.get("category", ""))
            name = str(payload.get("name", ""))
            selected = file_path(category, name)
            self.send_json({"filename": selected.name, "data_b64": base64.b64encode(selected.read_bytes()).decode("ascii")})
            return
        if path == "/api/master/upload":
            if not self.require_master(payload):
                self.send_json({"error": "bad master key"}, 403)
                return
            category = str(payload.get("category", "public"))
            directory = PUBLIC_DIR if category == "public" else PRIVATE_DIR
            filename = str(payload.get("filename", "upload.bin"))
            data = base64.b64decode(str(payload.get("data_b64", "")))
            saved = unique_path(directory, filename)
            saved.write_bytes(data)
            self.send_json({"saved": saved.name})
            return
        self.send_json({"error": "not found"}, 404)


def main() -> None:
    ensure_dirs()
    VaultHandler.config = load_config()
    print(f"Home Laptop Vault Server running on http://{HOST}:{PORT}")
    print(f"Put public rewards in: {PUBLIC_DIR}")
    print(f"Put master-only files in: {PRIVATE_DIR}")
    print(f"Trade-ins are saved in: {TRADES_DIR}")
    ThreadingHTTPServer((HOST, PORT), VaultHandler).serve_forever()


if __name__ == "__main__":
    main()
