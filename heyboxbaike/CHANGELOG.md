# Changelog

## 1.2.0 — 2026-12-08

面向多百科的可复用路径：知道 `WIKI_ID` 就能从建模板一路跑到上传，代码里不再有写死的百科 ID。

### 新增

- `run.py init --wiki <ID> [--title …] [--api …]`：生成 `wikis/<ID>.json` 模板（标题、源站 api、
  图名规则、文本修正）。`fetch` / `images` / `transcribe` 会自动从中取参数，换百科只跑这一步，
  CDN 前缀随之变成 `wiki/<ID>/`。
- `run.py check` 改用**上传凭证接口**做真实探针，直接回报 `upload_prefix`、`upload_url` 与图片总数；
  失败按 `非法请求` / `请求失败了` / `请重新登录` 分诊。
- 转写支持表格与图集：`<table>` 渲染成带内联样式的表格（`infobox` 只取其中的图，不搬几十行窄格子），
  `ul.gallery` 逐张输出图片与说明，表内图片同样换成 CDN 地址。此前表格型页面会整块丢图丢表。
- `images` / `transcribe` 增加 `--wiki`，用于读取 `wikis/<ID>.json` 里的标题与规则。

### 修正

- 凭证请求会清洗空列表：`{"tag_id": []}` 会让接口回 `param error`，现在自动丢弃。
- 更正「`hkey` 已绑定整套请求参数」的判断：复测表明签名仍与路径无关；此前失败的实际原因是
  签名采自 `wiki.xiaoheihe.cn`（另一个 SPA，公共参数不同），加上空 `tag_id` 导致的 `param error`。

### 变更

- 技能版本 1.1.2 → 1.2.0。

## 1.1.2 — 2026-12-08

移除 `templates/`临时文件，并在 `references/workflow.md` 里用内联 JSON 片段说明四个配置文件的结构。

### 变更

- 删除 `templates/article-block.html`、`fixes.example.json`、`rules.example.json`、
  `xhh-cookies.example.json`、`xhh-sig.example.json`。
- `references/workflow.md` 新增「配置文件的形状」一节，用内联 JSON 片段说明 cookie、签名、
  命名规则、文本修正四个文件的结构；正文片段本身由 `transcribe.py` 产出，不需要骨架文件。

## 1.1.1 — 2026-12-08

去掉脚本里写死的百科 ID，并校正上一版对签名有效期的判断。

### 变更

- `--wiki` 不再默认 `294100`：改为 `--wiki <WIKI_ID>` 或环境变量 `HEYBOX_WIKI_ID`，
  两者都没有就报错退出，不猜默认值；`capabilities.py` 的清单同步改为无默认。
- `workflow_guide.py` 在缺百科 ID 时改为提问，而不是拿默认值往下走。

### 修正

- 1.1.0 写的「45 分钟可用、90 分钟失效」过强。实际观察到：高频调用后签名开始报错，
  换新签名后用满 4 小时仍正常，更像按 nonce 的使用次数/频次限制；文档与 `check` 提示已改为
  「失效即重采」，不再给固定时长。

## 1.1.0 — 2026-12-08

更新了对于登陆态的检查，并把采集动作做成可执行脚本。

### 新增

- `skill/heybox-wiki-upload/scripts/collect_secrets.js`：在 agent 浏览器里用 CDP 一次读齐 cookie
  （含 httpOnly 的 `user_pkey` / `user_heybox_id`）并抓一份请求签名，直接写出 `secrets/` 下两个文件。
- `run.py check` 增加 `sig_age_min` 与失败归因：`请求失败了` 判为签名过期，`请重新登录` 判为 cookie 失效。

### 修正

- 此前记的「签名采集一次可长期复用」不准确：实测同一份签名 45 分钟内可用、90 分钟后失效，
  文档已改为按有效期管理。
- 只带 `document.cookie` 可见项（去掉 httpOnly 的两个）会回 `relogin / 请重新登录`，
  说明服务端认的是 httpOnly 会话 cookie；文档补充了这一点。

### 变更

- 技能版本 1.0.0 → 1.1.0。

## 1.0.0 — 2026-12-08

首个公开版本：一个可安装的 DSH 技能，把「参考页面 → 平台词条」的整条链路打包成可复用的工具。
仓库只包含技能本体，示例词条数据、配图、生成的 HTML 与针对单篇文章写的一次性脚本均不入库。

### 包含

- `skill/heybox-wiki-upload/SKILL.md`：路由表、硬性规则、交付话术。
- `skill/heybox-wiki-upload/scripts/run.py`：单入口，提供 `fetch / images / transcribe / upload / sync / check` 六个 verb。
- `skill/heybox-wiki-upload/scripts/xhh_wiki.py`：平台直传客户端（token → 七牛 → 回读比 md5），只用标准库。
- `skill/heybox-wiki-upload/scripts/sync_images.py`：按 md5 增量上传并回填 CDN 地址，幂等可重跑。
- `skill/heybox-wiki-upload/scripts/fetch_mediawiki.py`：MediaWiki 抓取适配器，运行时把正文写进工作目录的 `build/page.html`。
- `skill/heybox-wiki-upload/scripts/images.py`：从中间件抽图、按规则命名、运行时下载到工作目录的 `pictures/`。
- `skill/heybox-wiki-upload/scripts/transcribe.py`：转写成平台编码习惯的正文（剥链接、图标转徽章、内联样式）。
- `skill/heybox-wiki-upload/scripts/mint_sig.js`：请求签名的浏览器采集片段，签名失效时重采。
- `skill/heybox-wiki-upload/scripts/capabilities.py`：能力清单，从 `run.py` 的 parser 派生。
- `skill/heybox-wiki-upload/scripts/workflow_guide.py`：只读向导与交付门禁（`--stage finish --gate`）。
- `skill/heybox-wiki-upload/scripts/check_env.py`：环境探针，只报告不安装。
- `skill/heybox-wiki-upload/scripts/dom.py`：极简 DOM，供抓取与转写共用。
- `skill/heybox-wiki-upload/references/`：流程契约、已知事实、门禁标准、解释器约定、提问协议。
- `skill/heybox-wiki-upload/templates/`：正文片段骨架、配图命名规则、站点修正表、凭据结构示例（1.1.2 起已移除）。

### 说明

- 词条正文、配图与生成的 HTML 属于运行产物，不随仓库分发。
- 代码采用 MIT 许可；示例涉及的词条文本与图片遵循灰机 wiki 的 CC BY-SA 3.0。

### 已知限制

- 七牛回调当前失败：直传的图片只落在 CDN，不会进入后台「图片管理」素材库，但正文引用不受影响。
- 平台凭证接口只接受 `application/x-www-form-urlencoded`，发送 JSON 会返回 `param error`。
- `mint_sig.js` 采集到的签名与接口路径无关、只与时间戳绑定，可长期复用，但采集动作需要已登录的浏览器。
