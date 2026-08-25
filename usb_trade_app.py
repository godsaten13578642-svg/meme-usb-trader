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
import random
import secrets
import subprocess
import sys
import tkinter as tk
import webbrowser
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
    remote_desk_target: str = ""


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def make_config(master_key: str = DEFAULT_MASTER_KEY) -> Config:
    return Config(
        master_key_hash=hash_key(master_key),
        public_file_key=secrets.token_hex(32),
        private_file_key=secrets.token_hex(32),
        remote_desk_target="",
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
    if "remote_desk_target" not in raw:
        raw["remote_desk_target"] = ""
        changed = True
    config = Config(
        master_key_hash=raw["master_key_hash"],
        public_file_key=raw["public_file_key"],
        private_file_key=raw["private_file_key"],
        remote_desk_target=raw["remote_desk_target"],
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
    name_payload = source.name.encode("utf-8")
    name_nonce = secrets.token_bytes(BLOCK_SIZE)
    data_nonce = secrets.token_bytes(BLOCK_SIZE)
    encrypted_name = xor_crypt(name_payload, key_text, name_nonce)
    encrypted_data = xor_crypt(payload, key_text, data_nonce)
    blob = {
        "version": 2,
        "name_nonce": base64.b64encode(name_nonce).decode("ascii"),
        "name_data": base64.b64encode(encrypted_name).decode("ascii"),
        "data_nonce": base64.b64encode(data_nonce).decode("ascii"),
        "data": base64.b64encode(encrypted_data).decode("ascii"),
    }
    destination = unique_path(store_dir, f"{secrets.token_hex(12)}.usbtrade")
    destination.write_text(json.dumps(blob), encoding="utf-8")
    return destination


def decode_blob_name(blob: dict[str, str], key_text: str) -> str:
    if blob.get("version") == 2:
        name_nonce = base64.b64decode(blob["name_nonce"])
        encrypted_name = base64.b64decode(blob["name_data"])
        return xor_crypt(encrypted_name, key_text, name_nonce).decode("utf-8")
    return blob.get("name", "download.bin")


def decode_blob(blob_path: Path, destination_dir: Path, key_text: str) -> Path:
    blob = json.loads(blob_path.read_text(encoding="utf-8"))
    if blob.get("version") == 2:
        filename = decode_blob_name(blob, key_text)
        data_nonce = base64.b64decode(blob["data_nonce"])
        encrypted = base64.b64decode(blob["data"])
        payload = xor_crypt(encrypted, key_text, data_nonce)
    else:
        filename = blob["name"]
        nonce = base64.b64decode(blob["nonce"])
        encrypted = base64.b64decode(blob["data"])
        payload = xor_crypt(encrypted, key_text, nonce)
    destination = unique_path(destination_dir, filename)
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


def blob_label(blob_path: Path, key_text: str) -> str:
    blob = json.loads(blob_path.read_text(encoding="utf-8"))
    return decode_blob_name(blob, key_text)

def blobs_in(store_dir: Path) -> list[Path]:
    return sorted(store_dir.glob("*.usbtrade"))


class UsbTradeApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        ensure_dirs()
        self.config_data = load_config()
        self.title("USB Arcade Trader")
        self.geometry("760x560")
        self.minsize(720, 520)
        self.configure(bg="#101827")
        self.public_files = tk.StringVar(value=[])
        self.all_files = tk.StringVar(value=[])
        self.status = tk.StringVar(value="Ready.")
        self.master_unlocked = False
        self.game_score = tk.StringVar(value="Pick a game to start.")
        self.guess_target = random.randint(1, 20)
        self.ttt_turn = "X"
        self.ttt_buttons: list[ttk.Button] = []
        self.ttt_board = [""] * 9
        self.build_ui()
        self.refresh_lists()

    def build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#101827")
        style.configure("Card.TFrame", background="#172033", relief="flat")
        style.configure("TLabel", background="#101827", foreground="#e5f0ff", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 22, "bold"), foreground="#7dd3fc")
        style.configure("Sub.TLabel", foreground="#b6c7dd")
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("Accent.TButton", background="#38bdf8", foreground="#08111f")
        style.configure("TNotebook", background="#101827", borderwidth=0)
        style.configure("TNotebook.Tab", font=("Segoe UI", 10, "bold"), padding=(18, 8))

        header = ttk.Frame(self, padding=(18, 16, 18, 6))
        header.pack(fill="x")
        ttk.Label(header, text="USB Arcade Trader", style="Title.TLabel").pack(anchor="w")
        ttk.Label(
            header,
            text="Trade files, unlock the vault, and play quick games from one friendly app.",
            style="Sub.TLabel",
        ).pack(anchor="w", pady=(4, 0))

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=18, pady=12)

        trade_tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        master_tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        games_tab = ttk.Frame(notebook, padding=16, style="Card.TFrame")
        notebook.add(trade_tab, text="Trade")
        notebook.add(master_tab, text="Master")
        notebook.add(games_tab, text="Games")

        ttk.Label(trade_tab, text="Pick a protected public reward, then trade in one of your files to receive a copy.").pack(anchor="w")
        self.public_list = tk.Listbox(trade_tab, listvariable=self.public_files, height=13, bg="#0b1220", fg="#e5f0ff", selectbackground="#38bdf8", selectforeground="#08111f", relief="flat", font=("Segoe UI", 11))
        self.public_list.pack(fill="both", expand=True, pady=12)
        ttk.Button(trade_tab, text="Trade a file for selected public file", command=self.trade_selected, style="Accent.TButton").pack(anchor="w")

        ttk.Label(master_tab, text="Master-key users can import protected files and export anything.").pack(anchor="w")
        button_row = ttk.Frame(master_tab, style="Card.TFrame")
        button_row.pack(fill="x", pady=10)
        ttk.Button(button_row, text="Unlock", command=self.unlock_master).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Change key", command=self.change_master_key).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Import public", command=lambda: self.import_file("public")).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Import private", command=lambda: self.import_file("private")).pack(side="left", padx=(0, 8))
        ttk.Button(button_row, text="Remote Desk", command=self.remote_desk).pack(side="left")
        self.all_list = tk.Listbox(master_tab, listvariable=self.all_files, height=12, bg="#0b1220", fg="#e5f0ff", selectbackground="#a78bfa", selectforeground="#08111f", relief="flat", font=("Segoe UI", 11))
        self.all_list.pack(fill="both", expand=True, pady=12)
        ttk.Button(master_tab, text="Export selected file", command=self.export_selected).pack(anchor="w")

        self.build_games_tab(games_tab)
        ttk.Label(self, textvariable=self.status, style="Sub.TLabel").pack(fill="x", padx=18, pady=(0, 14))

    def build_games_tab(self, parent: ttk.Frame) -> None:
        ttk.Label(parent, text="Play quick games without leaving the app.").pack(anchor="w")
        game_row = ttk.Frame(parent, style="Card.TFrame")
        game_row.pack(fill="both", expand=True, pady=12)

        guess_card = ttk.Frame(game_row, padding=14, style="Card.TFrame")
        guess_card.pack(side="left", fill="both", expand=True, padx=(0, 10))
        ttk.Label(guess_card, text="Number Guess", style="Title.TLabel").pack(anchor="w")
        ttk.Label(guess_card, text="Guess the secret number from 1 to 20.", style="Sub.TLabel").pack(anchor="w", pady=(0, 8))
        self.guess_entry = ttk.Entry(guess_card, font=("Segoe UI", 12))
        self.guess_entry.pack(fill="x", pady=6)
        ttk.Button(guess_card, text="Guess", command=self.check_guess, style="Accent.TButton").pack(anchor="w", pady=6)
        ttk.Button(guess_card, text="New number", command=self.reset_guess).pack(anchor="w")

        ttt_card = ttk.Frame(game_row, padding=14, style="Card.TFrame")
        ttt_card.pack(side="left", fill="both", expand=True, padx=(10, 0))
        ttk.Label(ttt_card, text="Tic Tac Toe", style="Title.TLabel").pack(anchor="w")
        ttk.Label(ttt_card, text="Two-player X and O on the same screen.", style="Sub.TLabel").pack(anchor="w", pady=(0, 8))
        grid = ttk.Frame(ttt_card, style="Card.TFrame")
        grid.pack(pady=4)
        self.ttt_buttons = []
        for index in range(9):
            button = ttk.Button(grid, text=" ", width=5, command=lambda square=index: self.play_ttt(square))
            button.grid(row=index // 3, column=index % 3, padx=4, pady=4)
            self.ttt_buttons.append(button)
        ttk.Button(ttt_card, text="Reset board", command=self.reset_ttt).pack(anchor="w", pady=8)
        ttk.Label(parent, textvariable=self.game_score, style="Sub.TLabel").pack(anchor="w")

    def check_guess(self) -> None:
        raw_guess = self.guess_entry.get().strip()
        if not raw_guess.isdigit():
            self.game_score.set("Number Guess: type a whole number from 1 to 20.")
            return
        guess = int(raw_guess)
        if guess < self.guess_target:
            self.game_score.set("Number Guess: too low.")
        elif guess > self.guess_target:
            self.game_score.set("Number Guess: too high.")
        else:
            self.game_score.set("Number Guess: you got it! A new number is ready.")
            self.reset_guess(clear_message=False)

    def reset_guess(self, clear_message: bool = True) -> None:
        self.guess_target = random.randint(1, 20)
        self.guess_entry.delete(0, tk.END)
        if clear_message:
            self.game_score.set("Number Guess: new secret number ready.")

    def play_ttt(self, square: int) -> None:
        if self.ttt_board[square]:
            self.game_score.set("Tic Tac Toe: that square is already taken.")
            return
        self.ttt_board[square] = self.ttt_turn
        self.ttt_buttons[square].configure(text=self.ttt_turn)
        winner = self.ttt_winner()
        if winner:
            self.game_score.set(f"Tic Tac Toe: {winner} wins!")
            self.disable_ttt_board()
            return
        if all(self.ttt_board):
            self.game_score.set("Tic Tac Toe: draw game.")
            return
        self.ttt_turn = "O" if self.ttt_turn == "X" else "X"
        self.game_score.set(f"Tic Tac Toe: {self.ttt_turn}'s turn.")

    def ttt_winner(self) -> str:
        winning_lines = (
            (0, 1, 2), (3, 4, 5), (6, 7, 8),
            (0, 3, 6), (1, 4, 7), (2, 5, 8),
            (0, 4, 8), (2, 4, 6),
        )
        for left, middle, right in winning_lines:
            if self.ttt_board[left] and self.ttt_board[left] == self.ttt_board[middle] == self.ttt_board[right]:
                return self.ttt_board[left]
        return ""

    def disable_ttt_board(self) -> None:
        for button in self.ttt_buttons:
            button.state(["disabled"])

    def reset_ttt(self) -> None:
        self.ttt_turn = "X"
        self.ttt_board = [""] * 9
        for button in self.ttt_buttons:
            button.configure(text=" ")
            button.state(["!disabled"])
        self.game_score.set("Tic Tac Toe: X starts.")

    def refresh_lists(self) -> None:
        self.public_blob_paths = blobs_in(PUBLIC_STORE_DIR)
        self.all_blob_paths = self.public_blob_paths + blobs_in(PRIVATE_STORE_DIR) + blobs_in(TRADES_DIR)
        self.public_files.set([blob_label(path, self.config_data.public_file_key) for path in self.public_blob_paths])
        self.all_files.set([self.describe_blob(path) for path in self.all_blob_paths])

    def key_for_blob(self, path: Path) -> str:
        if path.parent == PRIVATE_STORE_DIR:
            return self.config_data.private_file_key
        return self.config_data.public_file_key

    def describe_blob(self, path: Path) -> str:
        if path.parent == PUBLIC_STORE_DIR:
            prefix = "public"
        elif path.parent == PRIVATE_STORE_DIR:
            prefix = "private"
        else:
            prefix = "trade-in"
        return f"[{prefix}] {blob_label(path, self.key_for_blob(path))}"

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

    def remote_desk(self) -> None:
        if not self.require_master():
            return
        target = self.config_data.remote_desk_target
        if not target:
            target = simpledialog.askstring(
                "Remote Desk setup",
                "Enter your home laptop remote address or screen-share URL:\n"
                "Examples: 192.168.1.25, laptop-name, or https://remotedesktop.google.com/access",
            )
            if not target:
                return
            self.config_data = Config(
                self.config_data.master_key_hash,
                self.config_data.public_file_key,
                self.config_data.private_file_key,
                target.strip(),
            )
            save_config(self.config_data)

        if target.startswith(("http://", "https://")):
            webbrowser.open(target)
            self.status.set("Remote Desk opened in your browser. Sign in there to connect.")
            return

        if sys.platform.startswith("win"):
            subprocess.Popen(["mstsc", "/v:" + target])
            self.status.set(f"Remote Desk started Windows Remote Desktop for {target}.")
        else:
            messagebox.showinfo(
                "Remote Desk",
                "Remote Desk saved this target, but automatic RDP launch is only built in for Windows.\n\n"
                f"Open your remote desktop app and connect to: {target}",
            )
            self.status.set(f"Remote Desk target saved: {target}.")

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
            self.config_data.remote_desk_target,
        )
        save_config(self.config_data)
        self.master_unlocked = False
        self.status.set("Master key changed. Unlock again before master actions.")


if __name__ == "__main__":
    UsbTradeApp().mainloop()
