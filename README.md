# heybox-wiki-upload

一个 DSH 技能：把任意来源的参考页面整理成小黑盒百科词条，并把配图直传到平台 CDN 后回填正文。

核心链路五步：**抓取 → 转写 → 配图 → 上传 → 生成**。换来源只换抓取适配器，后四步原样复用；
图片上传走协议直连（token → 七牛 → 回读校验），不需要在后台一张一张点上传。

## 目录

```
skill/heybox-wiki-upload/   SKILL.md、scripts/、references/
LICENSE                     MIT（仅代码）
CHANGELOG.md                版本记录
.release.json               发布约定（仓库名、可见性、Release 正文来源）
```

技能本体说明见 `skill/heybox-wiki-upload/SKILL.md`，流程规范见
`skill/heybox-wiki-upload/references/workflow.md`。

**详细使用方法：**
## 一、拿到技能包

两种取法，任选其一：

1. **Release 资产**：在 Releases 页下载 `heybox-wiki-upload-<版本>.zip`（例如 `1.1.2`），解压。
2. **仓库源码**：`Code → Download ZIP` 或 `git clone`，取其中的 `skill/heybox-wiki-upload/` 目录。

无论哪种，检查一下解压结果：必须是 `heybox-wiki-upload/SKILL.md` 这一层，`SKILL.md`、`scripts/`、
`references/` 三者都在根上。多套一层目录就进到有 `SKILL.md` 的那层。

## 二、装进 DSH

把整个 `heybox-wiki-upload` 文件夹放到技能目录：

- Windows：`C:\Users\<用户名>\.dsh\skills\heybox-wiki-upload\`
- macOS / Linux：`~/.dsh/skills/heybox-wiki-upload/`

目录名必须保持 `heybox-wiki-upload`，它就是技能名。放好后重启 DSH 会话（技能清单在会话启动时加载），
`available_skills` 里会出现它。自检：

```bash
python ~/.dsh/skills/heybox-wiki-upload/scripts/check_env.py --json
```

正常返回 `"ok": true`——技能只用 Python 标准库（3.9+），不需要 pip 安装任何依赖。

## 三、登录黑盒（唯一需要本人登录的地方）

**网址是 `https://c.xiaoheihe.cn`**，这是小黑盒的运营管理平台，百科编辑从这里进，不是 App，
也不是公开的 wiki 站。用小黑盒账号或绑定的微信登录，登录后会跳到 `/welcome`。

接着确认权限：点「小黑盒百科」进入 `https://c.xiaoheihe.cn/wiki/game_list`，在列表里找到目标游戏，
看「操作」列是否有 **可视化编辑**，并记下它的 **WIKI ID**（后面命令里的 `<WIKI_ID>`）。
如果列表里没有这个游戏、或按钮是灰的，说明该账号在这个百科没有编辑权限——这种情况只能找百科管理员开权限，
脚本无法绕过。

这一步只需要做一次，登录态通常能保持几天到几周。

## 四、把登录态导成两个文件

平台接口要两样东西：cookie 和请求签名。签名由前端在页面里现算，**必须从页面采**；
cookie 里的 `user_pkey`、`user_heybox_id` 是 **httpOnly**，页面脚本读不到，得走 CDP 或开发者工具。

**有 agent 时**：让 agent 在已登录的浏览器里执行 `scripts/collect_secrets.js`，它会用 CDP 读齐
cookie（含 httpOnly 项）、再触发一次列表请求抓签名，两个文件自动写进工作目录的 `secrets/`。

**只有浏览器和人时**，在 `c.xiaoheihe.cn` 页面按 F12：

1. Application → Storage → Cookies → 选中 `https://c.xiaoheihe.cn`，复制 `pkey`、`user_pkey`、
   `heybox_id`、`user_heybox_id` 的值，存成 `secrets/xhh-cookies.json`（JSON 对象，键名照抄）。
2. Console 里粘贴 `scripts/mint_sig.js` 的内容回车，然后随便点一下页面上会加载数据的按钮
   （例如百科列表的搜索框），控制台打印出 `{"hkey": "...", "_time": ..., "nonce": "..."}`，
   存成 `secrets/xhh-sig.json`。

两个文件的结构见 `skill/heybox-wiki-upload/references/workflow.md` 的「配置文件的形状」。
**这两个文件是凭据，不要提交、不要外发**；`.gitignore` 已经把 `secrets/` 排除。

