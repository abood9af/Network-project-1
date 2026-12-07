"""Shared TCP text-line framing and size formatting helpers."""

import socket

BUFFER_SIZE = 65536  # 64 KB chunks for LAN transfers


class ConnectionClosedError(Exception):
    """Raised when the remote peer closes the TCP connection."""


def send_line(sock: socket.socket, text: str) -> None:
    """Send a newline-terminated UTF-8 line."""
    sock.sendall((text + "\n").encode("utf-8"))


def recv_line(sock: socket.socket, max_length: int = 8192) -> str:
    """Read one '\n'-terminated line without consuming following file bytes."""
    buf = bytearray()
    while True:
        byte = sock.recv(1)
        if not byte:
            if not buf:
                raise ConnectionClosedError("Peer closed connection.")
            break
        if byte == b"\n":
            break
        buf.extend(byte)
        if len(buf) > max_length:
            raise ValueError("Header line too long.")
    return buf.decode("utf-8").rstrip("\r")


def format_size(num_bytes: int) -> str:
    """Format a byte count into B, KB, MB, or GB."""
    size = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024.0 or unit == "GB":
            return f"{int(size)} B" if unit == "B" else f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{num_bytes} B"
