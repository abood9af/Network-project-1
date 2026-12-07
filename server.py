import argparse
import os
import socket
import threading

from protocol import BUFFER_SIZE, ConnectionClosedError, format_size, recv_line, send_line

# Protects shared folder operations across concurrent client threads
folder_lock = threading.Lock()


def sanitize_name(raw_name: str) -> str:
    """Strip directory components to keep all file access inside shared_dir."""
    return os.path.basename(raw_name).strip()


def get_unique_filename(shared_dir: str, filename: str) -> str:
    """Avoid overwriting existing files by appending (1), (2), ... to duplicates."""
    target = os.path.join(shared_dir, filename)
    if not os.path.exists(target):
        return filename

    stem, ext = os.path.splitext(filename)
    counter = 1
    while os.path.exists(os.path.join(shared_dir, f"{stem} ({counter}){ext}")):
        counter += 1
    return f"{stem} ({counter}){ext}"


def handle_list(conn: socket.socket, shared_dir: str) -> None:
    """Send the list of files stored in the shared folder."""
    with folder_lock:
        files = []
        for name in sorted(os.listdir(shared_dir)):
            path = os.path.join(shared_dir, name)
            if os.path.isfile(path) and not name.startswith(".tmp_"):
                files.append((name, os.path.getsize(path)))

    send_line(conn, f"OK {len(files)}")
    for name, size in files:
        send_line(conn, f"{name}\t{size}")


def handle_upload(conn: socket.socket, shared_dir: str, arg: str, addr) -> None:
    """Receive an uploaded file into a temp file, then move it and confirm."""
    parts = arg.rsplit(" ", 1)
    if len(parts) != 2:
        send_line(conn, "ERROR Usage: UPLOAD <filename> <filesize>")
        return

    filename = sanitize_name(parts[0])
    if not filename:
        send_line(conn, "ERROR Invalid filename.")
        return

    try:
        file_size = int(parts[1])
        if file_size < 0:
            raise ValueError
    except ValueError:
        send_line(conn, "ERROR Invalid file size.")
        return

    send_line(conn, "READY")

    temp_path = os.path.join(shared_dir, f".tmp_{threading.get_ident()}_{filename}")
    try:
        remaining = file_size
        with open(temp_path, "wb") as f:
            while remaining > 0:
                chunk = conn.recv(min(BUFFER_SIZE, remaining))
                if not chunk:
                    raise ConnectionClosedError("Upload interrupted by client.")
                f.write(chunk)
                remaining -= len(chunk)

        with folder_lock:
            final_name = get_unique_filename(shared_dir, filename)
            os.replace(temp_path, os.path.join(shared_dir, final_name))

        print(f"[UPLOAD] {addr} -> '{final_name}' ({format_size(file_size)}) saved.")
        send_line(conn, f"OK {final_name}")
    except Exception:
        if os.path.exists(temp_path):
            os.remove(temp_path)
        raise


def handle_download(conn: socket.socket, shared_dir: str, arg: str, addr) -> None:
    """Send the requested file's size and contents to the client."""
    filename = sanitize_name(arg)
    if not filename:
        send_line(conn, "ERROR Usage: DOWNLOAD <filename>")
        return

    with folder_lock:
        file_path = os.path.join(shared_dir, filename)
        if not os.path.isfile(file_path):
            send_line(conn, f"ERROR File '{filename}' does not exist on the server.")
            print(f"[DOWNLOAD] {addr} requested missing file '{filename}'.")
            return
        file_size = os.path.getsize(file_path)

    send_line(conn, f"OK {filename} {file_size}")
    with open(file_path, "rb") as f:
        while chunk := f.read(BUFFER_SIZE):
            conn.sendall(chunk)

    print(f"[DOWNLOAD] {addr} <- '{filename}' ({format_size(file_size)}) sent.")


def handle_delete(conn: socket.socket, shared_dir: str, arg: str, addr) -> None:
    """Delete a file from the server's shared folder."""
    filename = sanitize_name(arg)
    if not filename:
        send_line(conn, "ERROR Usage: DELETE <filename>")
        return

    with folder_lock:
        file_path = os.path.join(shared_dir, filename)
        if not os.path.isfile(file_path):
            send_line(conn, f"ERROR File '{filename}' does not exist on the server.")
            return
        os.remove(file_path)

    print(f"[DELETE] {addr} deleted '{filename}'.")
    send_line(conn, f"OK Deleted '{filename}'.")


def handle_client(conn: socket.socket, addr, shared_dir: str) -> None:
    """Handle all commands from one client until QUIT or disconnect."""
    print(f"[CONNECT] Client connected from {addr[0]}:{addr[1]}")
    try:
        while True:
            line = recv_line(conn).strip()
            if not line:
                continue

            cmd, _, arg = line.partition(" ")
            cmd = cmd.upper()

            if cmd == "LIST":
                handle_list(conn, shared_dir)
            elif cmd == "UPLOAD":
                handle_upload(conn, shared_dir, arg, addr)
            elif cmd == "DOWNLOAD":
                handle_download(conn, shared_dir, arg, addr)
            elif cmd == "DELETE":
                handle_delete(conn, shared_dir, arg, addr)
            elif cmd == "QUIT":
                send_line(conn, "OK Goodbye.")
                print(f"[DISCONNECT] Client {addr[0]}:{addr[1]} quit normally.")
                break
            else:
                send_line(conn, f"ERROR Unknown command '{cmd}'.")
    except (ConnectionClosedError, ConnectionResetError, BrokenPipeError, OSError) as exc:
        print(f"[DISCONNECT] {addr[0]}:{addr[1]}: {exc}")
    finally:
        conn.close()


def start_server(host: str, port: int, shared_dir: str) -> None:
    """Create the shared folder and accept incoming TCP client connections."""
    os.makedirs(shared_dir, exist_ok=True)
    server_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    server_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server_sock.bind((host, port))
    server_sock.listen(16)
    server_sock.settimeout(1.0)

    print("=" * 60)
    print("  TCP File Sharing Server")
    print(f"  Listening on : {host}:{port}")
    print(f"  Shared folder: {os.path.abspath(shared_dir)}")
    print("  Waiting for incoming client connections (Ctrl+C to stop)...")
    print("=" * 60)

    try:
        while True:
            try:
                conn, addr = server_sock.accept()
            except socket.timeout:
                continue
            threading.Thread(
                target=handle_client, args=(conn, addr, shared_dir), daemon=True
            ).start()
    except KeyboardInterrupt:
        print("\n[SERVER] Shutting down...")
    finally:
        server_sock.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="TCP File Sharing Server")
    parser.add_argument("--host", default="0.0.0.0", help="IP address to bind")
    parser.add_argument("--port", type=int, default=5000, help="TCP port to listen on")
    parser.add_argument("--dir", default="server_shared", help="Shared folder path")
    args = parser.parse_args()

    start_server(args.host, args.port, args.dir)
