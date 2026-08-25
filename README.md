# Meme USB Trader

This repo now has three ways to run the project:

1. `usb_trade_app.py` — a standalone all-in-one USB Arcade Trader GUI.
2. `home_laptop/` + `usb_client/` — a home-laptop server that stores the real
   files and a USB client app that connects to it.
3. `google_drive_bridge/` — a Google Drive synced-folder bridge where the home
   laptop agent handles requests and the USB client never carries the real vault.

## Recommended setup: home laptop + USB client

### 1. Home laptop

Copy the `home_laptop/` folder to the laptop that should hold all of the real
files, then run:

```bash
cd home_laptop
python3 home_server.py
```

The home laptop stores files in:

```text
home_laptop/server_data/public/   # rewards users can trade for
home_laptop/server_data/private/  # master-key-only files
home_laptop/server_data/trades/   # files received from USB trades
```

The server listens on port `8765`, so the USB client can connect to a URL like
`http://192.168.1.25:8765` when both computers are on the same network.

### 2. USB client

Copy the `usb_client/` folder to the USB drive, plug the USB into another laptop,
and run:

```bash
cd usb_client
python3 usb_client_app.py
```

The USB client does not carry the real vault. It connects to the home laptop,
shows public rewards, uploads trade-in files, and saves received files in
`usb_client/client_exports/`.

## Google Drive bridge mode

Use `google_drive_bridge/` when you want Google Drive to be the intermediary for
file requests and responses. Run `google_drive_bridge/home_drive_agent.py` on the
home laptop, point it at a Drive-synced bridge folder, then run
`google_drive_bridge/usb_drive_client_app.py` from the USB side and select the
same Drive folder. The bridge mode also has a **Screen Mirror** button that opens
a configured remote screen-share URL from the Drive manifest.

## Standalone app

You can still run the single-device GUI app:

```bash
python3 usb_trade_app.py
```

It opens a styled desktop window with **Trade**, **Master**, and **Games** tabs.

## Master key

The first-run default master key is:

```text
change-me-master-key
```

Change it before putting real files in the system.

## Security note

A normal USB drive cannot enforce perfect access control against someone who can
edit or reverse-engineer the app. The home-laptop setup is safer because the real
files stay on the home laptop instead of sitting on the USB drive.
