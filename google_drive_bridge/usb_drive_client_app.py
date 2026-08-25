#!/usr/bin/env python3
"""USB Google Drive bridge client."""

from __future__ import annotations

import base64
import json
import time
import uuid
import webbrowser
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

APP_DIR = Path(__file__).resolve().parent
EXPORTS_DIR = APP_DIR / "drive_client_exports"
CONFIG_FILE = APP_DIR / "usb_drive_client_config.json"


def ensure_dirs() -> None:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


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


def load_drive_dir() -> str:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("drive_dir", "")
    return ""


def save_drive_dir(drive_dir: str) -> None:
    CONFIG_FILE.write_text(json.dumps({"drive_dir": drive_dir}, indent=2) + "\n", encoding="utf-8")


class UsbDriveClientApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        ensure_dirs()
        self.title("USB Drive Bridge Client")
        self.geometry("720x500")
        self.drive_dir = tk.StringVar(value=load_drive_dir())
        self.public_files = tk.StringVar(value=[])
        self.master_files = tk.StringVar(value=[])
        self.status = tk.StringVar(value="Choose your Google Drive bridge folder.")
        self.master_key = ""
        self.master_items: list[tuple[str, str]] = []
        self.remote_screen_url = ""
        self.build_ui()

    def build_ui(self) -> None:
        header = ttk.Frame(self, padding=12)
        header.pack(fill="x")
        ttk.Label(header, text="Google Drive USB Client", font=("Segoe UI", 18, "bold")).pack(anchor="w")
        row = ttk.Frame(header)
        row.pack(fill="x", pady=8)
        ttk.Entry(row, textvariable=self.drive_dir).pack(side="left", fill="x", expand=True)
        ttk.Button(row, text="Browse", command=self.pick_drive_dir).pack(side="left", padx=6)
        ttk.Button(row, text="Refresh", command=self.refresh_public).pack(side="left")
        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, padx=12, pady=8)
        trade_tab = ttk.Frame(tabs, padding=12)
        master_tab = ttk.Frame(tabs, padding=12)
        tabs.add(trade_tab, text="Trade")
        tabs.add(master_tab, text="Master")
        self.public_list = tk.Listbox(trade_tab, listvariable=self.public_files, font=("Segoe UI", 11))
        self.public_list.pack(fill="both", expand=True, pady=8)
        ttk.Button(trade_tab, text="Trade file through Google Drive", command=self.trade_file).pack(anchor="w")
        buttons = ttk.Frame(master_tab)
        buttons.pack(fill="x")
        ttk.Button(buttons, text="Unlock", command=self.unlock_master).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Refresh all", command=self.refresh_master).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Upload public", command=lambda: self.upload_master("public")).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Upload private", command=lambda: self.upload_master("private")).pack(side="left", padx=(0, 6))
        ttk.Button(buttons, text="Screen Mirror", command=self.open_screen_mirror).pack(side="left")
        self.master_list = tk.Listbox(master_tab, listvariable=self.master_files, font=("Segoe UI", 11))
        self.master_list.pack(fill="both", expand=True, pady=8)
        ttk.Button(master_tab, text="Download selected", command=self.download_master).pack(anchor="w")
        ttk.Label(self, textvariable=self.status).pack(fill="x", padx=12, pady=(0, 10))

    def pick_drive_dir(self) -> None:
        selected = filedialog.askdirectory(title="Choose Google Drive bridge folder")
        if selected:
            self.drive_dir.set(selected)
            save_drive_dir(selected)
            self.refresh_public()

    def bridge_dir(self) -> Path:
        path = Path(self.drive_dir.get()).expanduser()
        (path / "requests").mkdir(parents=True, exist_ok=True)
        (path / "responses").mkdir(parents=True, exist_ok=True)
        save_drive_dir(str(path))
        return path

    def manifest(self) -> dict[str, object]:
        manifest_path = self.bridge_dir() / "manifest.json"
        if not manifest_path.exists():
            messagebox.showinfo("Waiting", "No manifest yet. Start the home laptop agent first.")
            return {}
        return json.loads(manifest_path.read_text(encoding="utf-8"))

    def request(self, payload: dict[str, object]) -> dict[str, object] | None:
        bridge = self.bridge_dir()
        request_id = uuid.uuid4().hex
        payload["id"] = request_id
        (bridge / "requests" / f"{request_id}.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        response_path = bridge / "responses" / f"{request_id}.json"
        for _ in range(60):
            if response_path.exists():
                response = json.loads(response_path.read_text(encoding="utf-8"))
                response_path.unlink()
                if not response.get("ok"):
                    messagebox.showerror("Request failed", str(response.get("error", "Unknown error")))
                    return None
                return response
            time.sleep(1)
        messagebox.showerror("Timed out", "The home laptop agent did not answer in time.")
        return None

    def refresh_public(self) -> None:
        data = self.manifest()
        rewards = data.get("public", [])
        self.remote_screen_url = str(data.get("remote_screen_url", ""))
        self.public_files.set(rewards)
        self.status.set(f"Loaded {len(rewards)} public rewards from Google Drive manifest.")

    def selected_public(self) -> str | None:
        selection = self.public_list.curselection()
        if not selection:
            messagebox.showinfo("Trade", "Choose a public reward first.")
            return None
        return self.public_list.get(selection[0])

    def trade_file(self) -> None:
        reward = self.selected_public()
        if reward is None:
            return
        filename = filedialog.askopenfilename(title="Choose file to trade in")
        if not filename:
            return
        source = Path(filename)
        response = self.request({"action": "trade", "reward": reward, "filename": source.name, "data_b64": base64.b64encode(source.read_bytes()).decode("ascii")})
        if response is None:
            return
        saved = unique_path(EXPORTS_DIR, str(response["filename"]))
        saved.write_bytes(base64.b64decode(str(response["data_b64"])))
        self.status.set(f"Trade complete. Saved {saved}.")

    def unlock_master(self) -> None:
        key = simpledialog.askstring("Master key", "Enter master key:", show="*")
        if key:
            self.master_key = key
            self.refresh_master()

    def refresh_master(self) -> None:
        if not self.master_key:
            self.unlock_master()
            return
        response = self.request({"action": "master_list", "master_key": self.master_key})
        if response is None:
            return
        self.master_items = []
        labels = []
        for category in ("public", "private", "trades"):
            for name in response.get(category, []):
                self.master_items.append((category, str(name)))
                labels.append(f"[{category}] {name}")
        self.master_files.set(labels)
        self.status.set(f"Loaded {len(labels)} master files through Drive.")

    def upload_master(self, category: str) -> None:
        if not self.master_key:
            self.unlock_master()
            return
        filename = filedialog.askopenfilename(title=f"Upload {category} file")
        if not filename:
            return
        source = Path(filename)
        response = self.request({"action": "master_upload", "master_key": self.master_key, "category": category, "filename": source.name, "data_b64": base64.b64encode(source.read_bytes()).decode("ascii")})
        if response:
            self.status.set(f"Uploaded {response['saved']} through Google Drive.")
            self.refresh_master()

    def download_master(self) -> None:
        selection = self.master_list.curselection()
        if not selection:
            messagebox.showinfo("Download", "Choose a file first.")
            return
        category, name = self.master_items[selection[0]]
        response = self.request({"action": "master_download", "master_key": self.master_key, "category": category, "name": name})
        if response is None:
            return
        saved = unique_path(EXPORTS_DIR, str(response["filename"]))
        saved.write_bytes(base64.b64decode(str(response["data_b64"])))
        self.status.set(f"Downloaded {saved}.")

    def open_screen_mirror(self) -> None:
        if not self.remote_screen_url:
            self.remote_screen_url = str(self.manifest().get("remote_screen_url", ""))
        if not self.remote_screen_url:
            messagebox.showinfo("Screen Mirror", "Set remote_screen_url in home_drive_config.json on the home laptop.")
            return
        webbrowser.open(self.remote_screen_url)
        self.status.set("Opened screen mirror URL. Sign in there to control the home laptop.")


if __name__ == "__main__":
    UsbDriveClientApp().mainloop()
