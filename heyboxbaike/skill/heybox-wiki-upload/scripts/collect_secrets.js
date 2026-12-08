/* 在 DSH agent 浏览器里采集登录态（CDP 版）
 *
 * 用途：一次拿到 secrets/xhh-cookies.json 与 secrets/xhh-sig.json 两个文件。
 * 前提：agent 浏览器已在 c.xiaoheihe.cn 登录。
 *
 * 为什么用 CDP：cookie 里的 user_pkey / user_heybox_id 是 httpOnly，
 * 页面里的 document.cookie 读不到，必须走 CDP 的 Storage.getCookies。
 *
 * 运行方式（由 agent 调用，不是粘到页面控制台）：
 *   ego_script 里执行本文件内容，路径改成你的工作目录。
 */
const fs = await import('node:fs');

const ROOT = 'C:/path/to/your/workdir';          // ← 改成工作目录
const SECRETS = ROOT + '/secrets';

// 1) 需要先有页面，且页面在 c.xiaoheihe.cn 上
fs.mkdirSync(SECRETS, { recursive: true });

// 2) cookie：优先取 httpOnly 的 user_pkey，因此走 CDP
const all = await cdp('Storage.getCookies');
const jar = {};
for (const c of all.cookies) {
  if ((c.domain || '').includes('xiaoheihe.cn')) jar[c.name] = c.value;
}
fs.writeFileSync(SECRETS + '/xhh-cookies.json', JSON.stringify(jar, null, 1), 'utf8');

// 3) 签名：patch XHR，触发一次列表请求，抓 hkey/_time/nonce
await page.evaluate(() => {
  window.__sig = null;
  const o = XMLHttpRequest.prototype.open, s = XMLHttpRequest.prototype.send;
  XMLHttpRequest.prototype.open = function (m, u) { this.__u = u; return o.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () {
    try {
      const u = new URL(String(this.__u), location.href);
      const h = u.searchParams.get('hkey'), t = u.searchParams.get('_time'), n = u.searchParams.get('nonce');
      if (h && t && n && !window.__sig) window.__sig = { hkey: h, _time: Number(t), nonce: n };
    } catch (e) {}
    return s.apply(this, arguments);
  };
});
await page.evaluate(() => {
  const inp = document.querySelector('input[placeholder*="搜索"]');
  if (inp) {
    inp.focus();
    const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
    setter.call(inp, '环');
    inp.dispatchEvent(new Event('input', { bubbles: true }));
  }
});
await new Promise(r => setTimeout(r, 2500));
const sig = await page.evaluate(() => window.__sig);
if (!sig) throw new Error('没抓到签名：确认页面在 c.xiaoheihe.cn 且有列表可触发请求');
fs.writeFileSync(SECRETS + '/xhh-sig.json', JSON.stringify(sig, null, 1), 'utf8');

console.log('@@DSH_RESULT@@' + JSON.stringify({
  cookies: Object.keys(jar).length,
  has_httpOnly_pkey: !!jar.user_pkey,
  sig,
}));
