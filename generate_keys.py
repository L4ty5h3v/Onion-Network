import argparse
import json
import os
from pathlib import Path

from onion.crypto_utils import generate_keypair_b64


DEFAULT_NODES = [
    ("relay1", "relay", "relay1", 9001),
    ("relay2", "relay", "relay2", 9002),
    ("relay3", "relay", "relay3", 9003),
    ("server", "server", "server", 9004),
]


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Generate keys and route.json")
    parser.add_argument("--out-dir", default="keys")
    parser.add_argument("--route", default="route.json")
    parser.add_argument("--local", action="store_true", help="use localhost addresses in route")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    route = {"route": []}

    for name, _mode, host, port in DEFAULT_NODES:
        private_b64, public_b64 = generate_keypair_b64()

        (out_dir / f"{name}_private.b64").write_text(private_b64 + "\n", encoding="utf-8")
        (out_dir / f"{name}_public.b64").write_text(public_b64 + "\n", encoding="utf-8")

        route["route"].append(
            {
                "name": name,
                "host": "127.0.0.1" if args.local else host,
                "port": port,
                "public_key": public_b64,
            }
        )

    with open(args.route, "w", encoding="utf-8") as f:
        json.dump(route, f, ensure_ascii=False, indent=2)

    print(f"keys generated in {os.path.abspath(args.out_dir)}")
    print(f"route written to {os.path.abspath(args.route)}")


if __name__ == "__main__":
    main()
