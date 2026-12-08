# heybox-wiki-upload

把任意参考页面整理成小黑盒百科词条，并把配图直传到 `cdn.max-c.com` 后回填正文。

## 安装

```bash
# 技能目录（DSH 会自动发现）
cp -r heybox-wiki-upload ~/.dsh/skills/
```

依赖：Python 3.9+，**只用标准库**，不需要 pip。

## 首次配置（凭据不进仓库）

```bash
mkdir -p secrets
# secrets/xhh-cookies.json：后台登录 cookie（键名见 references/workflow.md「配置文件的形状」）
# secrets/xhh-sig.json：请求签名，用 scripts/mint_sig.js 或 collect_secrets.js 采集
```

两条取法：agent 在浏览器里可直接跑 `scripts/collect_secrets.js`，用 CDP 一次读齐 cookie（含 httpOnly 的
`user_pkey`）并抓一份签名，两个文件自动写好；只有浏览器时，按 DevTools 手工复制 cookie，再执行下面的片段。

`mint_sig.js` 的用法：在已登录的 `c.xiaoheihe.cn` 页面控制台整段粘贴执行，
随便点一下会加载数据的按钮，把控制台打印出的 `{"hkey","_time","nonce"}` 填进 `secrets/xhh-sig.json`。
签名与接口路径无关，但**会失效**（更像使用次数限制：见过高频调用后报错，也见过用满 4 小时仍正常）。
接口回 `请求失败了` 就重采一次，`run.py check` 会回报 `sig_age_min` 供参考。

## 用法

```bash
python scripts/run.py init --wiki <WIKI_ID> --title "词条名"   # 换百科先建模板
python scripts/check_env.py --json
python scripts/capabilities.py --check
python scripts/workflow_guide.py --kind full --source <参考页面地址>

python scripts/run.py fetch      --url <参考页面地址>
python scripts/run.py images     --rules rules.json
python scripts/run.py transcribe --title "词条名" --fragment out/content.html --doc out/page.html
python scripts/run.py check      --wiki <WIKI_ID>
python scripts/run.py sync       --wiki <WIKI_ID>
python scripts/workflow_guide.py --kind full --stage finish --out . --gate
```

工作目录默认当前目录，可用 `HEYBOX_WIKI_ROOT` 指定；凭据目录用 `HEYBOX_WIKI_SECRETS` 单独覆盖。

## 结构

```
SKILL.md                  技能说明与路由表
scripts/run.py            单入口：fetch / images / transcribe / upload / sync / check
scripts/xhh_wiki.py       平台直传客户端（token → 七牛 → 回读校验）
scripts/sync_images.py    增量上传 + 回填 CDN 地址
scripts/fetch_mediawiki.py  MediaWiki 抓取适配器
scripts/images.py         配图抽取与下载
scripts/transcribe.py     转写规则
scripts/dom.py            极简 DOM
scripts/mint_sig.js       签名采集片段
scripts/capabilities.py   能力清单（从 run.py 的 parser 派生）
scripts/workflow_guide.py 只读向导 + 交付门禁
scripts/check_env.py      环境探针
references/               流程、已知坑、门禁、解释器与提问协议
```

## 已知边界

- 七牛回调当前失败：直传的图只落 CDN，不进后台「图片管理」列表，但正文引用不受影响。
- 图片名即 CDN key，改名等于换地址，需要重跑 `sync`。
- 凭据文件不要提交、不要打印、不要随产物分发。
