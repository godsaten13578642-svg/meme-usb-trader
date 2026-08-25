#!/usr/bin/env python3
"""USB client for the Home Laptop Vault Server."""

from __future__ import annotations

import base64
import json
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

APP_DIR = Path(__file__).resolve().parent
EXPORTS_DIR = APP_DIR / "client_exports"
CONFIG_FILE = APP_DIR / "usb_client_config.json"
DEFAULT_SERVER = "http://127.0.0.1:8765"


def ensure_dirs() -> None:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)


def load_server_url() -> str:
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8")).get("server_url", DEFAULT_SERVER)
    save_server_url(DEFAULT_SERVER)
    return DEFAULT_SERVER


def save_server_url(server_url: str) -> None:
    CONFIG_FILE.write_text(json.dumps({"server_url": server_url}, indent=2) + "\n", encoding="utf-8")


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


class UsbClientApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        ensure_dirs()
        self.title("USB Trader Client")
        self.geometry("720x500")
        self.configure(bg="#101827")
        self.server_url = tk.StringVar(value=load_server_url())
        self.public_files = tk.StringVar(value=[])
        self.master_files = tk.StringVar(value=[])
        self.status = tk.StringVar(value="Connect to your home laptop server.")
        self.master_key = ""
        self.master_items: list[tuple[str, str]] = []
        self.build_ui()

    def build_ui(self) -> None:
        style = ttk.Style(self)
        style.theme_use("clam")
        style.configure("TFrame", background="#101827")
        style.configure("TLabel", background="#101827", foreground="#e5f0ff", font=("Segoe UI", 10))
        style.configure("Title.TLabel", font=("Segoe UI", 20, "bold"), foreground="#7dd3fc")
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.configure("Accent.TButton", background="#38bdf8", foreground="#08111f")

        header = ttk.Frame(self, padding=16)
        header.pack(fill="x")
        ttk.Label(header, text="USB Trader Client", style="Title.TLabel").pack(anchor="w")
        url_row = ttk.Frame(header)
        url_row.pack(fill="x", pady=(10, 0))
        ttk.Label(url_row, text="Home server:").pack(side="left")
        ttk.Entry(url_row, textvariable=self.server_url).pack(side="left", fill="x", expand=True, padx=8)
        ttk.Button(url_row, text="Save + Refresh", command=self.refresh_public).pack(side="left")

        notebook = ttk.Notebook(self)
        notebook.pack(fill="both", expand=True, padx=16, pady=10)
        trade_tab = ttk.Frame(notebook, padding=14)
        master_tab = ttk.Frame(notebook, padding=14)
        notebook.add(trade_tab, text="Trade")
        notebook.add(master_tab, text="Master")

        ttk.Label(trade_tab, text="Public rewards live on the home laptop. Pick one and trade a local file for it.").pack(anchor="w")
        self.public_list = tk.Listbox(trade_tab, listvariable=self.public_files, bg="#0b1220", fg="#e5f0ff", selectbackground="#38bdf8", relief="flat", font=("Segoe UI", 11))
        self.public_list.pack(fill="both", expand=True, pady=10)
        ttk.Button(trade_tab, text="Trade file for selected reward", command=self.trade_file, style="Accent.TButton").pack(anchor="w")

        buttons = ttk.Frame(master_tab)
        buttons.pack(fill="x", pady=(0, 8))
        ttk.Button(buttons, text="Unlock", command=self.unlock_master).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Refresh all", command=self.refresh_master).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Upload public", command=lambda: self.upload_master("public")).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Upload private", command=lambda: self.upload_master("private")).pack(side="left")
        self.master_list = tk.Listbox(master_tab, listvariable=self.master_files, bg="#0b1220", fg="#e5f0ff", selectbackground="#a78bfa", relief="flat", font=("Segoe UI", 11))
        self.master_list.pack(fill="both", expand=True, pady=10)
        ttk.Button(master_tab, text="Download selected", command=self.download_master).pack(anchor="w")
        ttk.Label(self, textvariable=self.status).pack(fill="x", padx=16, pady=(0, 12))

    def endpoint(self, path: str) -> str:
        return self.server_url.get().rstrip("/") + path

    def api_get(self, path: str) -> dict[str, object]:
        with urlopen(self.endpoint(path), timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def api_post(self, path: str, payload: dict[str, object]) -> dict[str, object]:
        data = json.dumps(payload).encode("utf-8")
        request = Request(self.endpoint(path), data=data, headers={"Content-Type": "application/json"}, method="POST")
        with urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))

    def run_api(self, action_name: str, callback):
        save_server_url(self.server_url.get().strip())
        try:
            return callback()
        except HTTPError as error:
            messagebox.showerror(action_name, error.read().decode("utf-8"))
        except URLError as error:
            messagebox.showerror(action_name, f"Could not reach home laptop server: {error}")
        return None

    def refresh_public(self) -> None:
        result = self.run_api("Refresh", lambda: self.api_get("/api/public"))
        if result is None:
            return
        rewards = result.get("public", [])
        self.public_files.set(rewards)
        self.status.set(f"Loaded {len(rewards)} public rewards from home laptop.")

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
        payload = {"reward": reward, "filename": source.name, "data_b64": base64.b64encode(source.read_bytes()).decode("ascii")}
        result = self.run_api("Trade", lambda: self.api_post("/api/trade", payload))
        if result is None:
            return
        saved = unique_path(EXPORTS_DIR, str(result["filename"]))
        saved.write_bytes(base64.b64decode(str(result["data_b64"])))
        self.status.set(f"Trade complete. Reward saved to {saved}.")

    def unlock_master(self) -> None:
        entered = simpledialog.askstring("Master key", "Enter master key:", show="*")
        if entered is None:
            return
        self.master_key = entered
        self.refresh_master()

    def refresh_master(self) -> None:
        if not self.master_key:
            self.unlock_master()
            return
        result = self.run_api("Master refresh", lambda: self.api_post("/api/master/list", {"master_key": self.master_key}))
        if result is None:
            return
        self.master_items = []
        labels = []
        for category in ("public", "private", "trades"):
            for name in result.get(category, []):
                self.master_items.append((category, str(name)))
                labels.append(f"[{category}] {name}")
        self.master_files.set(labels)
        self.status.set(f"Loaded {len(labels)} master files.")

    def upload_master(self, category: str) -> None:
        if not self.master_key:
            self.unlock_master()
            return
        filename = filedialog.askopenfilename(title=f"Upload {category} file to home laptop")
        if not filename:
            return
        source = Path(filename)
        payload = {"master_key": self.master_key, "category": category, "filename": source.name, "data_b64": base64.b64encode(source.read_bytes()).decode("ascii")}
        result = self.run_api("Master upload", lambda: self.api_post("/api/master/upload", payload))
        if result is None:
            return
        self.status.set(f"Uploaded {result['saved']} to home laptop {category} files.")
        self.refresh_master()

    def download_master(self) -> None:
        selection = self.master_list.curselection()
        if not selection:
            messagebox.showinfo("Master download", "Choose a file first.")
            return
        category, name = self.master_items[selection[0]]
        payload = {"master_key": self.master_key, "category": category, "name": name}
        result = self.run_api("Master download", lambda: self.api_post("/api/master/download", payload))
        if result is None:
            return
        saved = unique_path(EXPORTS_DIR, str(result["filename"]))
        saved.write_bytes(base64.b64decode(str(result["data_b64"])))
        self.status.set(f"Downloaded {saved}.")


if __name__ == "__main__":
    UsbClientApp().mainloop()
