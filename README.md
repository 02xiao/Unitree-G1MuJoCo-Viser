# Kimodo + MuJoCo + Viser Web 动态展示

本仓库用于在平台容器中部署 Kimodo → MuJoCo → Viser Web 的机器人动作动态展示流程。

目标效果是：

```
用户输入动作提示词
→ Kimodo 生成 G1 humanoid 动作数据
→ MuJoCo 后端运行 tracking
→ Viser Web 在浏览器中实时显示 G1 机器人动作
```

这里的 Web 展示不是播放 MP4 视频，而是把 MuJoCo 仿真中实时更新的机器人状态同步到浏览器 3D 场景中。

## 1. 当前仓库内容

当前仓库已经包含 Web 动态展示所需的轻量代码和小型运行资产。

```
.
├── assets/
│   ├── mesh/
│   │   └── G1/
│   │       ├── *.stl
│   │       ├── LICENSE
│   │       └── README.md
│   ├── proto_g1/
│   │   ├── g1_bm_box_feet.xml
│   │   ├── g1_holo_compat.xml
│   │   └── g1_holo_compat_web.xml
│   └── proto_tracker/
│       ├── unified_pipeline.onnx
│       └── unified_pipeline.yaml
├── pipeline/
│   └── web_mujoco_tracking_viser.py
├── scripts/
│   ├── kimodo_cn_auto_to_web.sh
│   └── zh_to_kimodo_prompt.py
├── .gitignore
└── README.md
```

各部分作用如下：

| 路径 | 作用 |
| --- | --- |
| `scripts/kimodo_cn_auto_to_web.sh` | 一键交互式启动脚本：输入中文动作描述、动作文件名、动作时长，然后自动生成动作并启动 Web 展示。 |
| `scripts/zh_to_kimodo_prompt.py` | 中文动作描述到英文 Kimodo prompt 的规则化脚本。 |
| `pipeline/web_mujoco_tracking_viser.py` | MuJoCo tracking + Viser Web 动态展示主脚本。 |
| `assets/proto_tracker/unified_pipeline.onnx` | G1 tracking 使用的 ONNX tracker 模型，小型运行资产，约 22MB。 |
| `assets/proto_tracker/unified_pipeline.yaml` | ONNX tracker 配套配置文件。 |
| `assets/proto_g1/*.xml` | G1 humanoid 的 MuJoCo XML / MJCF 配置。 |
| `assets/mesh/G1/*.stl` | G1 humanoid 的可视化 mesh，用于 Web 端显示机器人外形。 |

当前仓库大小约 **67MB**，其中：

- `assets/proto_tracker` 约 22MB
- `assets/proto_g1` 约 112KB
- `assets/mesh/G1` 约 45MB

这些是小型运行资产，不是几十 GB 的大模型权重。

## 2. 当前仓库不包含的内容

本仓库没有上传 Kimodo 运行所需的大模型权重，也没有上传运行生成结果。

以下内容**不应该**提交到本仓库：

```
base_models/
text_encoders/
text_encoders_merged/
*.safetensors
*.ckpt
*.pth
*.pt
kimodo_outputs/
zsmt_outputs/
logs/
*.csv
*.npz
*.mp4
*.log
```

| 类型 | 为什么不提交 |
| --- | --- |
| `base_models/` | 通常包含大语言模型或基础模型，体积可能非常大。 |
| `text_encoders/` / `text_encoders_merged/` | Kimodo 文本编码相关模型，属于运行环境资产，不进入代码仓库。 |
| `*.safetensors` / `*.ckpt` / `*.pth` / `*.pt` | 常见模型权重文件，可能达到 GB 级或几十 GB。 |
| `kimodo_outputs/` | Kimodo 每次运行生成的 CSV / NPZ 动作结果，属于运行输出。 |
| `zsmt_outputs/` | 旧 MP4 录制流程的输出结果，当前 Web 动态展示不依赖它。 |
| `logs/` / `*.log` | 运行日志，不属于源码或部署资产。 |
| `*.csv` / `*.npz` / `*.mp4` | 运行生成结果，不提交到仓库。 |

## 3. 平台容器中需要提前存在的目录

本仓库不是完整的大模型镜像。平台容器中仍然需要提前准备以下目录和环境。

### 3.1 Kimodo 项目目录

