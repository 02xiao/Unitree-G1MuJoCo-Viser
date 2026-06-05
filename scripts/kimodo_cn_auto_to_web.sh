#!/usr/bin/env bash
set -euo pipefail

# ------------------------------------------------------------
# Robust conda activation
# ------------------------------------------------------------
activate_conda_env() {
  local env_name="kimodo_server"

  if command -v conda >/dev/null 2>&1; then
    local conda_base
    conda_base="$(conda info --base 2>/dev/null || true)"
    if [ -n "$conda_base" ] && [ -f "$conda_base/etc/profile.d/conda.sh" ]; then
      # shellcheck disable=SC1090
      source "$conda_base/etc/profile.d/conda.sh"
      conda activate "$env_name"
      return 0
    fi
  fi

  for p in \
    "/opt/conda/etc/profile.d/conda.sh" \
    "/home/devuser/miniconda3/etc/profile.d/conda.sh" \
    "/home/devuser/anaconda3/etc/profile.d/conda.sh" \
    "/home/devuser/.conda/etc/profile.d/conda.sh"
  do
    if [ -f "$p" ]; then
      # shellcheck disable=SC1090
      source "$p"
      conda activate "$env_name"
      return 0
    fi
  done

  if [ -x "/home/devuser/.conda/envs/${env_name}/bin/python" ]; then
    export PATH="/home/devuser/.conda/envs/${env_name}/bin:$PATH"
    export CONDA_DEFAULT_ENV="$env_name"
    return 0
  fi

  echo "错误：无法激活 conda 环境 ${env_name}。"
  echo "请检查 conda 是否可用，或者 kimodo_server 环境是否存在。"
  exit 1
}

activate_conda_env

# ------------------------------------------------------------
# Fixed project paths
# ------------------------------------------------------------
KIMODO_DIR="/workspace/kimodo"
ZSMT_DIR="/workspace/robot_projects/Zero-Shot-Motion-Tracking"
SCRIPT_DIR="/workspace/robot_projects/scripts"
OUT_DIR="/workspace/robot_projects/kimodo_outputs"
LOG_DIR="/workspace/robot_projects/logs"

# 固定默认参数：用户不需要每次输入
DIFFUSION_STEPS="50"
PORT="9878"
VIS_FPS="10"

mkdir -p "$OUT_DIR" "$LOG_DIR"

echo "============================================================"
echo " Kimodo 中文动作提示词 → MuJoCo / Viser Web 动态展示"
echo "============================================================"
echo
echo "流程："
echo "中文动作描述 → 自动生成英文 Kimodo Prompt → Kimodo 生成 CSV/NPZ"
echo "→ MuJoCo tracking → Viser Web 动态展示"
echo
echo "固定默认参数："
echo "diffusion_steps = ${DIFFUSION_STEPS}"
echo "Web port        = ${PORT}"
echo "vis-fps         = ${VIS_FPS}"
echo
echo "说明：不会修改当前已经跑通的 pipeline.web_mujoco_tracking_viser。"
echo

read -r -p "请输入中文动作提示词: " ZH_PROMPT

if [ -z "$ZH_PROMPT" ]; then
  echo "错误：中文动作提示词不能为空。"
  exit 1
fi

echo
echo "==== 自动生成英文 Kimodo Prompt ===="
EN_PROMPT="$(python "$SCRIPT_DIR/zh_to_kimodo_prompt.py" "$ZH_PROMPT")"

echo
echo "中文输入："
echo "$ZH_PROMPT"
echo
echo "自动生成的英文 Prompt："
echo "$EN_PROMPT"
echo

read -r -p "是否使用这个英文 Prompt？输入 y 使用；输入 e 手动编辑: " PROMPT_CHOICE

if [ "$PROMPT_CHOICE" = "e" ]; then
  echo
  read -r -p "请输入你修改后的英文 Prompt: " EN_PROMPT_EDITED
  if [ -z "$EN_PROMPT_EDITED" ]; then
    echo "错误：英文 Prompt 不能为空。"
    exit 1
  fi
  EN_PROMPT="$EN_PROMPT_EDITED"
elif [ "$PROMPT_CHOICE" != "y" ]; then
  echo "已取消。"
  exit 0
fi

echo
read -r -p "请输入动作文件名英文标识，默认 demo_motion: " NAME
NAME="${NAME:-demo_motion}"

SAFE_NAME="$(python - <<PY
import re
name = """$NAME"""
name = re.sub(r"[^A-Za-z0-9_\\-]+", "_", name).strip("_")
print(name or "demo_motion")
PY
)"

