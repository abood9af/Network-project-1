
## Files
- `protocol.py` — TCP framing helpers (`send_line`, `recv_line`, `recv_exact`, `format_size`).
- `server.py` — Multi-threaded TCP server managing `server_shared/`.
- `client.py` — Interactive TCP client saving downloads to `client_downloads/`.

## How to Run (3 Machines on Same LAN)

1. **On the Server Machine:**
   ```bash
   python server.py --host 0.0.0.0 --port 5000
   ```
   Find the server's LAN IP address (`ipconfig` on Windows, `ip addr` / `ifconfig` on Linux/macOS).

2. **On Client 1 & Client 2 Machines:**
   ```bash
   python client.py --host <SERVER_LAN_IP> --port 5000
   ```
   Or run `python client.py` and enter the server IP when prompted.

## Supported Commands
- `HELP` — Show all commands
- `LIST` — Show files on the server
- `UPLOAD <local path>` — Upload a file and measure upload time
- `DOWNLOAD <filename>` — Download a file and measure download time
- `DELETE <filename>` — Delete a file from the server
- `QUIT` — Disconnect cleanly
