#!/bin/bash
# macOS 双击启动。第一次会自动安装依赖，需要联网几分钟。
cd "$(dirname "$0")" || exit 1
if command -v uv >/dev/null 2>&1; then
  exec uv run --no-dev open-grade "$@"
fi
for py in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v $py >/dev/null 2>&1 && $py -c 'import sys; sys.exit(sys.version_info < (3, 10))'; then
    [ -d .venv ] || { echo "第一次启动，正在安装依赖…"; $py -m venv .venv && .venv/bin/pip install -q . || { rm -rf .venv; echo "安装失败，请检查网络后重试。"; read -r; exit 1; }; }
    exec .venv/bin/python -m opengrade "$@"
  fi
done
echo "需要 Python 3.10 以上。请到 https://www.python.org/downloads/ 安装后再双击本文件。"
read -r
