#!/bin/zsh
# Double-click to start on macOS. The first run prepares a private Python in .venv.
cd "${0:A:h}" || exit 1
py=.venv/bin/python
if ! "$py" -c 'import tkinter, websocket' 2>/dev/null; then
  uv=$(command -v uv || ls /opt/homebrew/bin/uv /usr/local/bin/uv ~/.local/bin/uv 2>/dev/null | head -1)
  if [[ -z "$uv" ]]; then
    echo "需要先安装 uv：brew install uv，然后重新双击本文件。"
    exit 1
  fi
  echo "首次运行，正在准备 Python 3.13（约 25 MB）…"
  "$uv" venv --clear --managed-python --python 3.13 .venv &&
    "$uv" pip install --python "$py" -r requirements.txt || { echo "环境准备失败，请检查网络后重试。"; exit 1; }
fi
log="$HOME/Library/Application Support/CP33Watch"
mkdir -p "$log"
nohup "$py" -X utf8 -B src/main.py "$@" >"$log/console.log" 2>&1 &
disown
echo "CP33 Watch 已启动，可以关闭这个终端窗口。"
