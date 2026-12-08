---
name: heybox-wiki-upload
display_name: 黑盒百科图片直传
description: "把参考资料整理成小黑盒百科词条，并把配图直传到 cdn.max-c.com 后再回填正文；当用户要求写/改黑盒百科词条、给词条配图、批量上传词条图片，或把 HTML 里的本地图片换成平台线上地址时使用。"
version: 1.2.0
author: "Personal"
examples_zh:
  - "把这篇文章整理成黑盒百科词条，图片一起传上去"
  - "词条里的图片裂了，帮我把本地图片传到平台再替换地址"
examples_en:
  - "Turn this reference page into a Heybox wiki entry and upload its images"
  - "Rewrite the img src in this entry HTML to the platform CDN"
---

# 黑盒百科图片直传

一句话定位：**输入「一份参考页面（任意站点）+ 它的配图」→ 输出「可直接粘贴进黑盒百科编辑器的正文 HTML，且图片已在 cdn.max-c.com 上可访问」**。

## 这个技能负责什么、不负责什么

| | |
|---|---|
| 负责 | 抓取参考页面 → 转写成平台编码习惯 → 配图落地 → 直传 CDN → 回填地址，以及这条链路的增量重跑与交付前门禁 |
| 不负责 | 写词条内容本身（不替你决定写什么）、平台的发布/审核流程、其他平台（非 `cdn.max-c.com`）的图床 |
| 交付物 | `<词条>.html`（完整页）、`<词条>-正文片段.html`（粘贴用）、`<词条>-平台版.html`、`<词条>-正文片段-平台版.html`、`pictures/xhh-map.json` |

## 硬性规则（不可协商，冲突时按编号优先）

1. **中间件单点**。抓取阶段的产出只能是 `build/page.html`（正文渲染后的 HTML）；后面三步只认这个文件，换来源只换抓取适配器 → `@references/workflow.md`
2. **解释器单点**。只用 `scripts/check_env.py` 探到的 Python（本技能仅需标准库 3.9+）；探测不到就停下报错，不拿任意 `python` 兜底 → `@references/interpreter.md`
3. **先探测再安装**。任何安装动作前必须先跑 `check_env.py`；本技能正常不需要装任何包 → `@references/interpreter.md`
4. **退出码 75 = 问用户**。`ask <原因>:` 后以 75 退出是提问，不是失败：不要自己回答、不要重试 → `@references/ask-protocol.md`
5. **百科 ID 只从参数来**。`--wiki` / `HEYBOX_WIKI_ID` / `wikis/<ID>.json` 三选一，代码里不写默认 ID；换百科只跑 `init`，不改脚本 → `@references/workflow.md#换百科模板化路径`
6. **图片只认 CDN**。正文里不许出现 `pictures/…` 相对路径，也不许留 `<a>` 标签；小图标转文字徽章 → `@references/qa-gate.md`
7. **文件名即 key**。图片文件名一旦上传就定稿，改名等于换地址，必须重跑 `sync` → `@references/workflow.md`
8. **登录态按批次管理**。签名会失效（更像使用次数限制而非固定 TTL），cookie 里 httpOnly 项必须齐；`check` 报 `sig_age_min` 仅供参照，接口回「请求失败了」就重采，别一份用到黑 → `@references/known-issues.md`
9. **交付前必须过门禁**。`workflow_guide.py --stage finish --gate` 非 0 不交付 → `@references/qa-gate.md`
10. **改动全局文件先报告**。装到 `~/.dsh/skills`、覆盖 `secrets/`、删除用户产物之前，先列路径与影响，等确认。

## 开始任何任务之前（固定三步，不要跳）

```bash
python scripts/check_env.py --json                                   # 1. 解释器与依赖
python scripts/capabilities.py --check                               # 2. 能力清单自检 + verb 列表
python scripts/workflow_guide.py --kind full --source <参考页面地址>   # 3. 只读向导
```

