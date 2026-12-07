#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""MediaWiki 适配器：取渲染后的正文 HTML，落到 build/page.html。

为什么走 api.php：普通页面请求在灰机/Fandom 这类站点会吃 403，而
`action=parse&prop=text` 返回的就是渲染后的正文，结构（标题/段落/列表/图片）完整。

用法:
    python scripts/run.py fetch --page 生态群落 --api https://rimworld.huijiwiki.com/api.php
    python scripts/run.py fetch --url https://rimworld.huijiwiki.com/wiki/生态群落
    python scripts/run.py fetch --page Biomes --api https://rimworldwiki.com/api.php --out build/page.html
"""

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def _get(url, retries=6, timeout=90):
    last = None
    for i in range(retries):
        req = urllib.request.Request(url, headers={
            "User-Agent": UA, "Accept": "application/json,*/*;q=0.9"})
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as exc:
            last = exc
            # 403/429/5xx 多半是限流或风控，退避重试
            time.sleep(3 + 3 * i)
        except Exception as exc:  # noqa: BLE001
            last = exc
            time.sleep(3 + 3 * i)
    raise RuntimeError("取页面失败：%s（最后一次：%s）" % (url, last))


def api_from_url(url):
    """从 /wiki/<标题> 反推 api.php 地址与页面标题。"""
    parsed = urllib.parse.urlparse(url)
    api = "%s://%s/api.php" % (parsed.scheme, parsed.netloc)
    path = urllib.parse.unquote(parsed.path)
    if path.startswith("/wiki/"):
        title = path[len("/wiki/"):]
    else:
        title = os.path.basename(path)
    return api, title


def fetch(page, api="https://rimworld.huijiwiki.com/api.php", out="build/page.html"):
    query = urllib.parse.urlencode({
        "action": "parse", "page": page, "prop": "text", "format": "json"})
    data = json.loads(_get(api + "?" + query).decode("utf-8"))
    if "error" in data:
        raise RuntimeError("接口返回错误：%s" % data["error"])
    text = data["parse"]["text"]
    html = text.get("*") if isinstance(text, dict) else text
    os.makedirs(os.path.dirname(os.path.abspath(out)) or ".", exist_ok=True)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html)
    return {"out": os.path.abspath(out), "bytes": len(html), "page": page, "api": api}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="MediaWiki 正文抓取")
    ap.add_argument("--page", help="页面标题（与 --url 二选一）")
    ap.add_argument("--url", help="页面地址，用于反推 api 与标题")
    ap.add_argument("--api", default=None, help="api.php 地址")
    ap.add_argument("--out", default="build/page.html")
    args = ap.parse_args(argv)

    page, api = args.page, args.api
    if args.url:
        derived_api, derived_page = api_from_url(args.url)
        api = api or derived_api
        page = page or derived_page
    if not page:
        raise SystemExit("需要 --page 或 --url")
    api = api or "https://rimworld.huijiwiki.com/api.php"
    info = fetch(page, api, args.out)
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
