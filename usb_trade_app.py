#!/usr/bin/env python3
"""USB File Trader GUI.

A small offline app intended to live on a USB drive. Normal users can trade one
file into the vault for a copy of one available public file. Users with the
master key can import files and export any stored file.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from typing import Literal

APP_DIR = Path(__file__).resolve().parent
VAULT_DIR = APP_DIR / "vault"
PUBLIC_STORE_DIR = VAULT_DIR / "public_store"
PRIVATE_STORE_DIR = VAULT_DIR / "private_store"
TRADES_DIR = VAULT_DIR / "trades"
EXPORTS_DIR = APP_DIR / "exports"
CONFIG_FILE = APP_DIR / "usb_trade_config.json"
DEFAULT_MASTER_KEY = "change-me-master-key"
BLOCK_SIZE = 32
StoreKind = Literal["public", "private"]


@dataclass(frozen=True)
class Config:
    master_key_hash: str
    public_file_key: str
    private_file_key: str


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make_config(master_key: str = DEFAULT_MASTER_KEY) -> Config:
    return Config(
        master_key_hash=hash_key(master_key),
        public_file_key=secrets.token_hex(32),
        private_file_key=secrets.token_hex(32),
    )


def load_config() -> Config:
    if not CONFIG_FILE.exists():
        config = make_config()
        save_config(config)
        return config

    raw = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    changed = False
    if "public_file_key" not in raw:
        raw["public_file_key"] = secrets.token_hex(32)
        changed = True
    if "private_file_key" not in raw:
        raw["private_file_key"] = secrets.token_hex(32)
        changed = True
    config = Config(
        master_key_hash=raw["master_key_hash"],
        public_file_key=raw["public_file_key"],
        private_file_key=raw["private_file_key"],
    )
    if changed:
        save_config(config)
    return config


def save_config(config: Config) -> None:
    CONFIG_FILE.write_text(json.dumps(config.__dict__, indent=2) + "\n", encoding="utf-8")


def ensure_dirs() -> None:
    for directory in (PUBLIC_STORE_DIR, PRIVATE_STORE_DIR, TRADES_DIR, EXPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def stream_bytes(key: bytes, nonce: bytes, length: int) -> bytes:
    chunks: list[bytes] = []
    counter = 0
    while sum(len(chunk) for chunk in chunks) < length:
        counter_bytes = counter.to_bytes(8, "big")
        chunks.append(hashlib.sha256(key + nonce + counter_bytes).digest())
        counter += 1
    return b"".join(chunks)[:length]


def xor_crypt(data: bytes, key_text: str, nonce: bytes) -> bytes:
    key = hashlib.sha256(key_text.encode("utf-8")).digest()
    mask = stream_bytes(key, nonce, len(data))
    return bytes(left ^ right for left, right in zip(data, mask))


def encode_blob(source: Path, store_dir: Path, key_text: str) -> Path:
    payload = source.read_bytes()
    nonce = secrets.token_bytes(BLOCK_SIZE)
    encrypted = xor_crypt(payload, key_text, nonce)
    blob = {
        "name": source.name,
        "nonce": base64.b64encode(nonce).decode("ascii"),
        "data": base64.b64encode(encrypted).decode("ascii"),
    }
    destination = unique_path(store_dir, f"{source.stem}.usbtrade")
    destination.write_text(json.dumps(blob), encoding="utf-8")
    return destination


def decode_blob(blob_path: Path, destination_dir: Path, key_text: str) -> Path:
    blob = json.loads(blob_path.read_text(encoding="utf-8"))
    nonce = base64.b64decode(blob["nonce"])
    encrypted = base64.b64decode(blob["data"])
    payload = xor_crypt(encrypted, key_text, nonce)
    destination = unique_path(destination_dir, blob["name"])
    destination.write_bytes(payload)
    return destination


def unique_path(directory: Path, filename: str) -> Path:
    directory.mkdir(parents=True, exist_ok=True)
    destination = directory / filename
    if not destination.exists():
        return destination

    stem = destination.stem
    suffix = destination.suffix
    counter = 1
    while True:
        candidate = directory / f"{stem}_{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def blob_label(blob_path: Path) -> str:
    blob = json.loads(blob_path.read_text(encoding="utf-8"))
    return str(blob.get("name", blob_path.name))


def blobs_in(store_dir: Path) -> list[Path]:
    return sorted(store_dir.glob("*.usbtrade"))


class UsbTradeApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        ensure_dirs()
        self.config_data = load_config()
        self.title("USB File Trader")
        self.geometry("620x430")
        self.resizable(False, False)
        self.public_files = tk.StringVar(value=[])
        self.all_files = tk.StringVar(value=[])
        self.status = tk.StringVar(value="Ready.")
        self.master_unlocked = False
        self.build_ui()
        self.refresh_lists()

    def build_ui(self) -> None:
        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=12, pady=12)

        trade_tab = ttk.Frame(notebook, padding=12)
        master_tab = ttk.Frame(notebook, padding=12)
        notebook.add(trade_tab, text="Trade")
        notebook.add(master_tab, text="Master")

        ttk.Label(trade_tab, text="Pick a public file, then trade in one of your files to receive a copy.").pack(anchor="w")
        self.public_list = tk.Listbox(trade_tab, listvariable=self.public_files, height=12)
        self.public_list.pack(fill="x", pady=10)
        ttk.Button(trade_tab, text="Trade a file for selected public file", command=self.trade_selected).pack(anchor="w")

        ttk.Label(master_tab, text="Master-key users can import protected files and export anything.").pack(anchor="w")
        button_row = ttk.Frame(master_tab)
        button_row.pack(fill="x", pady=8)
        ttk.Button(button_row, text="Unlock", command=self.unlock_master).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Change key", command=self.change_master_key).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Import public", command=lambda: self.import_file("public")).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Import private", command=lambda: self.import_file("private")).pack(side="left")
        self.all_list = tk.Listbox(master_tab, listvariable=self.all_files, height=11)
        self.all_list.pack(fill="x", pady=10)
        ttk.Button(master_tab, text="Export selected file", command=self.export_selected).pack(anchor="w")

        ttk.Label(self, textvariable=self.status).pack(fill="x", padx=12, pady=(0, 12))

    def refresh_lists(self) -> None:
        self.public_blob_paths = blobs_in(PUBLIC_STORE_DIR)
        self.all_blob_paths = self.public_blob_paths + blobs_in(PRIVATE_STORE_DIR) + blobs_in(TRADES_DIR)
        self.public_files.set([blob_label(path) for path in self.public_blob_paths])
        self.all_files.set([self.describe_blob(path) for path in self.all_blob_paths])

    def describe_blob(self, path: Path) -> str:
        if path.parent == PUBLIC_STORE_DIR:
            prefix = "public"
        elif path.parent == PRIVATE_STORE_DIR:
            prefix = "private"
        else:
            prefix = "trade-in"
        return f"[{prefix}] {blob_label(path)}"

    def selected_public_blob(self) -> Path | None:
        selection = self.public_list.curselection()
        if not selection:
            messagebox.showinfo("Choose a file", "Select a public file first.")
            return None
        return self.public_blob_paths[selection[0]]

    def selected_any_blob(self) -> Path | None:
        selection = self.all_list.curselection()
        if not selection:
            messagebox.showinfo("Choose a file", "Select a file first.")
            return None
        return self.all_blob_paths[selection[0]]

    def trade_selected(self) -> None:
        reward_blob = self.selected_public_blob()
        if reward_blob is None:
            return
        offered_name = filedialog.askopenfilename(title="Choose the file you are trading in")
        if not offered_name:
            return
        offered = Path(offered_name)
        stored_trade = encode_blob(offered, TRADES_DIR, self.config_data.public_file_key)
        exported = decode_blob(reward_blob, EXPORTS_DIR, self.config_data.public_file_key)
        self.status.set(f"Trade accepted: {stored_trade.name}; copied reward to {exported.name}.")
        self.refresh_lists()

    def unlock_master(self) -> bool:
        entered = simpledialog.askstring("Master key", "Enter the master key:", show="*")
        if entered is None:
            return False
        if hash_key(entered) != self.config_data.master_key_hash:
            messagebox.showerror("Locked", "Master key rejected.")
            return False
        self.master_unlocked = True
        self.status.set("Master access unlocked.")
        return True

    def require_master(self) -> bool:
        return self.master_unlocked or self.unlock_master()

    def import_file(self, store_kind: StoreKind) -> None:
        if not self.require_master():
            return
        filename = filedialog.askopenfilename(title=f"Import {store_kind} file")
        if not filename:
            return
        source = Path(filename)
        if store_kind == "public":
            stored = encode_blob(source, PUBLIC_STORE_DIR, self.config_data.public_file_key)
        else:
            stored = encode_blob(source, PRIVATE_STORE_DIR, self.config_data.private_file_key)
        self.status.set(f"Imported protected {store_kind} file: {stored.name}.")
        self.refresh_lists()

    def export_selected(self) -> None:
        if not self.require_master():
            return
        blob_path = self.selected_any_blob()
        if blob_path is None:
            return
        if blob_path.parent == PRIVATE_STORE_DIR:
            key_text = self.config_data.private_file_key
        else:
            key_text = self.config_data.public_file_key
        exported = decode_blob(blob_path, EXPORTS_DIR, key_text)
        self.status.set(f"Exported {exported.name}.")

    def change_master_key(self) -> None:
        if not self.require_master():
            return
        new_key = simpledialog.askstring("New master key", "Enter a new master key:", show="*")
        confirm = simpledialog.askstring("Confirm master key", "Confirm the new master key:", show="*")
        if not new_key or new_key != confirm:
            messagebox.showerror("Key not changed", "New keys did not match, or were empty.")
            return
        self.config_data = Config(
            hash_key(new_key),
            self.config_data.public_file_key,
            self.config_data.private_file_key,
        )
        save_config(self.config_data)
        self.master_unlocked = False
        self.status.set("Master key changed. Unlock again before master actions.")


if __name__ == "__main__":
    UsbTradeApp().mainloop()
