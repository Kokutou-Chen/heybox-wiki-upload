#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单入口：把抓取、配图、转写、上传、同步串成一个 CLI。

    python scripts/run.py fetch      --page 生态群落 --api https://rimworld.huijiwiki.com/api.php
    python scripts/run.py images     --page build/page.html --dir pictures --rules rules.json
    python scripts/run.py transcribe --page build/page.html --title 生态群落
    python scripts/run.py upload     --wiki <WIKI_ID> --file pictures/desert.png
    python scripts/run.py sync       --wiki <WIKI_ID> [--rewrite-only]
    python scripts/run.py check      --wiki <WIKI_ID>

--wiki 也可以不写，改用环境变量 HEYBOX_WIKI_ID；两处都没有就直接报错，不猜默认值。

工作目录（pictures/、secrets/、*.html）默认取当前目录，可用环境变量
HEYBOX_WIKI_ROOT 指定；secrets 单独用 HEYBOX_WIKI_SECRETS 覆盖。
"""

import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import fetch_mediawiki  # noqa: E402
import images as images_mod  # noqa: E402
import transcribe as transcribe_mod  # noqa: E402
import xhh_wiki  # noqa: E402


def build_parser():
    parser = argparse.ArgumentParser(prog="run.py", description="小黑盒百科词条流水线")
    sub = parser.add_subparsers(dest="verb")

    p = sub.add_parser("fetch", help="抓取参考页面 → build/page.html")
    p.add_argument("--page", default=None, help="页面标题")
    p.add_argument("--url", default=None, help="页面地址（反推 api 与标题）")
    p.add_argument("--api", default=None, help="api.php 地址")
    p.add_argument("--out", default="build/page.html")

    p = sub.add_parser("images", help="抽取并下载配图到 pictures/")
    p.add_argument("--page", default="build/page.html")
    p.add_argument("--dir", default="pictures")
    p.add_argument("--rules", default=None)
    p.add_argument("--min-width", type=int, default=100)

    p = sub.add_parser("transcribe", help="转写成平台编码习惯的 HTML")
    p.add_argument("--page", default="build/page.html")
    p.add_argument("--images", default="pictures/images.json")
    p.add_argument("--title", default="")
    p.add_argument("--fragment", default="out/content.html")
    p.add_argument("--doc", default="out/page.html")
    p.add_argument("--img-prefix", default="pictures/")
    p.add_argument("--fixes", default=None)

    p = sub.add_parser("upload", help="上传单个/多个图片文件")
    p.add_argument("--wiki", type=int, default=None,
                   help="百科 ID；缺省读环境变量 HEYBOX_WIKI_ID")
    p.add_argument("--file", action="append", required=True)

    p = sub.add_parser("sync", help="上传增量图片并重出平台版 HTML")
    p.add_argument("--wiki", type=int, default=None,
                   help="百科 ID；缺省读环境变量 HEYBOX_WIKI_ID")
    p.add_argument("--rewrite-only", action="store_true")
    p.add_argument("--html", action="append", default=None)

    p = sub.add_parser("check", help="连通性检查：登录态 + 签名 + 图片总数")
    p.add_argument("--wiki", type=int, default=None,
                   help="百科 ID；缺省读环境变量 HEYBOX_WIKI_ID")

    return parser


def resolve_wiki(value):
    """--wiki > HEYBOX_WIKI_ID > 报错。不设默认值，避免把某个百科写死。"""
    if value:
        return int(value)
    env = os.environ.get("HEYBOX_WIKI_ID")
    if env:
        return int(env)
    print(json.dumps({"status": "failed", "msg": "缺少百科 ID",
                      "hint": "加 --wiki <WIKI_ID>，或设环境变量 HEYBOX_WIKI_ID"},
                     ensure_ascii=False))
    return None


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.verb:
        build_parser().print_help()
        return 2
    if args.verb in ("upload", "sync", "check"):
        args.wiki = resolve_wiki(args.wiki)
        if args.wiki is None:
            return 2

    if args.verb == "fetch":
        page, api = args.page, args.api
        if args.url:
            derived_api, derived_page = fetch_mediawiki.api_from_url(args.url)
            api = api or derived_api
            page = page or derived_page
        if not page:
            print("需要 --page 或 --url", file=sys.stderr)
            return 2
        info = fetch_mediawiki.fetch(page, api or "https://rimworld.huijiwiki.com/api.php", args.out)
        print(json.dumps(info, ensure_ascii=False))
        return 0

    if args.verb == "images":
        rules = []
        if args.rules:
            with open(args.rules, encoding="utf-8") as f:
                rules = json.load(f)
        items = images_mod.collect(args.page, args.min_width)
        manifest = images_mod.download(items, args.dir, rules)
        print(json.dumps({"images": len(manifest), "dir": os.path.abspath(args.dir)},
                         ensure_ascii=False))
        return 0

    if args.verb == "transcribe":
        info = transcribe_mod.run(args.page, args.images, args.title, args.fragment,
                                  args.doc, args.img_prefix, args.fixes)
        print(json.dumps(info, ensure_ascii=False))
        return 0

    if args.verb == "upload":
        for path in args.file:
            url, _key = xhh_wiki.upload_file(path, args.wiki)
            print(json.dumps({"file": path, "url": url,
                              "verify": xhh_wiki.verify(url, path)}, ensure_ascii=False))
        return 0

    if args.verb == "sync":
        import sync_images
        mapping = sync_images.load_map()
        if not args.rewrite_only:
            mapping = sync_images.upload_all(args.wiki, mapping)
        sync_images.rewrite(mapping, sync_images.discover_sources(args.html))
        return 0

    if args.verb == "check":
        try:
            sig = xhh_wiki.signature()
        except xhh_wiki.XhhError as exc:
            print(json.dumps({"status": "failed", "wiki": args.wiki, "msg": str(exc),
                              "hint": "先备好 secrets/xhh-cookies.json 与 secrets/xhh-sig.json，"
                                      "见 references/workflow.md 的登录态一节"},
                             ensure_ascii=False))
            return 2
        age_min = int(time.time()) - int(sig.get("_time") or 0)
        res = xhh_wiki.list_images(args.wiki, 0, 2)
        if str(res.get("status")) != "ok":
            msg = str(res.get("msg") or "")
            if msg in ("请重新登录", "relogin"):
                hint = ("cookie 登录态失效：重新导出 secrets/xhh-cookies.json，"
                        "必须包含 httpOnly 的 user_pkey / user_heybox_id")
            elif msg == "请求失败了":
                hint = "签名多半已过期：用 scripts/mint_sig.js 重采 secrets/xhh-sig.json"
            else:
                hint = "参见 references/known-issues.md"
            print(json.dumps({"status": "failed", "wiki": args.wiki, "msg": msg,
                              "sig_age_min": age_min, "hint": hint}, ensure_ascii=False))
            return 1
        out = {"status": "ok", "wiki": args.wiki,
               "images": res["result"].get("count"), "sig_age_min": age_min}
        if age_min > 30:
            out["note"] = ("签名已用 %d 分钟；有效期没有确定阈值（见过 4 小时仍可用，"
                           "也见过高频调用后失效），接口一旦回「请求失败了」就用 "
                           "scripts/mint_sig.js 重采" % age_min)
        print(json.dumps(out, ensure_ascii=False))
        return 0

    print("未知命令", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
