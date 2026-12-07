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