```
/workspace/kimodo
```

用途：

- Kimodo 开源项目源码
- `kimodo_gen` 命令来源
- Kimodo-G1-RP-v1 等动作生成模型的调用入口

一键脚本会进入这个目录调用 Kimodo 生成动作。

### 3.2 Zero-Shot-Motion-Tracking 项目目录

```
/workspace/robot_projects/Zero-Shot-Motion-Tracking
```

用途：

- MuJoCo tracking 主项目
- `pipeline.run_g1_zeroshot`
- `pipeline.proto_bridge`
- `pipeline.deploy.mujoco_runner`
- `pipeline.deploy.motion_utils`
- `pipeline.deploy.state_utils`

本仓库中的 `pipeline/web_mujoco_tracking_viser.py` 是补充到这个项目里的 Web 动态展示入口，不是完整替代整个 Zero-Shot-Motion-Tracking 项目。

### 3.3 大模型目录

```
/workspace/robot_projects/base_models
```

用途：

- 平台预置的大语言模型或基础模型
- 例如 Meta-Llama-3-8B-Instruct 等

这些文件体积较大，不提交到 GitLab。

### 3.4 文本编码模型目录

```
/workspace/robot_projects/text_encoders
/workspace/robot_projects/text_encoders_merged
```

用途：

- Kimodo 文本编码相关模型
- 合并后的文本编码模型

这些文件同样不提交到 GitLab。

### 3.5 Conda 环境

```
kimodo_server
```

用途：

- 运行 Kimodo
- 运行 MuJoCo
- 运行 onnxruntime
- 运行 viser
- 运行 trimesh / numpy / yaml 等依赖

运行前需要激活：

```bash
conda activate kimodo_server
```

## 4. 部署方式

假设本仓库位于：

```
/workspace/robot_projects/kimodo_mujoco_release
```

### 4.1 进入仓库

```bash
cd /workspace/robot_projects/kimodo_mujoco_release
```

### 4.2 同步 Web tracking 主脚本

把本仓库中的 Web tracking 脚本复制到 Zero-Shot-Motion-Tracking 项目中：

```bash
cp pipeline/web_mujoco_tracking_viser.py \
  /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/
```

### 4.3 同步 tracker 与 G1 资产

```bash
mkdir -p /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/proto_tracker
mkdir -p /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/proto_g1
mkdir -p /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/mesh
```

复制 ONNX tracker 和 YAML：

```bash
cp assets/proto_tracker/unified_pipeline.onnx \
  /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/proto_tracker/
cp assets/proto_tracker/unified_pipeline.yaml \
  /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/proto_tracker/
```

复制 G1 XML：

```bash
cp assets/proto_g1/*.xml \
  /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/proto_g1/
```

复制 G1 mesh：

```bash
rm -rf /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/mesh/G1
cp -r assets/mesh/G1 \
  /workspace/robot_projects/Zero-Shot-Motion-Tracking/pipeline/assets/mesh/
```

### 4.4 同步一键启动脚本

```bash
mkdir -p /workspace/robot_projects/scripts
cp scripts/kimodo_cn_auto_to_web.sh \
  /workspace/robot_projects/scripts/
cp scripts/zh_to_kimodo_prompt.py \
  /workspace/robot_projects/scripts/
chmod +x /workspace/robot_projects/scripts/kimodo_cn_auto_to_web.sh
chmod +x /workspace/robot_projects/scripts/zh_to_kimodo_prompt.py
```

## 5. 一键运行

在平台容器终端执行：

```bash
conda activate kimodo_server
bash /workspace/robot_projects/scripts/kimodo_cn_auto_to_web.sh
```

脚本会提示输入：

- 请输入中文动作提示词
- 请输入动作文件名英文标识
- 请输入动作时长秒数

推荐动作时长：**5–10 秒**

示例输入：

| 字段 | 示例 |
| --- | --- |
| 中文动作提示词 | 一个人缓慢做太极推掌动作，身体保持平衡，双手向前推出再收回 |
| 动作文件名英文标识 | `taichi_push_pull_demo` |
| 动作时长秒数 | `8` |

脚本内部默认参数：

