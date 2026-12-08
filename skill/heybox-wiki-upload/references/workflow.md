# 流水线：抓取 → 转写 → 配图 → 上传 → 生成

这份文档是技能的行为契约。命令一律通过 `scripts/run.py` 或 `scripts/workflow_guide.py` 调用，
工作目录由 `HEYBOX_WIKI_ROOT` 决定（默认当前目录），凭据目录可用 `HEYBOX_WIKI_SECRETS` 单独覆盖。

## 阶段与产物

| 阶段 | 命令 | 产物 | 失败怎么读 |
|---|---|---|---|
| 抓取 | `run.py fetch` | `build/page.html` | 403/429 是风控，脚本已退避重试；仍失败就换 `api.php` 或让用户另存 HTML |
| 配图 | `run.py images` | `pictures/*.png`、`pictures/images.json` | 命名冲突会覆盖，先看 `images.json` 的键 |
| 转写 | `run.py transcribe` | `out/content.html`、`out/page.html` | `<img>` 数量应等于 `images.json` 条目数，少了说明映射没命中 |
| 上传 | `run.py sync` | `pictures/xhh-map.json`、`*-平台版.html` | token/七牛/回读三段任一失败都会中断并报出阶段 |
| 复核 | `run.py check` | 一行 JSON | `非法请求` = 签名失效，走 `references/known-issues.md` 的重采流程 |

## 契约文件

| 文件 | 谁写 | 谁读 | 内容 |
| --- | --- | --- | --- |
| `build/page.html` | fetch（或用户手存） | images、transcribe | 参考页面**渲染后**的正文 HTML |
| `pictures/images.json` | images | transcribe | 原始图片 URL → 本地路径、宽高、alt |
| `pictures/xhh-map.json` | sync 上传阶段 | sync 回填阶段 | 本地路径 → CDN URL + md5 |

换来源时只替换第一阶段：任何能把正文渲染结果写成 `build/page.html` 的手段都行，
非 MediaWiki 页面可以先在浏览器里另存/复制 DOM 再落盘。

## 转写规则（与来源无关，只与平台有关）

- 标题保留 `h2/h3/h4` 三级，带轻量内联样式；
- 属性类列表展开成 `<ul><li><p>…</p></li></ul>`；
- 粗体、斜体保留，其余行内样式丢弃；
- **超链接一律剥成纯文本**，正文里不留 `<a>`；
- 宽 <100px 的小图（DLC 图标、标记）转成行内文字徽章；
- 图片统一写成 `<img width height style="max-width:100%;…" data-original class="lazy">`；
- 表格转成带内联样式的 `<table>`；信息框（`infobox`）只取其中的图片，不搬它的竖排布局；
- 图集（`ul.gallery`）逐张输出图片与说明；
- 站点特有的断句、图注截断等修正通过 `--fixes` 传入 `{原文: 替换}` 的 JSON，不写死在代码里。

## 上传：为什么这么走

平台的图片只在 `cdn.max-c.com/wiki/<百科ID>/<文件名>` 下才被接受。上传三步：

1. `POST https://api.xiaoheihe.cn/wiki/get_upload_img_qiniu_token/`，**表单编码**，参数 `wiki_id`、`name`，
   返回 `{result:{bucket, key, scope, token}}`；
2. 把文件 multipart 提交到 `https://upload.qiniup.com`，字段 `key`、`token`、`file`；
3. 线上地址即 `https://cdn.max-c.com/<key>`，**上传后必须回读并与本地比 md5**。

鉴权两件套：`secrets/xhh-cookies.json`（后台登录 cookie）与 `secrets/xhh-sig.json`
（`hkey` / `_time` / `nonce`）。签名与接口路径无关、只与 `_time` 绑定，但**会失效**：
见过同一份签名高频调用后开始报错，也见过换新签名后用满 4 小时仍正常——更像使用次数/频次限制。
按批次重采、失败即重采，不要一份用到黑。

### 登录态怎么来

| 材料 | 来源 | 关键约束 |
| --- | --- | --- |
| cookie | 浏览器 `c.xiaoheihe.cn` 会话 | `user_pkey` / `user_heybox_id` 是 **httpOnly**，`document.cookie` 读不到，必须走 CDP 或 DevTools 导出 |
| 签名 | 页面里任意一次 API 请求的 query | 由前端算法现算，与路径无关；过期后用 `scripts/mint_sig.js` 重采 |

两条取法：

- **有 agent 浏览器时（推荐）**：跑 `scripts/collect_secrets.js`，它用 CDP 读 cookie（含 httpOnly）、
  再 patch XHR 触发一次列表请求抓签名，两个文件一次写齐。
- **只有浏览器和人时**：DevTools → Application → Cookies 复制 `pkey`、`user_pkey`、`heybox_id`、
  `user_heybox_id` 等；再在 Console 粘 `scripts/mint_sig.js`，点一下会加载数据的按钮，把
  `{"hkey","_time","nonce"}` 存进 `secrets/xhh-sig.json`。

`run.py check` 会回报 `sig_age_min` 作参考：回「请求失败了」按签名失效处理（重采），
回「请重新登录」则是 cookie 失效（重导）。

## 幂等与增量

`sync` 先按 `pictures/xhh-map.json` 里记录的 md5 判断图片是否变化，只传新增或内容变过的；
回填阶段把正文里所有本地路径替换成 CDN 地址，所以重复执行不会重复上传，只会重出一份 HTML。
文件名即 CDN key：改名等于换地址，必须重跑一次 `sync`。

## 换百科：模板化路径

同一个技能要服务多个百科时，只差四样东西：百科 ID、词条标题、源站 `api.php`、以及两份可选规则
（图名映射与文本修正）。把这四样写成 `wikis/<WIKI_ID>.json` 就能复用同一套命令：

```bash
python scripts/run.py init --wiki <WIKI_ID> --title "词条名"
```

生成的模板长这样，`rules` / `fixes` 相对工作目录，文件不存在就跳过：

```jsonc
{ "wiki_id": 582010, "title": "…", "api": "https://…/api.php",
  "rules": "rules.json", "fixes": "fixes.json" }
```

之后 `images` / `transcribe` / `fetch` 会自动从模板取标题、源站与两份规则文件；上传侧只要
`--wiki <WIKI_ID>`（或 `HEYBOX_WIKI_ID`），CDN 前缀就是 `wiki/<WIKI_ID>/`，代码里没有任何写死的 ID。
换一个百科 = `init` 一个新 ID，不需要改脚本。

## 配置文件的形状

三个 JSON 都由使用者自己创建，没有随包模板：

```jsonc
// secrets/xhh-cookies.json —— 后台登录 cookie，键名照抄浏览器里的
{ "heybox_id": "…", "pkey": "…", "user_pkey": "…（httpOnly）", "user_heybox_id": "…（httpOnly）" }

// secrets/xhh-sig.json —— 由 mint_sig.js / collect_secrets.js 采集
{ "hkey": "…", "_time": 1700000000, "nonce": "…（32 位大写十六进制）" }

// rules.json（可选）—— 配图命名规则，按顺序匹配图片 URL
[ { "match": "TemperateForest", "name": "temperate-forest" } ]

// fixes.json（可选）—— 站点特有的文本修正，键是原文、值是替换后
{ "<p>原文片段</p>": "<p>修正后片段</p>" }
```

正文片段本身不需要手写骨架：`transcribe.py` 产出的就是平台要的形状（三级标题、`li` 内包 `p`、
图片带 `width/height/data-original/class=lazy`、无 `<a>`）。
