/* 小黑盒百科请求签名采集器
 *
 * 用法：在已登录的 https://c.xiaoheihe.cn 页面（任意后台页）打开 DevTools 控制台，
 *      整段粘贴执行，然后随便点一下页面里会加载数据的按钮（比如「百科管理」）。
 *      抓到后会把 {"hkey","_time","nonce"} 打印出来并自动复制到剪贴板，
 *      粘贴进 secrets/xhh-sig.json 即可。
 *
 * 说明：hkey 只对 _time 生效、与接口路径无关，一次采集可长期复用；
 *      哪天接口开始返回「非法请求」，说明签名过期或算法变了，重跑一次即可。
 */
(() => {
  const hits = [];
  const origOpen = XMLHttpRequest.prototype.open;
  const origSend = XMLHttpRequest.prototype.send;
  const origFetch = window.fetch;

  const grab = (url) => {
    try {
      const u = new URL(String(url), location.href);
      const hkey = u.searchParams.get('hkey');
      const t = u.searchParams.get('_time');
      const n = u.searchParams.get('nonce');
      if (hkey && t && n) {
        const sig = { hkey, _time: Number(t), nonce: n };
        const s = JSON.stringify(sig);
        if (!hits.includes(s)) {
          hits.push(s);
          console.log('%c[签名] ' + s, 'color:#0a0');
          navigator.clipboard && navigator.clipboard.writeText(
            JSON.stringify(sig, null, 1)).catch(() => {});
        }
      }
    } catch (e) { /* 忽略非法 URL */ }
  };

  XMLHttpRequest.prototype.open = function (m, u) { this.__u = u; return origOpen.apply(this, arguments); };
  XMLHttpRequest.prototype.send = function () { grab(this.__u); return origSend.apply(this, arguments); };
  if (origFetch) {
    window.fetch = function (u, o) { grab(u && u.url ? u.url : u); return origFetch.apply(this, arguments); };
  }

  const stop = () => {
    XMLHttpRequest.prototype.open = origOpen;
    XMLHttpRequest.prototype.send = origSend;
    if (origFetch) window.fetch = origFetch;
    console.log('%c[签名] 已停止采集，共抓到 ' + hits.length + ' 条', 'color:#08f');
  };
  window.__stopMintSig = stop;
  console.log('%c[签名] 采集中，请在页面上点一下会请求接口的地方；结束调用 __stopMintSig()', 'color:#08f');
})();
