# Onion Network (вариант на 15 баллов)

Реализация луковичной сети из 4 сетевых узлов и локального клиента:
- `relay1`
- `relay2`
- `relay3`
- `server` (конечный узел)

Используется вариант:
- двустороннее шифрование
- генерация сессионного ключа

## Что обеспечивает 15 баллов

1. Между клиентом и каждым хопом создается отдельный временный ключ (ephemeral X25519 + HKDF).
2. Полезная нагрузка дополнительно шифруется отдельным сессионным ключом клиент↔конечный сервер (тоже через X25519 + HKDF).
3. Ответ сервера идет обратно по тому же каналу и остается end-to-end зашифрованным для клиента.
4. Каждый relay знает только следующий адрес и не может расшифровать исходное сообщение.

## Криптография

- Обмен ключами: `X25519`
- Вывод симметричного ключа: `HKDF(SHA-256)`
- Шифрование: `AES-GCM` (аутентифицированное)

## Структура

- `onion/crypto_utils.py` — ключи, HKDF, AES-GCM, base64
- `onion/protocol.py` — JSON-over-TCP протокол
- `onion/node.py` — логика relay и exit server
- `onion/client.py` — сборка onion-пакета, отправка, обратная расшифровка
- `generate_keys.py` — генерация ключей и `route.json`
- `docker-compose.yml` — запуск 4 узлов + client profile

## Запуск локально (без Docker)

1. Установить зависимости:
```bash
pip install -r requirements.txt
```

2. Сгенерировать ключи и маршрут:
```bash
python3 generate_keys.py --local --route route.local.json
```

3. В четырех отдельных терминалах поднять узлы:
```bash
python3 -m onion.node --name relay1 --mode relay --port 9001 --private-key keys/relay1_private.b64
python3 -m onion.node --name relay2 --mode relay --port 9002 --private-key keys/relay2_private.b64
python3 -m onion.node --name relay3 --mode relay --port 9003 --private-key keys/relay3_private.b64
python3 -m onion.node --name server --mode server --port 9004 --private-key keys/server_private.b64
```

4. Отправить сообщение клиентом:
```bash
python3 -m onion.client --route route.local.json --client-id student --message "Секретные данные"
```

Клиент получит JSON-ответ от конечного сервера с `echo`.

## Запуск в Docker

1. Сгенерировать ключи и маршрут для docker-сетевых имен:
```bash
python3 generate_keys.py --route route.json
```

2. Поднять relay/server:
```bash
docker compose up -d relay1 relay2 relay3 server
```

3. Отправить тестовое сообщение:
```bash
docker compose run --rm client python -m onion.client --route route.json --client-id student --message "Секретные данные"
```

4. Остановить:
```bash
docker compose down
```

## Деплой на 4 VM через Ansible

Готовый деплой лежит в директории `ansible/`.

Быстрый старт:
```bash
cd ansible
cp inventories/production/hosts.ini.example inventories/production/hosts.ini
# при необходимости скорректировать hosts.ini под ваши IP/пользователей
ansible-playbook -K playbooks/deploy.yml
```

Подробная инструкция:
- `ansible/README.md`

## Как проверить деплой

0. Перед деплоем проверить SSH-доступ до всех VM:
```bash
cd ansible
ansible onion_nodes -m ping
```

1. Проверить статус сервиса на всех узлах:
```bash
cd ansible
ansible onion_nodes -b -K -a "systemctl is-active onion-node.service && systemctl is-enabled onion-node.service"
```

2. Проверить, что порты слушаются:
```bash
cd ansible
ansible onion_nodes -b -K -a "ss -ltn | grep -E ':(9001|9002|9003|9004)\\b'"
```

3. Отправить сообщение с локальной машины:
```bash
python3 -m onion.client --route ansible/generated/route.vm.json --client-id audit --message "ULTRA_SECRET_9f3a1"
```

4. Посмотреть журналы узлов:
```bash
cd ansible
ansible onion_nodes -b -K -a "journalctl -u onion-node.service -n 20 --no-pager"
```

Ожидание:
- клиент получает JSON с `echo`
- relay логируют только факт пересылки на следующий хоп
- server логирует только метаданные запроса, без plaintext сообщения

## Почему relay не читает данные

- Relay снимает только свой внешний слой AES-GCM, чтобы узнать, куда отправить пакет дальше.
- Внутри остается следующий шифрослой.
- Конечное сообщение (`message`) зашифровано отдельным сессионным ключом client↔server, которого у relay нет.
- На обратном пути relay так же пересылают только зашифрованные структуры и не получают end-to-end ключ.
- В логах по умолчанию plaintext сообщения не сохраняется.

Итого: plaintext доступен только клиенту и конечному серверу.
