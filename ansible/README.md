# Ansible deploy (4 VM for nodes, local client)

Deploy topology:
- `onion_relay1` (relay1)
- `onion_relay2` (relay2)
- `onion_relay3` (relay3)
- `onion_server` (final server)

The client runs from your local machine using the generated `route.vm.json`.

Playbook actions:
1. Generates node keypairs on the control machine (once by default).
2. Builds `route.vm.json` with relay/server IPs from inventory.
3. Copies code and dependencies to all node VMs.
4. Copies node private keys only to corresponding relay/server hosts.
5. Creates a dedicated system user and installs dependencies into a virtualenv.
6. Installs a hardened `onion-node.service` on relay1/relay2/relay3/server.

## 1) Prepare inventory

```bash
cd ansible
cp inventories/production/hosts.ini.example inventories/production/hosts.ini
```

The example already contains the current VM mapping:
- `relay1` -> `10.211.55.6` as `worker1`
- `relay2` -> `10.211.55.7` as `worker2`
- `server` -> `10.211.55.9` as `master1`
- `relay3` -> `10.211.55.10` as `worker3`

`inventories/production/hosts.ini` is gitignored, so you can safely adjust it locally.

## 2) Run deploy

Before running the playbook, confirm that SSH access works:

```bash
cd ansible
ansible onion_nodes -m ping
```

If `ping` fails with `Permission denied (publickey,password)`, fix SSH access first and only then rerun the deploy.

```bash
cd ansible
ansible onion_nodes -m ping
```

Then run the deployment:

```bash
cd ansible
ansible-playbook -K playbooks/deploy.yml
```

If your SSH key is custom:

```bash
ansible-playbook -i inventories/production/hosts.ini \
  -K \
  --private-key ~/.ssh/id_ed25519 \
  playbooks/deploy.yml
```

## 3) Send test message from your local machine

After deploy, stay on your local machine and run from the project root:

```bash
python3 -m onion.client --route ansible/generated/route.vm.json --client-id audit --message "ULTRA_SECRET_9f3a1"
```

Expected:
- client command returns JSON with `echo`
- on relay logs: only forwarding messages
- on server log: only request metadata is visible, not plaintext

## 4) Verify the deployment

Check that the service is running on every node:

```bash
cd ansible
ansible onion_nodes -b -K -a "systemctl is-active onion-node.service && systemctl is-enabled onion-node.service"
```

Check that the expected ports are listening:

```bash
cd ansible
ansible onion_nodes -b -K -a "ss -ltn | grep -E ':(9001|9002|9003|9004)\\b'"
```

Read the last logs from every node:

```bash
cd ansible
ansible onion_nodes -b -K -a "journalctl -u onion-node.service -n 20 --no-pager"
```

Expected log behavior:
- `relay1`, `relay2`, `relay3` log only the next hop forwarding
- `server` logs `client_id` and message size, but not the plaintext body

## Optional

To force key rotation on next deploy, set in `inventories/production/group_vars/all.yml`:

```yaml
onion_regenerate_keys: true
```
