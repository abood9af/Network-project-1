import argparse
import os
import socket
import time

from protocol import BUFFER_SIZE, ConnectionClosedError, format_size, recv_line, send_line


def print_help() -> None:
    """Print available client commands."""
    print("\nCommands:")
    print("  LIST                    Show server files")
    print("  UPLOAD <local path>     Upload a file")
    print("  DOWNLOAD <filename>     Download a file")
    print("  DELETE <filename>       Delete a server file")
    print("  HELP                    Show commands")
    print("  QUIT                    Disconnect\n")


def cmd_list(sock: socket.socket) -> None:
    """Request and display all files stored on the server."""
    send_line(sock, "LIST")
    header = recv_line(sock)
    if not header.startswith("OK "):
        print(f"Error: {header}")
        return

    count = int(header.split(" ", 1)[1])
    if count == 0:
        print("Server shared folder is currently empty.")
        return

    print(f"\nFiles on server ({count}):")
    print("-" * 50)
    for _ in range(count):
        name, _, size_str = recv_line(sock).partition("\t")
        size_label = format_size(int(size_str)) if size_str else ""
        print(f"  {name:<32} {size_label:>12}")
    print("-" * 50)


def cmd_upload(sock: socket.socket, local_path: str) -> None:
    """Upload a local file to the server and measure Upload Time."""
    local_path = local_path.strip().strip('"').strip("'")
    if not local_path:
        print("Error: Usage: UPLOAD <local path>")
        return
    if not os.path.isfile(local_path):
        print(f"Error: Local file '{local_path}' does not exist.")
        return

    filename = os.path.basename(local_path)
    file_size = os.path.getsize(local_path)

    # Upload Time = Confirmation Reception Time - Upload Command Time
    start_time = time.perf_counter()
    send_line(sock, f"UPLOAD {filename} {file_size}")

    ready = recv_line(sock)
    if ready != "READY":
        print(f"Upload failed: {ready}")
        return

    with open(local_path, "rb") as f:
        while chunk := f.read(BUFFER_SIZE):
            sock.sendall(chunk)

    confirmation = recv_line(sock)
    elapsed = time.perf_counter() - start_time

    if confirmation.startswith("OK "):
        print(
            f"Upload Status : SUCCESS\n"
            f"Filename      : {confirmation[3:]} ({format_size(file_size)})\n"
            f"Upload Time   : {elapsed:.6f} seconds ({elapsed * 1000:.2f} ms)"
        )
    else:
        print(f"Upload Status : FAILED ({confirmation})")


def cmd_download(sock: socket.socket, filename: str, download_dir: str) -> None:
    """Download a file from the server and measure Download Time."""
    filename = filename.strip().strip('"').strip("'")
    if not filename:
        print("Error: Usage: DOWNLOAD <filename>")
        return

    # Download Time = File Storage Completion Time - Download Command Time
    start_time = time.perf_counter()
    send_line(sock, f"DOWNLOAD {filename}")

    header = recv_line(sock)
    if not header.startswith("OK "):
        print(f"Download Status: FAILED ({header})")
        return

    remote_name, size_str = header[3:].rsplit(" ", 1)
    remote_name = os.path.basename(remote_name)
    file_size = int(size_str)

    os.makedirs(download_dir, exist_ok=True)
    dest_path = os.path.join(download_dir, remote_name)
    temp_path = os.path.join(download_dir, f".tmp_{remote_name}")

    try:
        remaining = file_size
        with open(temp_path, "wb") as f:
            while remaining > 0:
                chunk = sock.recv(min(BUFFER_SIZE, remaining))
                if not chunk:
                    raise ConnectionClosedError("Download interrupted by server.")
                f.write(chunk)
                remaining -= len(chunk)

        os.replace(temp_path, dest_path)
        elapsed = time.perf_counter() - start_time

        print(
            f"Download Status: SUCCESS\n"
            f"Filename       : {remote_name} ({format_size(file_size)})\n"
            f"Saved To       : {os.path.abspath(dest_path)}\n"
            f"Download Time  : {elapsed:.6f} seconds ({elapsed * 1000:.2f} ms)"
        )
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def cmd_delete(sock: socket.socket, filename: str) -> None:
    """Delete a file stored on the server."""
    filename = filename.strip().strip('"').strip("'")
    if not filename:
        print("Error: Usage: DELETE <filename>")
        return

    send_line(sock, f"DELETE {filename}")
    resp = recv_line(sock)
    if resp.startswith("OK "):
        print(f"Delete Status: SUCCESS ({resp[3:]})")
    else:
        print(f"Delete Status: FAILED ({resp})")


def run_client(host: str, port: int, download_dir: str) -> None:
    """Connect to the server and run the interactive command loop."""
    os.makedirs(download_dir, exist_ok=True)
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)

    print(f"Connecting to server at {host}:{port}...")
    try:
        sock.connect((host, port))
    except OSError as exc:
        print(f"Connection failed: {exc}")
        return

    print(f"Connected to {host}:{port}.")
    print(f"Download folder: {os.path.abspath(download_dir)}")
    print_help()

    try:
        while True:
            try:
                raw_input = input("client> ").strip()
            except EOFError:
                raw_input = "QUIT"

            if not raw_input:
                continue

            cmd, _, arg = raw_input.partition(" ")
            cmd = cmd.upper()

            if cmd == "HELP":
                print_help()
            elif cmd == "LIST":
                cmd_list(sock)
            elif cmd == "UPLOAD":
                cmd_upload(sock, arg)
            elif cmd == "DOWNLOAD":
                cmd_download(sock, arg, download_dir)
            elif cmd == "DELETE":
                cmd_delete(sock, arg)
            elif cmd == "QUIT":
                send_line(sock, "QUIT")
                print(recv_line(sock))
                break
            else:
                print(f"Unknown command '{cmd}'. Type HELP to see valid commands.")
    except (ConnectionClosedError, ConnectionResetError, BrokenPipeError) as exc:
        print(f"\nConnection lost: {exc}")
    except KeyboardInterrupt:
        print("\nDisconnecting...")
    finally:
        sock.close()
        print("Client terminated.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="CS1330 TCP File Sharing Client")
    parser.add_argument("--host", default=None, help="Server IP address")
    parser.add_argument("--port", type=int, default=5000, help="Server TCP port")
    parser.add_argument("--dir", default="client_downloads", help="Local download folder")
    args = parser.parse_args()

    target_host = args.host or input("Enter server IP address [127.0.0.1]: ").strip() or "127.0.0.1"
    run_client(target_host, args.port, args.dir)
