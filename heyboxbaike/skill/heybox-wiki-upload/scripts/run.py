#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""单入口：把抓取、配图、转写、上传、同步串成一个 CLI。

    python scripts/run.py init       --wiki <WIKI_ID> [--title 词条名]     # 生成 wikis/<ID>.json 模板
    python scripts/run.py fetch      --page <页面标题> --api <api.php>
    python scripts/run.py images     --page build/page.html --dir pictures
    python scripts/run.py transcribe --page build/page.html --title 词条名
    python scripts/run.py upload     --wiki <WIKI_ID> --file pictures/a.png
    python scripts/run.py sync       --wiki <WIKI_ID> [--rewrite-only]
    python scripts/run.py check      --wiki <WIKI_ID>

百科 ID 的取值顺序：`--wiki` > `wikis/<ID>.json`（由 init 生成，配合 --profile 使用）>
环境变量 `HEYBOX_WIKI_ID` > 报错。工作目录默认当前目录，可用 HEYBOX_WIKI_ROOT 指定；
凭据目录可用 HEYBOX_WIKI_SECRETS 单独覆盖。

换百科时只需要 `init --wiki <新ID>`，上传路径会自动变成 `wiki/<新ID>/`，
不需要改任何代码。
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

PROFILE_DIR = "wikis"

PROFILE_TEMPLATE = {
    "wiki_id": 0,
    "title": "",
    "api": "https://rimworld.huijiwiki.com/api.php",
    "rules": "rules.json",
    "fixes": "fixes.json",
    "notes": "API 默认值是灰机 wiki；换源站改 api。rules/fixes 相对工作目录，缺文件会自动跳过。",
}


def profile_path(wiki_id):
    return os.path.join(xhh_wiki.ROOT, PROFILE_DIR, "%s.json" % wiki_id)


def load_profile(wiki_id):
    path = profile_path(wiki_id)
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_profile(wiki_id, data, force=False):
    path = profile_path(wiki_id)
    if os.path.exists(path) and not force:
        return None
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    return path


def build_parser():
    parser = argparse.ArgumentParser(prog="run.py", description="小黑盒百科词条流水线")
    sub = parser.add_subparsers(dest="verb")

    p = sub.add_parser("init", help="为某个百科生成 wikis/<ID>.json 模板")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID")
    p.add_argument("--title", default="", help="词条标题（可留空）")
    p.add_argument("--api", default=None, help="源站 api.php")
    p.add_argument("--force", action="store_true", help="覆盖已存在的模板")

    p = sub.add_parser("fetch", help="抓取参考页面 → build/page.html")
    p.add_argument("--page", default=None, help="页面标题")
    p.add_argument("--url", default=None, help="页面地址（反推 api 与标题）")
    p.add_argument("--api", default=None, help="api.php 地址")
    p.add_argument("--out", default="build/page.html")

    p = sub.add_parser("images", help="抽取并下载配图到 pictures/")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID（用于读取 wikis/<ID>.json）")
    p.add_argument("--page", default="build/page.html")
    p.add_argument("--dir", default="pictures")
    p.add_argument("--rules", default=None)
    p.add_argument("--min-width", type=int, default=100)

    p = sub.add_parser("transcribe", help="转写成平台编码习惯的 HTML")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID（用于读取 wikis/<ID>.json）")
    p.add_argument("--page", default="build/page.html")
    p.add_argument("--images", default="pictures/images.json")
    p.add_argument("--title", default="")
    p.add_argument("--fragment", default="out/content.html")
    p.add_argument("--doc", default="out/page.html")
    p.add_argument("--img-prefix", default="pictures/")
    p.add_argument("--fixes", default=None)

    p = sub.add_parser("upload", help="上传单个/多个图片文件")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID；缺省读 HEYBOX_WIKI_ID")
    p.add_argument("--file", action="append", required=True)

    p = sub.add_parser("sync", help="上传增量图片并重出平台版 HTML")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID；缺省读 HEYBOX_WIKI_ID")
    p.add_argument("--rewrite-only", action="store_true")
    p.add_argument("--html", action="append", default=None)

    p = sub.add_parser("check", help="连通性检查：登录 cookie、签名、上传凭证接口")
    p.add_argument("--wiki", type=int, default=None, help="百科 ID；缺省读 HEYBOX_WIKI_ID")

    return parser


def resolve_wiki(value):
    """--wiki > 环境变量 > 报错。不设默认值，避免把某个百科写死。"""
    if value:
        return int(value)
    env = os.environ.get("HEYBOX_WIKI_ID")
    if env:
        return int(env)
    print(json.dumps({"status": "failed", "msg": "缺少百科 ID",
                      "hint": "加 --wiki <WIKI_ID>，或设环境变量 HEYBOX_WIKI_ID，"
                              "或先跑 run.py init --wiki <WIKI_ID>"},
                     ensure_ascii=False))
    return None