## 五、建工作目录并自检

```bash
mkdir -p ~/wiki-work/secrets ~/wiki-work/pictures
cd ~/wiki-work
export HEYBOX_WIKI_ROOT="$PWD"       # PowerShell: $env:HEYBOX_WIKI_ROOT = $PWD
export HEYBOX_WIKI_ID=<WIKI_ID>      # 换成目标百科的数字 ID

python ~/.dsh/skills/heybox-wiki-upload/scripts/run.py check
```

期望看到形如 `{"status":"ok","wiki":...,"images":485,"sig_age_min":12}` 的结果。`images` 是该百科
图片管理里的总数，能返回即说明 cookie 与签名都对。失败时按返回内容区分：

| 返回 | 含义 | 处置 |
| --- | --- | --- |
| `请重新登录` / `relogin` | cookie 失效，或缺少 httpOnly 项 | 回第三节重新登录并重导 cookie |
| `请求失败了` | 签名失效 | 回第四节重采签名 |
| `缺少百科 ID` | 没给 `--wiki` 也没设 `HEYBOX_WIKI_ID` | 补上其中一个 |

## 六、跑流水线

```bash
SKILL=~/.dsh/skills/heybox-wiki-upload

# 1) 抓取参考页面（MediaWiki 站点可直接给 /wiki/ 地址）
python $SKILL/scripts/run.py fetch --url https://某站/wiki/某词条

# 2) 抽图、按规则命名、下载到 pictures/
python $SKILL/scripts/run.py images --rules rules.json

# 3) 转写成平台编码习惯的正文（剥链接、小图标转徽章、内联样式）
python $SKILL/scripts/run.py transcribe --title "词条名" \
       --fragment out/content.html --doc out/page.html

# 4) 上传图片并回填 CDN 地址（幂等，按 md5 跳过未变的图）
python $SKILL/scripts/run.py sync

# 5) 交付前门禁：不过不许交付
python $SKILL/scripts/workflow_guide.py --kind full --stage finish --out . --gate
```

门禁检查四项：正文里没有 `<a>`、没有 `src="pictures/` 相对路径、每个 `<img>` 都能对上 CDN 地址、
抽三个地址实际 GET 一次返回 200。退出码 0 才表示可交付。

## 七、发布（仍由人工完成）

打开 `https://c.xiaoheihe.cn/wiki/<WIKI_ID>/...` 对应的词条编辑器，切到**源码 / HTML 模式**，
把 `*-正文片段-平台版.html` 整段粘进去，预览确认图片能显示，再保存提交。技能不碰发布环节。

## 省流版：需要你亲自做的四件事

1. 在 `https://c.xiaoheihe.cn` 登录，并确认对目标百科有编辑权限。
2. 导一次登录态（agent 代跑 `collect_secrets.js`，或手工准备两个 JSON）。
3. 提供三个信息：参考页面地址、词条标题、WIKI ID。
4. 把生成的片段粘进编辑器并提交。

其余环节（抓取、转写、命名、上传、回填、门禁）都是自动的。签名失效只需重采一次（几分钟），
cookie 失效只需重登一次，除此之外没有需要反复操作的地方。

## 平台侧的两个硬事实

- 凭证接口只收 `application/x-www-form-urlencoded`，发 JSON 会回 `param error`；
- 图片只在 `cdn.max-c.com/wiki/<WIKI_ID>/<文件名>` 下被接受，文件名即 CDN key，改名等于换地址。

签名与接口路径无关，但会失效（更像使用次数/频次限制，而不是固定时长），接口报错就重采。
七牛回调当前返回失败，直传的图片只落在 CDN、不进后台「图片管理」素材库，但正文引用完全不受影响。

## 安全

仓库内不含任何 cookie、签名、账号信息或设备指纹；`device_id` 每次运行随机生成，
或用 `HEYBOX_WIKI_DEVICE_ID` 覆盖。

## 数据来源与许可

示例运行基于灰机 wiki 的《生态群落》，原文遵循 CC BY-SA 3.0；游戏截图与图像版权归
RimWorld（Ludeon Studios）及原始上传者所有。本仓库只包含代码，以 MIT 许可发布，见 [LICENSE](LICENSE)。
