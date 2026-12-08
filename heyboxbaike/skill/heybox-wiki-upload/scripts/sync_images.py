#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""把正文里的本地图片同步到小黑盒 CDN，并产出可直接粘贴的平台版 HTML。

  python tools/sync_images.py                # 上传缺失的图片 + 生成平台版
  python tools/sync_images.py --rewrite-only # 只重新生成 HTML
  python scripts/sync_images.py --wiki <WIKI_ID>   # 或用环境变量 HEYBOX_WIKI_ID

映射表落在 pictures/xhh-map.json，重复执行会跳过已上传的图片。
"""

import argparse
import hashlib
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import xhh_wiki as M

ROOT = M.ROOT
PICTURES = os.path.join(ROOT, "pictures")
MAP_FILE = os.path.join(PICTURES, "xhh-map.json")

SUFFIX = "-平台版"


def load_map():
    if os.path.exists(MAP_FILE):
        with open(MAP_FILE, encoding="utf-8") as f:
            return json.load(f)
    return {}


def save_map(mapping):
    with open(MAP_FILE, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=1, sort_keys=True)


def sha1(path):
    h = hashlib.md5()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def upload_all(wiki_id, mapping):
    files = sorted(f for f in os.listdir(PICTURES)
                   if f.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")))
    changed = False
    for name in files:
        rel = "pictures/" + name
        path = os.path.join(PICTURES, name)
        digest = sha1(path)
        entry = mapping.get(rel)
        if entry and entry.get("sha") == digest:
            print("skip  %-28s %s" % (name, entry["url"]))
            continue
        url, key = M.upload_file(path, wiki_id)
        check = M.verify(url, path)
        if not check.get("content_match"):
            print("warn  %s 校验不一致 %s" % (name, check))
        mapping[rel] = {"url": url, "key": key, "sha": digest, "bytes": check["bytes"]}
        changed = True
        print("up    %-28s %s" % (name, url))
    if changed:
        save_map(mapping)
    return mapping


def discover_sources(extra=None):
    """默认取根目录下所有非「平台版」的 HTML，可用 --html 覆盖。"""
    if extra:
        return [os.path.basename(x) for x in extra]
    names = []
    for name in sorted(os.listdir(ROOT)):
        if name.lower().endswith((".html", ".htm")) and SUFFIX not in name:
            names.append(name)
    return names


def rewrite(mapping, sources=None):
    pairs = sorted(mapping.items(), key=lambda kv: -len(kv[0]))
    for src in (sources or discover_sources()):
        path = os.path.join(ROOT, src)
        if not os.path.exists(path):
            print("跳过（不存在）:", src)
            continue
        with open(path, encoding="utf-8") as f:
            html = f.read()
        used = 0
        for rel, meta in pairs:
            if rel in html:
                html = html.replace(rel, meta["url"])
                used += 1
        stem, ext = os.path.splitext(src)
        out = os.path.join(ROOT, stem + SUFFIX + ext)
        with open(out, "w", encoding="utf-8") as f:
            f.write(html)
        left = len(re.findall(r'src="pictures/', html))
        print("写出 %s（替换 %d 张，残留本地引用 %d）" % (os.path.basename(out), used, left))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--wiki", type=int, default=None,
                    help="百科 ID；缺省读环境变量 HEYBOX_WIKI_ID")
    ap.add_argument("--rewrite-only", action="store_true")
    ap.add_argument("--html", action="append", help="只重写指定 HTML（可多次）")
    args = ap.parse_args()

    wiki = args.wiki or (int(os.environ["HEYBOX_WIKI_ID"]) if os.environ.get("HEYBOX_WIKI_ID") else None)
    if not args.rewrite_only and not wiki:
        raise SystemExit("需要 --wiki <WIKI_ID> 或环境变量 HEYBOX_WIKI_ID")
    args.wiki = wiki

    mapping = load_map()
    if not args.rewrite_only:
        mapping = upload_all(args.wiki, mapping)
    rewrite(mapping, discover_sources(args.html))


if __name__ == "__main__":
    main()
