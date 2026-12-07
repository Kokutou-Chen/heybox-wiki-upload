# 解释器、依赖与镜像源

> 本篇只负责一件事：**在什么解释器上跑、缺什么、从哪儿下**。跑法归属 `run-contract.md`。

## 1. 解释器单点

一个技能只认一个解释器，写在技能根目录的 `.venv` 里。理由：`pillow`/`numpy` 这类包跨版本行为会变（例如 NumPy 2.0 的 NEP 50 数值提升规则），混用解释器会让"同样的输入、同样的输出"失效。

探测顺序（`scripts/check_env.py` 已实现，不要手写第二份）：

1. `$SKILL_ROOT/.venv/bin/python`（Windows：`.venv\Scripts\python.exe`）—— **唯一无歧义选择**
2. 环境变量 `HEYBOX_WIKI_PYTHON` 显式指定的解释器
3. PATH 上的 `python` / `python3`：仅在版本满足 `requires-python` 且能 import 全部必需模块时采信，并打印 `reuse: global`

以上都失败 → **报错停下**，输出"缺少解释器 + 建 venv 的命令"，不要拿别的 Python 顶上。`sprite-gen` 把这条写成「폴백 금지」，原因是：兜底解释器缺 NumPy 时会在 import 阶段抛栈，现场看起来像代码 bug，实际是环境问题，排查成本极高。

## 2. 复用优先，安装其次

`check_env.py` 对每个依赖给三态：`present`（复用，不下载）/ `missing` / `version-low`。规则：

| 状态 | 动作 |
|---|---|
| present 且版本在范围内 | **直接复用**，在报告里写"复用全局，未下载" |
| present 但版本超范围 | 先在技能 `.venv` 装符合范围的版本；**不升级全局** |
| missing | 按下表选镜像安装，装到 `.venv` 或用户级，**不写系统目录** |

判定"可复用"必须同时满足：命令在 PATH 上可执行、`--version` 可解析、版本落在 `requires` 区间。只凭"我记得装过"不算。

## 3. 国内镜像源（下载前先看这张表）

| 生态 | 镜像 | 用法 |
|---|---|---|
| PyPI | 清华 `https://pypi.tuna.tsinghua.edu.cn/simple` | `pip install -i <url> pkg` 或写进 `.venv/pip.conf` |
| PyPI 备选 | 阿里 `https://mirrors.aliyun.com/pypi/simple/`、中科大 `https://mirrors.ustc.edu.cn/pypi/simple`、腾讯 `https://mirrors.cloud.tencent.com/pypi/simple` | 清华超时再换 |
| npm | `https://registry.npmmirror.com` | `npm i --registry=<url>` |
| pnpm | 同上 | `pnpm config set registry <url>` |
| GitHub Release | `https://ghfast.top/` / `https://gh-proxy.com/` 前缀 | `https://ghfast.top/https://github.com/OWNER/REPO/releases/download/TAG/FILE` |
| HuggingFace | `https://hf-mirror.com` | `HF_ENDPOINT=https://hf-mirror.com` |
| Go modules | `https://goproxy.cn` | `GOPROXY=https://goproxy.cn,direct` |
| Cargo | `https://rsproxy.cn` | 写 `~/.cargo/config.toml` |
| apt (Debian/Ubuntu) | `https://mirrors.aliyun.com/debian` / `https://mirrors.tuna.tsinghua.edu.cn/debian` | 换 `sources.list` 前先备份 |

**镜像写在哪里**：优先级 `命令行参数 > 技能内 .venv 配置 > 用户级配置 > 系统级`。改用户级/系统级配置属于"改动全局文件"，按 SKILL.md 规则 7 先报告。

## 4. 全局已有的东西不要重装

安装前逐项确认，命中即跳过：

- `pip show <pkg>` / `python -c "import x; print(x.__version__)"` 能拿到版本
- `where <bin>`（Windows）/ `command -v <bin>`（Unix）能拿到路径
- 便携版运行时（如 `C:\Dandothers\...\env\Scripts\python.exe`）只要版本满足，一样算 present

模板自带的三个脚本**只用标准库**，所以一个空环境也能跑——这是刻意设计：模板本身不该成为安装负担。

## 5. 写依赖声明的三条硬规矩

1. 声明版本区间，不写 `latest`：`pillow>=12.3,<13` 而不是 `pillow`
2. 直接把用到的包写进依赖，不靠别人的传递依赖带上（`numpy` 被 `pillow` 之外的东西带进来过，一旦上游改了就是静默崩溃）
3. 外部二进制单独列，写清"为什么要它"和"没有它时降级成什么"，例如：

| 二进制 | 为什么 | 没有时 |
|---|---|---|
| `ffmpeg` | 视频抽帧 | 该路线 blocked，其余路线照常 |
| `img2webp` | 带真 alpha 的 WebP | 退回 PNG 序列 + 警告 |
