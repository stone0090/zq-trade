#!/bin/bash
# ZQ-Trade 本地启动脚本 (Git Bash / WSL / Linux / macOS)
set -e
cd "$(dirname "$0")"

if [ -f "venv/Scripts/python.exe" ]; then
    PYTHON="venv/Scripts/python.exe"
elif [ -f "venv/bin/python" ]; then
    PYTHON="venv/bin/python"
else
    echo "未找到 venv，请先创建虚拟环境并安装 requirements.txt。"
    exit 1
fi

echo "[ZQ-Trade] 启动服务 http://${ZQ_HOST:-127.0.0.1}:${ZQ_PORT:-8000}"
echo "[ZQ-Trade] 按 Ctrl+C 停止"
exec "$PYTHON" scripts/serve.py
