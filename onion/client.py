import argparse
import json
import socket
from dataclasses import dataclass
from typing import Any, Dict, List, Tuple

from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from onion.crypto_utils import (
    derive_shared_key,
    decrypt_json,
    dump_public_key_b64,
    encrypt_json,
    load_public_key_from_b64,
)
from onion.protocol import recv_json, send_json


@dataclass
class Hop:
    name: str
    host: str
    port: int
    public_key_b64: str


def load_route(path: str) -> List[Hop]:
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    route: List[Hop] = []
    for item in data["route"]:
        route.append(
            Hop(
                name=item["name"],
                host=item["host"],
                port=int(item["port"]),
                public_key_b64=item["public_key"],
            )
        )
    if len(route) < 3:
        raise ValueError("route must contain at least 3 hops")
    return route


def build_onion_packet(route: List[Hop], message: str, client_id: str) -> Tuple[Dict[str, Any], bytes, List[bytes]]:
    server = route[-1]
    session_priv = X25519PrivateKey.generate()
    session_pub_b64 = dump_public_key_b64(session_priv.public_key())
    session_key = derive_shared_key(
        private_key=session_priv,
        peer_public_key=load_public_key_from_b64(server.public_key_b64),
        context=b"session:client-server",
    )

    end_to_end = encrypt_json(
        session_key,
        {
            "client_id": client_id,
            "message": message,
        },
    )

    current_layer: Dict[str, Any] = {
        "type": "exit",
        "client_session_pub": session_pub_b64,
        "request_nonce": end_to_end["nonce"],
        "request_ciphertext": end_to_end["ciphertext"],
    }

    reverse_hop_keys: List[bytes] = []

    for i in range(len(route) - 1, -1, -1):
        hop = route[i]
        ephemeral = X25519PrivateKey.generate()
        hop_key = derive_shared_key(
            private_key=ephemeral,
            peer_public_key=load_public_key_from_b64(hop.public_key_b64),
            context=f"hop:{hop.name}".encode("utf-8"),
        )
        reverse_hop_keys.insert(0, hop_key)

        layer_plain = current_layer
        if i != len(route) - 1:
            next_hop = route[i + 1]
            layer_plain = {
                "type": "relay",
                "next_host": next_hop.host,
                "next_port": next_hop.port,
                "inner_packet": current_layer,
            }

        encrypted_layer = encrypt_json(hop_key, layer_plain)
        current_layer = {
            "kind": "forward",
            "ephemeral_pub": dump_public_key_b64(ephemeral.public_key()),
            "nonce": encrypted_layer["nonce"],
            "ciphertext": encrypted_layer["ciphertext"],
        }

    return current_layer, session_key, reverse_hop_keys


def peel_backward_layers(packet: Dict[str, Any], hop_keys: List[bytes]) -> Dict[str, Any]:
    current = packet
    for hop_key in hop_keys:
        if current.get("kind") != "backward":
            raise ValueError("expected backward packet while peeling")
        current = decrypt_json(hop_key, current["nonce"], current["ciphertext"])
    return current


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Onion client")
    parser.add_argument("--route", default="route.json")
    parser.add_argument("--message", required=True)
    parser.add_argument("--client-id", default="client-A")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    print(args)
    route = load_route(args.route)

    packet, session_key, backward_keys = build_onion_packet(route, args.message, args.client_id)
    entry = route[0]

    with socket.create_connection((entry.host, entry.port), timeout=10) as sock:
        send_json(sock, packet)
        response = recv_json(sock)

    peeled = peel_backward_layers(response, backward_keys)
    if peeled.get("kind") != "exit_response":
        raise ValueError(f"unexpected response kind: {peeled.get('kind')}")

    plaintext = decrypt_json(session_key, peeled["response_nonce"], peeled["response_ciphertext"])
    print(json.dumps(plaintext, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
