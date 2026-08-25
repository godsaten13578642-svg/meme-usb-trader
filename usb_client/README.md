# USB Trader Client

Put this folder on the USB drive and run:

```bash
python3 usb_client_app.py
```

Enter the home laptop server URL, for example:

```text
http://192.168.1.25:8765
```

The client does not store the real vault. It asks the home laptop server for
public rewards, uploads trade-in files to the home laptop, and saves received or
master-downloaded files in `client_exports/`.
