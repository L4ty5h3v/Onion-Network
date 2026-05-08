import json
import socket
from typing import Any, Dict, List


MAX_PACKET_SIZE = 2_000_000


def send_json(sock: socket.socket, payload: Dict[str, Any]) -> None:
    data = json.dumps(payload, separators=(",", ":")).encode("utf-8") + b"\n"
    sock.sendall(data)


def recv_json(sock: socket.socket) -> Dict[str, Any]:
    chunks: List[bytes] = []
    total = 0
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        chunks.append(chunk)
        total += len(chunk)
        if total > MAX_PACKET_SIZE:
            raise ValueError("packet too large")
        if b"\n" in chunk:
            break

    raw = b"".join(chunks)
    line = raw.split(b"\n", 1)[0]
    if not line:
        raise ValueError("empty packet")
    return json.loads(line.decode("utf-8"))