| 参数 | 默认值 | 含义 |
| --- | --- | --- |
| `diffusion_steps` | 50 | Kimodo 动作生成采样步数。当前默认 50，优先保证生成速度和稳定性。 |
| Web port | 9878 | Viser Web 服务端口。 |
| `vis-fps` | 10 | Web 场景更新帧率。不等于 MuJoCo 物理仿真频率。 |

## 6. Web 查看方式

脚本启动后，终端会持续打印类似日志：

```
loop=1 step=0/199 root_h=0.784
loop=1 step=50/199 root_h=0.789
loop=1 step=100/199 root_h=0.789
```

这表示 MuJoCo tracking 后端正在循环运行。

平台 Web 入口通常为：

```
/rerun/
```

或者平台实际暴露的 **9878** 端口入口。

正常情况下，浏览器中会看到：

- G1 humanoid 机器人
- 地面网格
- 机器人在 3D 场景中连续运动
- 右侧 Viser scene tree

## 7. 当前整体流程

完整运行链路如下：

```
用户输入中文动作提示词
↓
scripts/zh_to_kimodo_prompt.py
把中文描述规则化为英文 Kimodo prompt
↓
/workspace/kimodo/kimodo_gen
生成 G1 动作数据
↓
/workspace/robot_projects/kimodo_outputs/<motion_name>.csv
/workspace/robot_projects/kimodo_outputs/<motion_name>.npz
↓
pipeline.web_mujoco_tracking_viser
读取 CSV / NPZ
↓
convert_motion(...)
转换为 tracking 所需的 MotionPlayer 格式
↓
ONNX tracker 推理
↓
生成 PD targets
↓
写入 MuJoCo data.ctrl
↓
mujoco.mj_step(model, data)
推进 MuJoCo 仿真
↓
读取 data.geom_xpos / data.geom_xmat
↓
Viser 更新机器人 mesh 的 position / rotation
↓
浏览器 Web 页面实时看到 G1 机器人动作
```

## 8. 核心脚本说明

### 8.1 `scripts/kimodo_cn_auto_to_web.sh`

这是面向用户的一键入口。

主要职责：

- 读取用户中文动作描述
- 读取动作文件名
- 读取动作时长
- 调用 `zh_to_kimodo_prompt.py` 得到英文 prompt
- 调用 `kimodo_gen` 生成 CSV / NPZ
- 调用 `pipeline.web_mujoco_tracking_viser` 启动 MuJoCo + Viser Web

### 8.2 `scripts/zh_to_kimodo_prompt.py`

这是中文动作描述到英文 Kimodo prompt 的中间层。

当前不是大模型翻译，而是规则化 prompt 生成，目的是让中文输入变成更适合 Kimodo 的英文动作描述。

原因：

- Kimodo 对英文 prompt 更稳定
- 中文直接输入效果不能保证
- 规则化英文 prompt 更适合当前平台部署

### 8.3 `pipeline/web_mujoco_tracking_viser.py`

这是 Web 动态展示的核心脚本。

主要职责：

- 读取 CSV / NPZ / prompt 输入
- 转换动作格式
- 加载 ONNX tracker
- 加载 MuJoCo G1 模型
- 运行 tracking 控制循环
- 更新 Viser Web 3D 场景

内部关键链路：

```
ONNX tracker output
→ PD targets
→ data.ctrl
→ mujoco.mj_step(model, data)
→ data.geom_xpos / data.geom_xmat
→ Viser mesh handle position / rotation
```

## 9. 为什么不是直接播放视频

之前使用过 MP4 录制流程：

```
Kimodo / CSV
→ MuJoCo offscreen render
→ MP4
```

这个流程适合离线验证，但不是最终平台 Web 展示目标。

当前目标是：

- MuJoCo 后端持续运行
- Viser Web 实时展示机器人状态
- 浏览器看到的是动态仿真状态，不是视频文件

因此本仓库使用 `web_mujoco_tracking_viser.py`，而不是只依赖 `record_video.py`。

## 10. 为什么仓库里包含 ONNX / STL / XML

本仓库包含：

- `unified_pipeline.onnx`
- `unified_pipeline.yaml`
- `g1_holo_compat.xml`
- `g1_holo_compat_web.xml`
- G1 STL mesh

原因：

- 这些是 Web 动态展示运行所需的小型运行资产
- 总体约 67MB
- 不是几十 GB 的生成模型权重
- 便于平台部署时直接同步使用

