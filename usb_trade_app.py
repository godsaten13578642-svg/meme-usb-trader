#!/usr/bin/env python3
"""USB File Trader

A small offline app intended to live on a USB drive. Normal users can trade one
file into the vault for a copy of one available public file. Users with the
master key can browse and copy any stored file.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

APP_DIR = Path(__file__).resolve().parent
VAULT_DIR = APP_DIR / "vault"
PUBLIC_DIR = VAULT_DIR / "public"
PRIVATE_DIR = VAULT_DIR / "private"
TRADES_DIR = VAULT_DIR / "trades"
EXPORTS_DIR = APP_DIR / "exports"
CONFIG_FILE = APP_DIR / "usb_trade_config.json"
DEFAULT_MASTER_KEY = "change-me-master-key"


@dataclass(frozen=True)
class Config:
    master_key_hash: str


def prompt_key(label: str) -> str:
    """Read a master-key value using visible input for maximum launcher support."""
    return input(f"{label} (typing is visible): ").strip()


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def load_config() -> Config:
    if not CONFIG_FILE.exists():
        config = Config(master_key_hash=hash_key(DEFAULT_MASTER_KEY))
        CONFIG_FILE.write_text(json.dumps(config.__dict__, indent=2) + "\n", encoding="utf-8")
        return config

    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return Config(master_key_hash=raw["master_key_hash"])


def ensure_dirs() -> None:
    for directory in (PUBLIC_DIR, PRIVATE_DIR, TRADES_DIR, EXPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def files_in(directory: Path) -> list[Path]:
    return sorted(path for path in directory.iterdir() if path.is_file())


def choose_file(paths: Iterable[Path], prompt: str) -> Path | None:
    choices = list(paths)
    if not choices:
        print("No files are available.")
        return None

    for index, path in enumerate(choices, 1):
        print(f"{index}. {path.name}")

    while True:
        value = input(prompt).strip()
        if value.lower() in {"q", "quit", "back"}:
            return None
        if value.isdigit() and 1 <= int(value) <= len(choices):
            return choices[int(value) - 1]
        print("Enter a listed number, or q to go back.")


def safe_copy(source: Path, destination_dir: Path) -> Path:
    destination_dir.mkdir(parents=True, exist_ok=True)
    destination = destination_dir / source.name
    if not destination.exists():
        shutil.copy2(source, destination)
        return destination

    stem = source.stem
    suffix = source.suffix
    counter = 1
    while True:
        candidate = destination_dir / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            shutil.copy2(source, candidate)
            return candidate
        counter += 1


def trade_file() -> None:
    print("\nTrade mode: give one file to receive one public file copy.")
    wanted = choose_file(files_in(PUBLIC_DIR), "Choose the file to receive: ")
    if wanted is None:
        return

    offered_text = input("Path to the file you are trading in: ").strip().strip('"')
    offered = Path(offered_text).expanduser()
    if not offered.is_file():
        print("That trade-in file does not exist.")
        return

    stored_trade = safe_copy(offered, TRADES_DIR)
    exported = safe_copy(wanted, EXPORTS_DIR)
    print(f"Accepted trade-in: {stored_trade}")
    print(f"Your copy is ready: {exported}")


def master_mode(config: Config) -> None:
    entered = prompt_key("Master key")
    if hash_key(entered) != config.master_key_hash:
        print("Master key rejected.")
        return

    print("\nMaster access granted. Public, private, and trade-in files are available.")
    all_files = files_in(PUBLIC_DIR) + files_in(PRIVATE_DIR) + files_in(TRADES_DIR)
    selected = choose_file(all_files, "Choose any file to copy out: ")
    if selected is None:
        return

    exported = safe_copy(selected, EXPORTS_DIR)
    print(f"Copied with master access: {exported}")


def change_master_key(config: Config) -> Config:
    current = prompt_key("Current master key")
    if hash_key(current) != config.master_key_hash:
        print("Master key rejected.")
        return config

    new_key = prompt_key("New master key")
    confirm = prompt_key("Confirm new master key")
    if not new_key or new_key != confirm:
        print("New keys did not match, or were empty.")
        return config

    updated = Config(master_key_hash=hash_key(new_key))
    CONFIG_FILE.write_text(json.dumps(updated.__dict__, indent=2) + "\n", encoding="utf-8")
    print("Master key updated.")
    return updated


def main() -> None:
    ensure_dirs()
    config = load_config()
    print("USB File Trader")
    print(f"Put normal reward files in: {PUBLIC_DIR}")
    print(f"Put master-only files in: {PRIVATE_DIR}")
    print(f"Copies are written to: {EXPORTS_DIR}")

    while True:
        print("\n1. Trade a file for a public file")
        print("2. Master key: copy any file")
        print("3. Change master key")
        print("4. Quit")
        choice = input("Choose: ").strip()
        if choice == "1":
            trade_file()
        elif choice == "2":
            master_mode(config)
        elif choice == "3":
            config = change_master_key(config)
        elif choice == "4":
            print("Goodbye.")
            break
        else:
            print("Choose 1, 2, 3, or 4.")


if __name__ == "__main__":
    main()
