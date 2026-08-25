# Meme USB Trader

A tiny offline USB-drive app for trading files without using a PowerShell menu.
It opens a styled desktop window with **Trade**, **Master**, and **Games** tabs.

## Run the app

```bash
python3 usb_trade_app.py
```

On Windows, install Python 3 and double-click `usb_trade_app.py`. You can also
rename a copy to `usb_trade_app.pyw` if you want it to open without a console
window.

## How it works

- Normal users select a public reward in the **Trade** tab, choose one file to
  trade in, and the app writes their reward copy to `exports/`.
- Master-key users unlock the **Master** tab to import public files, import
  private files, export any stored file, change the master key, or open
  **Remote Desk** for an authorized remote-control session to their home laptop.
- Anyone can use the **Games** tab to play built-in Number Guess and Tic Tac Toe
  without leaving the app.
- Source files are stored as randomly named `.usbtrade` protected blobs in `vault/`;
  the original filenames are hidden inside the protected blob data. Users should
  not place plain files directly in `vault/public_store/`.
- Runtime output goes to `exports/`, so protected vault files stay in place.

The app creates these folders on first run:

```text
vault/public_store/   # app-protected public reward blobs
vault/private_store/  # app-protected master-only blobs
vault/trades/         # app-protected files users traded in
exports/              # copied-out files
```

## Master key

The first-run default master key is:

```text
change-me-master-key
```

Use **Master → Change key** before putting real files on the USB drive. The app
stores only a SHA-256 hash of the master key in `usb_trade_config.json`, not the
plain key.


## Remote Desk

**Remote Desk** is available only after master-key unlock. The first time you use
it, enter your own home laptop address or a screen-share URL. If you enter an
`http://` or `https://` URL, the app opens it in your browser. On Windows, if you
enter a hostname or IP address, the app launches Microsoft Remote Desktop
(`mstsc`) for that target. Your home laptop must already be configured to allow
authorized remote access; this app does not bypass login or install a remote
server.

## About preventing direct public-file copying

The public files are not stored as normal readable files anymore. They are saved
as randomly named `.usbtrade` protected blobs, and the app hides the original
filename inside the protected blob data. The app decodes a copy only after a
trade. This prevents casual browsing/copying from the USB drive's public vault
folder.
A normal USB drive cannot enforce perfect access control against someone who can
edit or reverse-engineer the app, so use OS permissions or dedicated encrypted
storage if you need strong security.