但本仓库**不包含**：

- Meta-Llama-3-8B-Instruct
- Kimodo 大模型权重
- text encoder 大模型权重
- `*.safetensors`

这些需要由平台镜像或挂载目录提供。

## 11. 常见问题排查

### 11.1 页面没有打开

先确认后端进程是否存在：

```bash
ps aux | grep web_mujoco_tracking_viser
```

确认端口是否监听：

```bash
ss -lntp | grep 9878
```

如果端口没有监听，说明 Web 服务没有正常启动。

### 11.2 终端一直打印 loop / step，但浏览器空白

这通常说明 MuJoCo 后端还在运行，但 Web 路由或 WebSocket 连接可能不稳定。

检查：

- 平台是否正确暴露 9878 端口
- `/rerun/` 是否映射到 Viser 服务
- 浏览器是否真正连到对应 WebSocket

### 11.3 机器人显示一会儿又消失

优先检查：

- 浏览器是否断开 WebSocket
- 平台 proxy 是否支持长连接
- Viser 服务是否仍在运行
- 终端是否还在打印 loop / step

如果终端仍在持续打印 loop / step，说明 MuJoCo tracking 后端没有停止，问题更可能在 Web 路由或浏览器连接侧。

### 11.4 Kimodo 生成很慢

这是正常现象。Kimodo 生成动作时会加载模型并执行 diffusion 采样，时间会明显长于普通脚本启动。

当前默认：

```
diffusion_steps = 50
```

如果希望生成质量更高，可以提高步数；如果希望更快，可以降低步数。

### 11.5 中文 prompt 效果不好

当前中文到英文是规则化转换，不是完整大模型翻译。

建议中文输入尽量包含：

- 动作类型
- 动作速度
- 手臂动作
- 身体重心
- 是否转身
- 是否保持平衡
- 动作风格

例如：

```
一个人缓慢做太极云手动作，双手在身体前方水平画圆，身体左右轻微转动，重心平稳移动
```

## 12. 推荐的中文输入格式

建议使用：

```
一个人 + 动作风格 + 速度 + 身体动作 + 手臂动作 + 重心/平衡要求
```

示例：

- 一个人缓慢做太极推掌动作，身体保持平衡，双手向前推出再慢慢收回
- 一个人做缓慢舞蹈动作，身体左右轻轻摆动，双手画大弧线，最后回到稳定站立姿态
- 一个人缓慢做太极云手动作，双手在身体前方水平移动，身体轻微转身，双脚基本保持稳定

## 13. GitLab 维护规则

提交前建议检查：

```bash
find . -type f -size +100M -ls
find . -type f | grep -E '\.(safetensors|ckpt|pth|pt|csv|npz|mp4|log)$' || true
```

正常情况下，上面两条命令都不应该输出大模型权重或运行结果。

**允许提交：**

- `README.md`
- `.gitignore`
- `scripts/`
- `pipeline/`
- `assets/proto_tracker/`
- `assets/proto_g1/`
- `assets/mesh/G1/`

**不允许提交：**

```
base_models/
text_encoders/
text_encoders_merged/
kimodo_outputs/
zsmt_outputs/
logs/
*.safetensors
*.ckpt
*.pth
*.pt
*.csv
*.npz
*.mp4
*.log
```

## 14. 本地拉取方式

在本地电脑执行：

```bash
mkdir -p /home/xh2204/kimodo
cd /home/xh2204/kimodo
git clone git@jihulab.com:databall-group/product/kimodo_mujoco.git
cd kimodo_mujoco
```

本地拉到的是轻量运行包和小型运行资产，不会拉取几十 GB 的大模型权重。

## 15. 当前状态总结

当前仓库已经包含：

- 一键启动脚本
- 中文 prompt 规则化脚本
- MuJoCo + Viser Web 动态展示脚本
- G1 tracker ONNX / YAML
- G1 MuJoCo XML
- G1 STL mesh

当前仓库**没有**包含：

- Kimodo 大模型权重
- LLM 大模型权重
- text encoder 大模型权重
- 运行生成的 CSV / NPZ / MP4 / log

因此本仓库适合作为平台部署层代码仓库，用于把已有 Kimodo / Zero-Shot-Motion-Tracking 环境接入 Web 端动态展示。
