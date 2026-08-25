#!/usr/bin/env python3
"""Home-laptop Google Drive bridge agent.

Point this at a Google Drive-synced folder. USB clients drop JSON requests there;
this agent answers them using files that stay on the home laptop.
"""

from __future__ import annotations

import base64
import hashlib
import json
import time
from pathlib import Path

APP_DIR = Path(__file__).resolve().parent
HOME_DATA_DIR = APP_DIR / "home_data"
PUBLIC_DIR = HOME_DATA_DIR / "public"
PRIVATE_DIR = HOME_DATA_DIR / "private"
TRADES_DIR = HOME_DATA_DIR / "trades"
CONFIG_FILE = APP_DIR / "home_drive_config.json"
DEFAULT_MASTER_KEY = "change-me-master-key"
POLL_SECONDS = 2


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def ensure_dirs(drive_dir: Path) -> None:
    for directory in (PUBLIC_DIR, PRIVATE_DIR, TRADES_DIR, drive_dir / "requests", drive_dir / "responses"):
        directory.mkdir(parents=True, exist_ok=True)


def load_config() -> dict[str, str]:
    if not CONFIG_FILE.exists():
        config = {"master_key_hash": hash_key(DEFAULT_MASTER_KEY), "remote_screen_url": ""}
        CONFIG_FILE.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
        return config
    return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))


def unique_path(directory: Path, filename: str) -> Path:
    destination = directory / Path(filename).name
    if not destination.exists():
        return destination
    counter = 1
    while True:
        candidate = directory / f"{destination.stem}_{counter}{destination.suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def publish_manifest(drive_dir: Path, config: dict[str, str]) -> None:
    manifest = {
        "public": sorted(path.name for path in PUBLIC_DIR.iterdir() if path.is_file()),
        "remote_screen_url": config.get("remote_screen_url", ""),
    }
    (drive_dir / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def require_master(request: dict[str, object], config: dict[str, str]) -> bool:
    return hash_key(str(request.get("master_key", ""))) == config["master_key_hash"]


def file_response(path: Path) -> dict[str, object]:
    return {"ok": True, "filename": path.name, "data_b64": base64.b64encode(path.read_bytes()).decode("ascii")}


def handle_request(request_path: Path, drive_dir: Path, config: dict[str, str]) -> None:
    request = json.loads(request_path.read_text(encoding="utf-8"))
    request_id = str(request.get("id", request_path.stem))
    response_path = drive_dir / "responses" / f"{request_id}.json"
    action = str(request.get("action", ""))
    try:
        if action == "trade":
            reward = PUBLIC_DIR / Path(str(request["reward"])).name
            trade_name = str(request.get("filename", "trade.bin"))
            trade_data = base64.b64decode(str(request.get("data_b64", "")))
            unique_path(TRADES_DIR, trade_name).write_bytes(trade_data)
            response = file_response(reward)
        elif action == "master_list" and require_master(request, config):
            response = {
                "ok": True,
                "public": sorted(path.name for path in PUBLIC_DIR.iterdir() if path.is_file()),
                "private": sorted(path.name for path in PRIVATE_DIR.iterdir() if path.is_file()),
                "trades": sorted(path.name for path in TRADES_DIR.iterdir() if path.is_file()),
            }
        elif action == "master_download" and require_master(request, config):
            category = str(request.get("category", "public"))
            folders = {"public": PUBLIC_DIR, "private": PRIVATE_DIR, "trades": TRADES_DIR}
            response = file_response(folders[category] / Path(str(request["name"])).name)
        elif action == "master_upload" and require_master(request, config):
            category = str(request.get("category", "public"))
            folder = PUBLIC_DIR if category == "public" else PRIVATE_DIR
            upload_name = str(request.get("filename", "upload.bin"))
            upload_data = base64.b64decode(str(request.get("data_b64", "")))
            saved = unique_path(folder, upload_name)
            saved.write_bytes(upload_data)
            response = {"ok": True, "saved": saved.name}
            publish_manifest(drive_dir, config)
        else:
            response = {"ok": False, "error": "unknown action or bad master key"}
    except Exception as error:
        response = {"ok": False, "error": str(error)}
    response_path.write_text(json.dumps(response, indent=2) + "\n", encoding="utf-8")
    request_path.unlink()


def main() -> None:
    drive_dir = Path(input("Google Drive bridge folder path: ").strip().strip('"')).expanduser()
    ensure_dirs(drive_dir)
    config = load_config()
    print(f"Watching Google Drive bridge folder: {drive_dir}")
    print(f"Home public files: {PUBLIC_DIR}")
    print(f"Home private files: {PRIVATE_DIR}")
    while True:
        publish_manifest(drive_dir, config)
        for request_path in sorted((drive_dir / "requests").glob("*.json")):
            handle_request(request_path, drive_dir, config)
        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
