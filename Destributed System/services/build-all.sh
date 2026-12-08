#!/usr/bin/env bash
set -euo pipefail
export MSYS_NO_PATHCONV=1

# Последовательная сборка (-T 1) для экономии RAM на 8 ГБ ноутбуке.
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

echo "==> Проверка Maven..."
if command -v mvn >/dev/null 2>&1; then
  echo "Используется локальный mvn: $(mvn -version | head -n 1)"
  mvn -T 1 clean test package
else
  echo "Локальный mvn не найден, используем контейнер maven:3.9-eclipse-temurin-25..."
  docker run --rm \
    -v "$SCRIPT_DIR:/workspace" \
    -v "$HOME/.m2:/root/.m2" \
    -w /workspace \
    maven:3.9-eclipse-temurin-25 \
    mvn -T 1 clean test package
fi

echo "==> Сборка завершена успешно!"
echo "CLI JAR: $SCRIPT_DIR/shop-cli/target/shop-cli.jar"
