# Meme USB Trader

A tiny offline USB-drive app for trading files.

- Normal users must provide one file before receiving a copy of one file from `vault/public/`.
- Master-key users can copy any file from `vault/public/`, `vault/private/`, or previous trade-ins in `vault/trades/`.
- Copies are written to `exports/`, so source files stay in the vault.

## Run

```bash
python3 usb_trade_app.py
```

On first run the app creates these folders:

```text
vault/public/   # files anyone can receive after trading in a file
vault/private/  # master-key-only files
vault/trades/   # files users traded in
exports/        # copied-out files
```

## Master key

The first-run default master key is:

```text
change-me-master-key
```

Use menu option `3. Change master key` before putting real files on the USB drive.
Key entry uses visible text input so it works in simple USB launchers and terminal windows; make sure no one is watching when you type it.
The app stores only a SHA-256 hash in `usb_trade_config.json`, not the plain key.
