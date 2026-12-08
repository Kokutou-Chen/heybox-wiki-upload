#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""配图：从中间件 HTML 抽出图片，命名、下载到 pictures/，写 pictures/images.json。

命名规则可由 --rules 指定（JSON 数组，按顺序匹配 URL，命中即用），例如：
    [{"match": "TemperateForest", "name": "temperate-forest"},
     {"match": "地图概览", "name": "map-overview"}]
没命中的走默认命名：取 URL 里的文件名做 slug（保留 ASCII，中文替换为拼音无从谈起，
这时请补 rules）。

用法:
    python scripts/run.py images --page build/page.html --dir pictures
"""

import hashlib
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dom import parse, find, find_all  # noqa: E402

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")


def _slug(text):
    """转成 ASCII 文件名；中文等非 ASCII 会被滤掉，滤空就返回空串。"""
    text = urllib.parse.unquote(text)
    text = re.sub(r"\.[a-zA-Z0-9]{2,4}$", "", text)
    text = re.sub(r"^\d+px-", "", text)
    text = re.sub(r"[^0-9A-Za-z]+", "-", text).strip("-").lower()
    return text


def _name_for(src, alt, rules, taken=None):
    """优先级：rules 命中 > alt 的 slug > URL 文件名的 slug > 内容哈希；重名自动加序号。"""
    plain = urllib.parse.unquote(src)
    for rule in rules:
        if rule.get("match") and rule["match"] in plain:
            return rule["name"]
    base = plain.rsplit("/", 1)[-1]
    name = _slug(alt) or _slug(base)
    if not name:
        name = "img-" + hashlib.md5(src.encode()).hexdigest()[:8]
    if taken is not None:
        candidate, i = name, 2
        while candidate in taken:
            candidate = "%s-%d" % (name, i)
            i += 1
        taken.add(candidate)
        return candidate
    return name


def collect(page_html, min_width=100):
    root = parse(open(page_html, encoding="utf-8").read())
    body = find(root, "div", lambda n: "mw-parser-output" in (n.attrs.get("class") or ""))
    scope = body or root
    out, seen = [], set()
    for img in find_all(scope, "img"):
        src = img.attrs.get("src") or ""
        if not src or src in seen:
            continue
        width = int(img.attrs.get("width") or 0)
        if width and width < min_width:
            continue
        seen.add(src)
        out.append({"src": src, "w": width, "h": int(img.attrs.get("height") or 0),
                    "alt": img.attrs.get("alt") or ""})
    return out


def download(items, out_dir, rules=None, retries=4, timeout=90):
    rules = rules or []
    os.makedirs(out_dir, exist_ok=True)
    manifest = {}
    taken = set()
    for item in items:
        name = _name_for(item["src"], item["alt"], rules, taken)
        ext = os.path.splitext(urllib.parse.unquote(item["src"]))[1].lower()
        if ext not in (".png", ".jpg", ".jpeg", ".gif", ".webp"):
            ext = ".png"
        path = os.path.join(out_dir, name + ext)
        for attempt in range(retries):
            try:
                req = urllib.request.Request(item["src"], headers={"User-Agent": UA})
                with urllib.request.urlopen(req, timeout=timeout) as r:
                    blob = r.read()
                    ctype = r.headers.get("Content-Type", "")
                if "png" in ctype and ext != ".png":
                    path = os.path.join(out_dir, name + ".png")
                break
            except Exception:  # noqa: BLE001
                if attempt == retries - 1:
                    raise
                time.sleep(3)
        with open(path, "wb") as f:
            f.write(blob)
        manifest[item["src"]] = {"path": os.path.relpath(path).replace("\\", "/"),
                                 "w": item["w"], "h": item["h"], "alt": item["alt"]}
    with open(os.path.join(out_dir, "images.json"), "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=1)
    return manifest


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="抽取并下载配图")
    ap.add_argument("--page", default="build/page.html")
    ap.add_argument("--dir", default="pictures")
    ap.add_argument("--rules", default=None, help="命名规则 JSON 文件")
    ap.add_argument("--min-width", type=int, default=100)
    args = ap.parse_args(argv)

    rules = []
    if args.rules:
        with open(args.rules, encoding="utf-8") as f:
            rules = json.load(f)
    items = collect(args.page, args.min_width)
    manifest = download(items, args.dir, rules)
    print(json.dumps({"images": len(manifest), "dir": os.path.abspath(args.dir)},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
