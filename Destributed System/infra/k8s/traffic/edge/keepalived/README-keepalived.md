# HAProxy + Keepalived в среде Windows 10 / WSL2 / Docker Desktop

На Windows 10 Docker Desktop работает внутри изолированной VM WSL2, поэтому протокол **VRRP (L2 multicast)** недоступен напрямую на Windows loopback (`127.0.0.1`).

Для честной и воспроизводимой работы реализованы два контура:
1. **Рабочий Edge-балансировщик (`../docker-compose.edge.yml`):** запускает HAProxy на `http://localhost:8080` (статистика на `http://localhost:8404/stats`) и направляет трафик на `Istio IngressGateway` (`NodePort 30080`).
2. **Изолированный стенд VRRP failover (`docker-compose.keepalived-demo.yml`):** поднимает два лёгких контейнера (`keepalived-master` и `keepalived-backup`) в общей bridge-сети `172.28.0.0/24` с правами `NET_ADMIN`. Плавающий VIP `172.28.0.100` изначально принадлежит `edge-master`, а при остановке `docker stop keepalived-master` автоматически мигрирует на `edge-backup`.
