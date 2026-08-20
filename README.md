# Onion Network

Multi-hop encrypted relay network with Docker and Ansible-based multi-VM deployment.

![Python](https://img.shields.io/badge/Python-3.11%2B-3776AB?logo=python&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-ready-2496ED?logo=docker&logoColor=white)
![Ansible](https://img.shields.io/badge/Ansible-ready-EE0000?logo=ansible&logoColor=white)
![Linux](https://img.shields.io/badge/Linux-ready-FCC624?logo=linux&logoColor=black)

## Overview

Onion Network is a portfolio project that routes messages through three encrypted relays before handing them to a final server. The main focus is secure transport, repeatable deployment, and operational clarity across Docker and multi-VM environments.

## Tech Stack

- Python
- X25519 key exchange
- HKDF with SHA-256
- AES-GCM authenticated encryption
- Docker and Docker Compose
- Ansible inventory, templates, and playbooks
- Linux and systemd
- SSH-based orchestration and service checks

## How it works

- The client builds a layered onion payload for `relay1`, `relay2`, `relay3`, and the final `server`.
- Each relay removes exactly one encryption layer and forwards the packet to the next hop.
- The exit server decrypts the inner payload, processes the message, and returns the response.
- Relays only know the next destination and never see the plaintext end-to-end message.

## Docker deployment

Generate keys and a route file, then bring the network up with Docker Compose:

```bash
python3 generate_keys.py --route route.json
docker compose up -d --build relay1 relay2 relay3 server
docker compose --profile tools run --rm client \
  python -m onion.client --route route.json --client-id demo --message "hello"
docker compose down
```

## Multi-VM deployment with Ansible

The Ansible setup deploys the relay network across four VMs and installs `systemd` services on each node.

```bash
cd ansible
cp inventories/production/hosts.ini.example inventories/production/hosts.ini
ansible onion_nodes -m ping
ansible-playbook -K playbooks/deploy.yml
```

The playbook:

- generates node keys and a VM-specific route file
- copies code and dependencies to the target hosts
- installs private keys only on the matching node
- creates a dedicated service account
- installs and enables `onion-node.service`

## Verification / troubleshooting

- Check SSH reachability:

```bash
cd ansible
ansible onion_nodes -m ping
```

- Check `systemd` status:

```bash
cd ansible
ansible onion_nodes -b -K -a "systemctl is-active onion-node.service && systemctl is-enabled onion-node.service"
```

- Check listening ports:

```bash
cd ansible
ansible onion_nodes -b -K -a "ss -ltn | grep -E ':(9001|9002|9003|9004)\\b'"
```

- Inspect recent logs:

```bash
cd ansible
ansible onion_nodes -b -K -a "journalctl -u onion-node.service -n 20 --no-pager"
```

- If deployment needs key rotation, set `onion_regenerate_keys: true` in `inventories/production/group_vars/all.yml`.