def resolve_file(value, profile, key):
    """profile 里写的是相对工作目录的路径；不存在就当没配。"""
    path = value or profile.get(key)
    if not path:
        return None
    if not os.path.isabs(path):
        path = os.path.join(xhh_wiki.ROOT, path)
    return path if os.path.exists(path) else None


def main(argv=None):
    args = build_parser().parse_args(argv)
    if not args.verb:
        build_parser().print_help()
        return 2

    if args.verb == "init":
        wiki = resolve_wiki(args.wiki)
        if wiki is None:
            return 2
        data = dict(PROFILE_TEMPLATE, wiki_id=wiki)
        if args.title:
            data["title"] = args.title
        if args.api:
            data["api"] = args.api
        path = save_profile(wiki, data, args.force)
        if path is None:
            print(json.dumps({"status": "exists", "path": profile_path(wiki),
                              "hint": "已存在，加 --force 覆盖"}, ensure_ascii=False))
            return 1
        print(json.dumps({"status": "ok", "path": path, "wiki": wiki,
                          "upload_prefix": "wiki/%d/" % wiki}, ensure_ascii=False))
        return 0

    if args.verb in ("upload", "sync", "check"):
        args.wiki = resolve_wiki(args.wiki)
        if args.wiki is None:
            return 2
    elif getattr(args, "wiki", None) is None and os.environ.get("HEYBOX_WIKI_ID"):
        args.wiki = int(os.environ["HEYBOX_WIKI_ID"])
    profile = load_profile(args.wiki) if getattr(args, "wiki", None) else {}

    if args.verb == "fetch":
        page, api = args.page, args.api
        if args.url:
            derived_api, derived_page = fetch_mediawiki.api_from_url(args.url)
            api = api or derived_api
            page = page or derived_page
        if not page:
            print("需要 --page 或 --url", file=sys.stderr)
            return 2
        api = api or profile.get("api") or "https://rimworld.huijiwiki.com/api.php"
        info = fetch_mediawiki.fetch(page, api, args.out)
        print(json.dumps(info, ensure_ascii=False))
        return 0

    if args.verb == "images":
        rules = []
        rules_path = resolve_file(args.rules, profile, "rules")
        if rules_path:
            with open(rules_path, encoding="utf-8") as f:
                rules = json.load(f)
        items = images_mod.collect(args.page, args.min_width)
        manifest = images_mod.download(items, args.dir, rules)
        print(json.dumps({"images": len(manifest), "dir": os.path.abspath(args.dir),
                          "rules": rules_path}, ensure_ascii=False))
        return 0

    if args.verb == "transcribe":
        info = transcribe_mod.run(args.page, args.images,
                                  args.title or profile.get("title") or "",
                                  args.fragment, args.doc, args.img_prefix,
                                  resolve_file(args.fixes, profile, "fixes"))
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
        out = {"status": "failed", "wiki": args.wiki}
        try:
            sig = xhh_wiki.signature()
        except xhh_wiki.XhhError as exc:
            out.update({"msg": str(exc),
                        "hint": "先备好 secrets/xhh-cookies.json 与 secrets/xhh-sig.json，"
                                "见 references/workflow.md 的登录态一节"})
            print(json.dumps(out, ensure_ascii=False))
            return 2
        out["sig_age_min"] = int(time.time()) - int(sig.get("_time") or 0)

        # 用上传真正会打的接口做探针：拿到 key 就说明签名与权限都通
        probe = xhh_wiki.api_post("/wiki/get_upload_img_qiniu_token/",
                                  {"wiki_id": args.wiki, "name": "probe-check.png"})
        if str(probe.get("status")) == "ok":
            out.update({"status": "ok",
                        "upload_prefix": "wiki/%d/" % args.wiki,
                        "upload_url": xhh_wiki.CDN_ROOT + "/" + probe["result"]["key"].lstrip("/")})
        else:
            msg = str(probe.get("msg") or "")
            if msg in ("请重新登录", "relogin"):
                hint = ("cookie 登录态失效：重新导出 secrets/xhh-cookies.json，"
                        "必须包含 httpOnly 的 user_pkey / user_heybox_id")
            elif msg == "非法请求":
                hint = ("签名被拒：确认它是在 c.xiaoheihe.cn 上采的"
                        "（不是 wiki.xiaoheihe.cn），且没有过期")
            elif msg == "请求失败了":
                hint = "接口报错或签名失效：重采一次 secrets/xhh-sig.json"
            else:
                hint = "参见 references/known-issues.md"
            out.update({"msg": msg, "hint": hint})
            print(json.dumps(out, ensure_ascii=False))
            return 1

        images = xhh_wiki.list_images(args.wiki, 0, 1)
        out["images"] = (images.get("result") or {}).get("count")
        print(json.dumps(out, ensure_ascii=False))
        return 0

    print("未知命令", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