`workflow_guide.py` 只读：`ready` 才按 `pipeline` 执行；`needs-input` 按 `questions[].label` 提问，**不要**把 value 里的标识符念给用户；`blocked` 说明缺什么，不猜。

## 路由表（用户要什么 → 走哪条）

| 用户要什么 | 入口 | 契约 |
|---|---|---|
| 从零做一篇词条（连图片一起） | `workflow_guide --kind full` → `fetch` → `images` → `transcribe` → `sync` | `@references/workflow.md` |
| 换一个百科（新 WIKI_ID） | `init --wiki <WIKI_ID>` → 之后照常跑 | `@references/workflow.md#换百科模板化路径` |
| 已经抓好了 `build/page.html`，只想重出正文 | `transcribe` | `@references/workflow.md` |
| 图片改过/新增，重新上传并回填 | `sync` | `@references/workflow.md` |
| 正文图片裂了、要把本地路径换成线上地址 | `sync --rewrite-only` | `@references/workflow.md` |
| 只想确认登录态和签名还活着 | `check --wiki <ID>`（回报签名年龄） | `@references/known-issues.md` |
| 登录态缺失或过期（回 `请求失败了` / `请重新登录`） | `scripts/collect_secrets.js`（agent 跑）或 `mint_sig.js` | `@references/workflow.md#登录态怎么来` |
| 单张图调试 | `upload --wiki <ID> --file <path>` | `@references/workflow.md` |
| 签名失效（接口回「非法请求」） | 让用户跑 `scripts/mint_sig.js` 重采 | `@references/known-issues.md` |
| 交付前自查 | `workflow_guide --stage finish --gate` | `@references/qa-gate.md` |

## 执行契约（以一次完整任务为例）

```bash
# 0) 工作目录：pictures/、secrets/、产出 HTML 都在这里，默认当前目录
export HEYBOX_WIKI_ROOT=/abs/作品目录

# 1) 抓取：MediaWiki 站点直接给 /wiki/ 地址，非 MediaWiki 先自己存成 HTML 再改名 build/page.html
python scripts/run.py fetch --url https://example.org/wiki/某词条 --out build/page.html

# 2) 配图：命名规则写在 rules.json，命中即用语义化 ASCII 名
python scripts/run.py images --page build/page.html --dir pictures --rules rules.json

# 3) 转写：剥链接、小图标转徽章、图片按 images.json 换成本地路径
python scripts/run.py transcribe --page build/page.html --title "词条名" \
  --fragment out/content.html --doc out/page.html --fixes fixes.json

# 4) 上传 + 回填：增量、幂等，按 md5 跳过未变的图
python scripts/run.py sync --wiki <WIKI_ID>

# 5) 门禁
python scripts/workflow_guide.py --kind full --stage finish --out . --gate
```

- 运行目录布局与阶段产物：`@references/workflow.md#阶段与产物`
- 平台接口与鉴权的固定事实：`@references/known-issues.md`
- 每个检查项为什么存在：`@references/qa-gate.md`

## 交付时说什么

1. 产物绝对路径，并说明「平台版」与「本地版」的区别（前者可直接粘贴）
2. 门禁结论：通过 / 未通过，未通过要把 `checks[]` 里的失败项原样转述
3. 上传了多少张、跳过了多少张（`sync` 的输出），URL 是否都过了 md5 校验
4. 哪些步骤是人工介入的（例如非 MediaWiki 页面由用户先存 HTML），为什么

## 反面清单（出现即视为做错）

- 正文里留着 `pictures/xxx.png` 或 `<a>` 就说交付
- 把 `pictures/` 的相对路径换成第三方图床地址当作"平台可访问"
- 图片重名覆盖了别人的同名 key 却不说明
- 签名失效时自己瞎编 `hkey` 硬试，而不是让用户重采
- 门禁没过仍然说"已完成"
- 把 `--help` 全文贴给用户当解释
