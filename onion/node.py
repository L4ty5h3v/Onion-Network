import argparse
import logging
import socket
import socketserver
from datetime import datetime, timezone
from typing import Any, Dict

from onion.crypto_utils import (
    derive_shared_key,
    decrypt_json,
    encrypt_json,
    load_private_key_from_b64,
    load_public_key_from_b64,
    read_b64_file,
)
from onion.protocol import recv_json, send_json


LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


def configure_logging(level_name: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level_name.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class OnionTCPServer(socketserver.ThreadingMixIn, socketserver.TCPServer):
    daemon_threads = True
    allow_reuse_address = True


class OnionHandler(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        server: "OnionNode" = self.server.node  # type: ignore[attr-defined]
        try:
            packet = recv_json(self.request)
            result = server.handle_forward(packet)
            send_json(self.request, result)
        except Exception as exc:  # noqa: BLE001
            server.logger.exception(
                "request handling failed from %s:%s",
                self.client_address[0],
                self.client_address[1],
            )
            send_json(self.request, {"error": str(exc), "node": server.name})


class OnionNode:
    def __init__(self, name: str, mode: str, host: str, port: int, private_key_path: str):
        self.name = name
        self.mode = mode
        self.host = host
        self.port = port
        self.logger = logging.getLogger(f"onion.node.{name}")
        self.private_key = load_private_key_from_b64(read_b64_file(private_key_path))

    def _derive_hop_key(self, peer_ephemeral_b64: str) -> bytes:
        peer = load_public_key_from_b64(peer_ephemeral_b64)
        return derive_shared_key(
            private_key=self.private_key,
            peer_public_key=peer,
            context=f"hop:{self.name}".encode("utf-8"),
        )

    def _forward_to_next(self, next_host: str, next_port: int, inner_packet: Dict[str, Any]) -> Dict[str, Any]:
        with socket.create_connection((next_host, next_port), timeout=10) as sock:
            send_json(sock, inner_packet)
            return recv_json(sock)

    def _process_relay(self, hop_plain: Dict[str, Any], hop_key: bytes) -> Dict[str, Any]:
        if hop_plain.get("type") != "relay":
            raise ValueError(f"{self.name}: expected relay layer")

        next_host = hop_plain["next_host"]
        next_port = int(hop_plain["next_port"])
        inner_packet = hop_plain["inner_packet"]

        self.logger.info("forwarding packet to %s:%s", next_host, next_port)
        downstream_response = self._forward_to_next(next_host, next_port, inner_packet)

        wrapped = encrypt_json(hop_key, downstream_response)
        return {
            "kind": "backward",
            "nonce": wrapped["nonce"],
            "ciphertext": wrapped["ciphertext"],
        }

    def _process_server(self, hop_plain: Dict[str, Any], hop_key: bytes) -> Dict[str, Any]:
        if hop_plain.get("type") != "exit":
            raise ValueError(f"{self.name}: expected exit layer")

        client_session_pub = load_public_key_from_b64(hop_plain["client_session_pub"])
        session_key = derive_shared_key(
            private_key=self.private_key,
            peer_public_key=client_session_pub,
            context=b"session:client-server",
        )

        request = decrypt_json(
            session_key,
            hop_plain["request_nonce"],
            hop_plain["request_ciphertext"],
        )

        message = request.get("message", "")
        client_id = request.get("client_id", "unknown")
        self.logger.info(
            "received exit payload from client_id=%s message_bytes=%d",
            client_id,
            len(message.encode("utf-8")),
        )

        response_payload = {
            "echo": message,
            "server": self.name,
            "client_id": client_id,
            "message_len": len(message),
            "node_host": socket.gethostname(),
            "received_at": now_iso(),
        }
        encrypted_response = encrypt_json(session_key, response_payload)
        exit_response = {
            "kind": "exit_response",
            "response_nonce": encrypted_response["nonce"],
            "response_ciphertext": encrypted_response["ciphertext"],
        }
        wrapped = encrypt_json(hop_key, exit_response)
        return {
            "kind": "backward",
            "nonce": wrapped["nonce"],
            "ciphertext": wrapped["ciphertext"],
        }

    def handle_forward(self, packet: Dict[str, Any]) -> Dict[str, Any]:
        if packet.get("kind") != "forward":
            raise ValueError(f"{self.name}: expected forward packet")

        hop_key = self._derive_hop_key(packet["ephemeral_pub"])
        hop_plain = decrypt_json(hop_key, packet["nonce"], packet["ciphertext"])

        if self.mode == "relay":
            return self._process_relay(hop_plain, hop_key)
        if self.mode == "server":
            return self._process_server(hop_plain, hop_key)
        raise ValueError(f"unknown mode: {self.mode}")



def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Onion relay/server node")
    parser.add_argument("--name", required=True)
    parser.add_argument("--mode", choices=["relay", "server"], required=True)
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--private-key", required=True)
    parser.add_argument("--log-level", default="INFO", choices=LOG_LEVELS)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    configure_logging(args.log_level)
    node = OnionNode(
        name=args.name,
        mode=args.mode,
        host=args.host,
        port=args.port,
        private_key_path=args.private_key,
    )

    server = OnionTCPServer((args.host, args.port), OnionHandler)
    server.node = node  # type: ignore[attr-defined]

    node.logger.info("started: mode=%s on %s:%s", args.mode, args.host, args.port)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        node.logger.info("stopping...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
