#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""capabilities：把"能做什么"输出成一行 JSON，供 agent 一次读完。

用法:
    python scripts/capabilities.py             # 一行 JSON（agent 用）
    python scripts/capabilities.py --pretty    # 人看
    python scripts/capabilities.py --check     # 自检：清单与 parser 是否一致

COMMANDS 是唯一分类表，parser 直接来自 scripts/run.py，JSON 由 parser 派生，
所以三者不可能漂移。
"""

import argparse
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import run as run_cli  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

VERSION = "1.0.0"
KIND = "heybox-wiki-upload-capabilities"

# (verb, domain, description, args[(name, type, required, default)])
COMMANDS = [
    {
        "name": "init",
        "domain": "pipeline",
        "description": "为某个百科生成 wikis/<ID>.json 模板（换百科只需要这一步）",
        "paid": False,
        "args": [("--wiki", "int", False, None), ("--title", "str", False, ""),
                 ("--api", "str", False, None), ("--force", "flag", False, False)],
    },
    {
        "name": "fetch",
        "domain": "pipeline",
        "description": "抓取参考页面（MediaWiki 走 api.php），产出中间件 build/page.html",
        "paid": False,
        "args": [("--page", "str", False, None), ("--url", "str", False, None),
                 ("--api", "str", False, None), ("--out", "path", False, "build/page.html")],
    },
    {
        "name": "images",
        "domain": "pipeline",
        "description": "从中间件 HTML 抽图、按规则命名、下载到 pictures/ 并写 images.json",
        "paid": False,
        "args": [("--wiki", "int", False, None), ("--page", "path", False, "build/page.html"),
                 ("--dir", "path", False, "pictures"), ("--rules", "path", False, None),
                 ("--min-width", "int", False, 100)],
    },
    {
        "name": "transcribe",
        "domain": "pipeline",
        "description": "转写成平台编码习惯的正文片段与完整文档（剥链接、徽章、内联样式）",
        "paid": False,
        "args": [("--wiki", "int", False, None), ("--page", "path", False, "build/page.html"),
                 ("--images", "path", False, "pictures/images.json"),
                 ("--title", "str", False, ""), ("--fragment", "path", False, "out/content.html"),
                 ("--doc", "path", False, "out/page.html"),
                 ("--img-prefix", "str", False, "pictures/"), ("--fixes", "path", False, None)],
    },
    {
        "name": "upload",
        "domain": "platform",
        "description": "直传图片到 cdn.max-c.com：token → 七牛 → 回读比 md5",
        "paid": False,
        "args": [("--wiki", "int", False, None), ("--file", "path", True, None)],
    },
    {
        "name": "sync",
        "domain": "platform",
        "description": "增量上传 pictures/ 并重出平台版 HTML（幂等，按 md5 跳过未变图）",
        "paid": False,
        "args": [("--wiki", "int", False, None), ("--rewrite-only", "flag", False, False),
                 ("--html", "path", False, None)],
    },
    {
        "name": "check",
        "domain": "qa",
        "description": "连通性检查：登录 cookie + 请求签名是否仍有效，并回报签名年龄",
        "paid": False,
        "args": [("--wiki", "int", False, None)],
    },
]


def build_parser():
    return run_cli.build_parser()


def parse_type(action, declared_kind=None):
    if isinstance(action, argparse._StoreTrueAction) or isinstance(action, argparse._AppendAction) and False:
        return "flag"
    if declared_kind:
        return declared_kind
    mapping = {int: "int", float: "float"}
    return mapping.get(getattr(action, "type", None), "str")


def capabilities_from_parser(parser):
    verbs = []
    subs = [a for a in parser._actions if isinstance(a, argparse._SubParsersAction)]
    if not subs:
        return {"kind": KIND, "version": VERSION, "verbs": []}
    for name, sub_parser in subs[0].choices.items():
        declared = next((c for c in COMMANDS if c["name"] == name), {})
        declared_kinds = {a[0]: a[1] for a in declared.get("args", [])}
        args = []
        for action in sub_parser._actions:
            if action.dest in ("help", "verb") or isinstance(action, argparse._SubParsersAction):
                continue
            option = action.option_strings[0] if action.option_strings else action.dest
            item = {"name": option,
                    "type": parse_type(action, declared_kinds.get(option)),
                    "required": bool(getattr(action, "required", False))}
            if action.default is not None and item["type"] != "flag":
                item["default"] = action.default
            args.append(item)
        verbs.append({"name": name, "domain": declared.get("domain", "misc"),
                      "description": declared.get("description", ""),
                      "paid": bool(declared.get("paid", False)), "args": args})
    return {"kind": KIND, "version": VERSION, "providers": {}, "verbs": verbs}


def check(parser):
    problems = []
    cap = capabilities_from_parser(parser)
    names = [v["name"] for v in cap["verbs"]]
    declared = [c["name"] for c in COMMANDS]
    if names != declared:
        problems.append("verb 集合不一致: parser=%s table=%s" % (names, declared))
    for verb in cap["verbs"]:
        if not verb["description"].strip():
            problems.append("%s: description 为空" % verb["name"])
        match = next((c for c in COMMANDS if c["name"] == verb["name"]), None)
        if match is None:
            problems.append("%s: 不在分类表里" % verb["name"])
            continue
        declared_args = {a[0] for a in match["args"]}
        parser_args = {a["name"] for a in verb["args"]}
        if declared_args != parser_args:
            problems.append("%s: 参数不一致 %s != %s"
                            % (verb["name"], sorted(parser_args), sorted(declared_args)))
    return problems


def main():
    ap = argparse.ArgumentParser(description="能力清单（从 run.py 的 parser 派生）")
    ap.add_argument("--pretty", action="store_true", help="缩进输出，给人看")
    ap.add_argument("--check", action="store_true", help="自检一致性，漂移时退出 1")
    args = ap.parse_args()

    cli = build_parser()
    if args.check:
        problems = check(cli)
        if problems:
            for problem in problems:
                print("drift: " + problem, file=sys.stderr)
            return 1
        print("ok: %d verbs, 清单与 parser 一致" % len(COMMANDS))
        return 0

    payload = capabilities_from_parser(cli)
    payload["root"] = os.path.dirname(HERE)
    if args.pretty:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
