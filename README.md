# Meme USB Trader

This repo now has two ways to run the project:

1. `usb_trade_app.py` — a standalone all-in-one USB Arcade Trader GUI.
2. `home_laptop/` + `usb_client/` — a home-laptop server that stores the real
   files and a USB client app that connects to it.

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
