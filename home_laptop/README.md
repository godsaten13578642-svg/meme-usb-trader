# Home Laptop Vault Server

Run this on the home laptop that holds the real files:

```bash
python3 home_server.py
```

The server listens on port `8765` and stores files in `server_data/`:

- `server_data/public/` — rewards USB users can trade for.
- `server_data/private/` — master-key-only files.
- `server_data/trades/` — files received from USB client trades.

The default master key is `change-me-master-key`. Change it by editing
`home_server_config.json` and replacing `master_key_hash` with the SHA-256 hash
of your new key.
