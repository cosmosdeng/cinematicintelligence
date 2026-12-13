#!/usr/bin/env bash
# 统一运行环境（docs/INSTALL.md §6）：source 本文件后运行 backend/模型命令。
#   source scripts/dev_env.sh

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

export CUDA_VISIBLE_DEVICES="${CUDA_VISIBLE_DEVICES:-0}"

# 便携 PG 运行库
export LD_LIBRARY_PATH="$ROOT/tools/pg-root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"

# torch/WeMM 推理所需 NPP（缺失则回退 torch 实现，见 PRD §16.3）
NPP_LIB=$("$ROOT/.venv/bin/python" -c \
  'from importlib.metadata import distribution; print(distribution("nvidia-npp-cu12").locate_file("nvidia/npp/lib"))' \
  2>/dev/null || true)
if [ -n "$NPP_LIB" ]; then
  export LD_LIBRARY_PATH="$NPP_LIB${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi

echo "dev_env: CUDA_VISIBLE_DEVICES=$CUDA_VISIBLE_DEVICES"
echo "dev_env: LD_LIBRARY_PATH=$LD_LIBRARY_PATH"
