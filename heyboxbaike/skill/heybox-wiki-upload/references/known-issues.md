# 已知事实与坑（都实测过，不要重复验证）

## 平台接口

- **凭证接口只收表单**：`get_upload_img_qiniu_token` 发 JSON 一律回 `param error`，
  换成 `application/x-www-form-urlencoded` 立刻通过。前端代码里写的样子与线上不一致，以实测为准。
- **鉴权三段**：只带 cookie 会回「缺少必要参数[_time]」；随手编 `hkey` 会回「非法请求」。
- **签名会失效，但不是固定 TTL**：`hkey` 与接口路径无关、只与 `_time` 绑定。观察到两种现象——
  同一份签名在数十次请求后开始回「请求失败了」；换一份新签名后又连续用了 4 小时仍然正常。
  所以更像「按 nonce 的使用次数/频次限制」，而不是到点过期。结论：不要长期复用同一份，
  也不要重复刷；接口开始失败就重采，`run.py check` 会报 `sig_age_min` 供参考。
- **cookie 必须含 httpOnly 项**：只带 `document.cookie` 能看到的那些（去掉 `user_pkey` /
  `user_heybox_id`）会回 `relogin / 请重新登录`，说明服务端认的是 httpOnly 的会话 cookie。
- **上传成功不等于入库**：七牛回调 `/wiki/img_upload_qiniu_callback/` 当前返回失败，
  直传的图只落到 CDN、不进后台「图片管理」。这不影响正文渲染。

## 「图片管理」列表

那是一个独立素材库（环世界当前 485 条），**与正文能否引用无关**。已核对两个样本：
用户 2026-12-06 的截图、以及用后台 UI 真实上传的 `ui-probe.png`，CDN 都返回 200，
列表里都查不到。所以图片不在列表里不需要回后台补传。

## 源站抓取

- 灰机/Fandom 这类 MediaWiki：普通页面请求会吃 403，必须走 `api.php?action=parse&prop=text`；
  接口偶尔回「请稍候…」（限流），退避重试即可。
- 直接抓图片 CDN 时不要带第三方 `Referer`：`huiji-thumb.huijistatic.com` 无 Referer 返回 200，
  带外部 Referer 直接 403。这也是不要把外链图片直接写进正文的原因之一。

## 2026-12-08 更正：签名仍然与路径无关

有份失败日志（憎恶毒蜂）判断「`hkey` 已改为绑定整套请求参数，采集式签名无法跨接口复用」。
当天复测否掉了这个结论：

- 在 `c.xiaoheihe.cn` 采到一份签名（`path=/wiki/get_wiki_list/`），直接拿去调
  `/wiki/get_img_list/` 和 `/wiki/get_upload_img_token/` 都成功返回；
- 之前「同一 `_time` 三个不同 `hkey`」的证据，由不同 `nonce` 与不同路径解释，不能推出参数绑定；
- 那次「换参数即失败」的表现是 `TypeError: Failed to fetch`，是失败响应缺 CORS 头导致浏览器抛错，
  不是服务端在说签名不对。

真正让那份日志卡住的两点：

1. **签名采错了站点**：它是在 `wiki.xiaoheihe.cn` 采的（另一个 SPA，`x_app`、版本等公共参数不同），
   拿它去 `api.xiaoheihe.cn` 的接口自然被判「非法请求」。采集必须在 `c.xiaoheihe.cn` 上做。
2. **`tag_id` 不能传空数组**：`{"tag_id": []}` 会让凭证接口回 `param error`。技能已在
   `_clean_payload()` 里丢弃空列表，调用方直接省略该字段即可。

结论不变的部分：签名仍会失效（频率不明），失败就重采；但「换 wiki 就要换一套签名」是错的，
一个 wiki ID 与签名无关，`wiki/<ID>/` 由凭证接口按 `wiki_id` 拼出来。

## 签名失效时

症状与处置按返回区分：

| 返回 | 含义 | 处置 |
| --- | --- | --- |
| `请求失败了`（且 `sig_age_min` 偏大） | 签名过期 | 重采签名：`scripts/mint_sig.js`，或让 agent 跑 `scripts/collect_secrets.js` |
| `relogin` / `请重新登录` | cookie 失效或缺 httpOnly 项 | 重新导出 cookie，确认带 `user_pkey` |
| `非法请求` | 签名格式不对（手编的） | 同上，重采 |

采集动作要落地成文件，不要只打印——`collect_secrets.js` 会直接写 `secrets/xhh-cookies.json`
与 `secrets/xhh-sig.json`。
不要尝试在本地复刻算法——按可读代码复刻出来的值结构正确但校验通不过，线上版本与代码有出入。
