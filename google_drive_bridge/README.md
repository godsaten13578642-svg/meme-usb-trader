# Google Drive Bridge Mode

This mode uses a Google Drive synced folder as the middleman. The USB client
never needs direct network access to the home laptop; both computers only need to
sync the same Drive folder.

## Home laptop

1. Install Google Drive for Desktop and create a shared folder, for example
   `Google Drive/USB Trader Bridge`.
2. Run the home agent:

```bash
cd google_drive_bridge
python3 home_drive_agent.py
```

3. Enter the Drive bridge folder path when prompted.
4. Put real files on the home laptop only:
   - `google_drive_bridge/home_data/public/`
   - `google_drive_bridge/home_data/private/`

The agent publishes only a `manifest.json` plus request/response JSON files into
Google Drive. The real vault stays in `home_data/` on the home laptop.

## USB client

Copy `google_drive_bridge/usb_drive_client_app.py` to the USB drive, run it, and
select the same Google Drive bridge folder. The client can trade files, use
master-key upload/download, and open a screen mirror link.

## Screen mirror through Drive

Set `remote_screen_url` in `home_drive_config.json` to a legitimate screen-share
URL such as Chrome Remote Desktop, Google Meet, or another remote-control service
you own and have already configured. The USB client reads that URL from the Drive
manifest and opens it from the **Screen Mirror** button.
