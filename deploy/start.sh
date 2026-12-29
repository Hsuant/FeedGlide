#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."

mkdir -p state
port=$(python3 -c 'from server import PORT; print(PORT)')
url=http://127.0.0.1:$port
if python3 -c 'import socket, sys; socket.create_connection(("127.0.0.1", int(sys.argv[1])), 1).close()' "$port" 2>/dev/null; then
    echo "端口 $port 已被占用" >&2
    exit 1
fi

nohup python3 server.py >>state/server.log 2>&1 &
pid=$!
for i in {1..20}; do
    if ! kill -0 "$pid" 2>/dev/null; then
        break
    fi
    if python3 -c 'import sys, urllib.request; urllib.request.urlopen(sys.argv[1], timeout=1).close()' "$url/" >/dev/null 2>&1; then
        echo "API 已启动 $url，停止命令 kill $pid，日志 state/server.log"
        if read -rp "执行一次抓取？输入 1 执行，0 退出 " choice && [[ "$choice" == 1 ]]; then
            python3 run.py
        fi
        exit 0
    fi
    sleep 0.5
done
kill "$pid" 2>/dev/null || true
echo "API 启动失败，请检查 state/server.log" >&2
exit 1