echo
read -r -p "请输入动作时长秒数，推荐 5-10 秒，默认 6: " DURATION
DURATION="${DURATION:-6}"

python - <<PY
duration = float("$DURATION")
if duration <= 0:
    raise SystemExit("错误：动作时长必须大于 0 秒。")
if duration > 20:
    raise SystemExit("错误：当前建议不要超过 20 秒，避免生成和 Web 展示时间过长。")
PY

CSV_PATH="${OUT_DIR}/${SAFE_NAME}.csv"
NPZ_PATH="${OUT_DIR}/${SAFE_NAME}.npz"
META_PATH="${OUT_DIR}/${SAFE_NAME}_prompt.txt"
KIMODO_LOG="${LOG_DIR}/kimodo_${SAFE_NAME}.log"
WEB_LOG="${LOG_DIR}/web_${SAFE_NAME}.log"

echo
echo "============================================================"
echo " 执行配置"
echo "============================================================"
echo "中文 Prompt : $ZH_PROMPT"
echo "英文 Prompt : $EN_PROMPT"
echo "动作名      : $SAFE_NAME"
echo "时长        : ${DURATION}s"
echo "diffusion   : $DIFFUSION_STEPS"
echo "端口        : $PORT"
echo "vis-fps     : $VIS_FPS"
echo "CSV 输出    : $CSV_PATH"
echo "NPZ 输出    : $NPZ_PATH"
echo

read -r -p "确认开始？输入 y 继续: " CONFIRM

if [ "$CONFIRM" != "y" ]; then
  echo "已取消。"
  exit 0
fi

echo
echo "==== 检查端口占用 ===="
if ss -lntp | grep -q ":${PORT} "; then
  echo "错误：端口 ${PORT} 已被占用。"
  echo "请先停止当前正在运行的 Viser/MuJoCo 程序，或者手动杀掉占用进程。"
  echo
  ss -lntp | grep ":${PORT} " || true
  echo
  echo "如果确认要停止旧进程，可以先在旧终端按 Ctrl+C。"
  exit 1
fi

cat > "$META_PATH" <<EOF
Chinese prompt:
$ZH_PROMPT

English prompt used by Kimodo:
$EN_PROMPT

Name:
$SAFE_NAME

Duration:
$DURATION

Diffusion steps:
$DIFFUSION_STEPS

Port:
$PORT

Vis FPS:
$VIS_FPS
EOF

echo
echo "==== Step 1: 调用 Kimodo 生成动作 ===="
cd "$KIMODO_DIR"

TEXT_ENCODER_DEVICE=cuda \
kimodo_gen \
  "$EN_PROMPT" \
  --model Kimodo-G1-RP-v1 \
  --duration "$DURATION" \
  --diffusion_steps "$DIFFUSION_STEPS" \
  --output "${OUT_DIR}/${SAFE_NAME}" \
  2>&1 | tee "$KIMODO_LOG"

echo
echo "==== Step 2: 检查 Kimodo 输出文件 ===="
if [ ! -f "$CSV_PATH" ]; then
  echo "错误：CSV 没有生成：$CSV_PATH"
  exit 1
fi

if [ ! -f "$NPZ_PATH" ]; then
  echo "错误：NPZ 没有生成：$NPZ_PATH"
  exit 1
fi

ls -lh "$CSV_PATH" "$NPZ_PATH" "$META_PATH"

echo
echo "==== Step 3: 检查 CSV 数据形状 ===="
python - <<PY
import pandas as pd
csv_path = "$CSV_PATH"
df = pd.read_csv(csv_path)
print("CSV:", csv_path)
print("shape:", df.shape)
print(df.head())
PY

echo
echo "==== Step 4: 启动 MuJoCo + Viser Web 动态展示 ===="
echo
echo "请打开平台页面："
echo "https://bebda85523b8400fac916c95ecb92f6d.edge01.databall.tech/rerun/"
echo
echo "注意：这个终端不要关闭。"
echo "如果终端持续打印 loop / step / root_h，说明 MuJoCo 后端正在运行。"
echo

cd "$ZSMT_DIR"

python -m pipeline.web_mujoco_tracking_viser \
  --csv "$CSV_PATH" \
  --duration "$DURATION" \
  --port "$PORT" \
  --loops 0 \
  --vis-fps "$VIS_FPS" \
  2>&1 | tee "$WEB_LOG"
