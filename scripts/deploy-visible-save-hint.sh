#!/usr/bin/env bash
# 把「保存被拦下时错误提示显眼化」的修复从仓库同步到 /opt 安装。
# 用法：sudo bash scripts/deploy-visible-save-hint.sh
set -euo pipefail

SRC=/home/zhang/Vault/Code/clip-llm0.2-dev-workbuddy/src/clipllm02
DST=/opt/clipllm02/src/clipllm02
FILES=(settings.py studio/settings_dialog.py studio/settings_skin.py)
STAMP=$(date +%Y%m%d-%H%M%S)
BAK=/home/zhang/.hermes/cache/scratch/clip-opt-backup-$STAMP

if [[ $EUID -ne 0 ]]; then
  echo "请用 sudo 运行：sudo bash $0" >&2
  exit 1
fi

mkdir -p "$BAK"
for f in "${FILES[@]}"; do
  mkdir -p "$BAK/$(dirname "$f")"
  cp -a "$DST/$f" "$BAK/$f"
done
echo "已备份原文件到：$BAK"

for f in "${FILES[@]}"; do
  cp "$SRC/$f" "$DST/$f"
  chown root:root "$DST/$f"
  chmod 664 "$DST/$f"
  diff -q "$SRC/$f" "$DST/$f"
done
echo "部署完成且与仓库一致。请退出托盘里的 clip-llm 后重新运行 clipllm02-desktop。"
echo "回滚：sudo cp -a $BAK/settings.py $BAK/studio/. $DST/  （按备份目录内路径逐文件恢复）"
