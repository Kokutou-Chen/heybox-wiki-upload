#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""workflow guide：只读的需求向导。

用法:
    python scripts/workflow_guide.py --kind full --source https://example.org/wiki/某词条
    python scripts/workflow_guide.py --kind rewrite
    python scripts/workflow_guide.py --kind full --stage finish --out . --gate

只读保证：不写文件、不建目录、不产生费用；finish 阶段只读产物并可选做 URL 探活。
退出码：0 ready / 2 needs-input 或 blocked / 75 需要人的决定。
"""

import argparse
import json
import os
import re
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import check_env  # noqa: E402

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

ASK_EXIT = 75
ROOT = os.path.abspath(os.environ.get("HEYBOX_WIKI_ROOT") or os.getcwd())
SECRETS = os.path.abspath(os.environ.get("HEYBOX_WIKI_SECRETS") or os.path.join(ROOT, "secrets"))


def env_blockers():
    report = check_env.collect()
    missing = report["summary"]["critical_missing"]
    if missing:
        return {"status": "blocked", "reason": "missing-dependency",
                "detail": "缺少关键依赖：%s" % ", ".join(missing),
                "fix": "python -m venv .venv && .venv/bin/pip install -i %s <包>"
                       % check_env.PYPI_MIRROR,
                "checks": report["summary"]}
    return None


def secrets_state():
    cookie = os.path.join(SECRETS, "xhh-cookies.json")
    sig = os.path.join(SECRETS, "xhh-sig.json")
    return os.path.exists(cookie), os.path.exists(sig)


def start(kind, source, wiki):
    blocked = env_blockers()
    if blocked:
        return blocked

    questions = []
    has_cookie, has_sig = secrets_state()
    if not wiki:
        questions.append({
            "id": "wiki",
            "label": "目标百科的数字 ID 是多少？（后台百科列表的「WIKI ID」列，也可以设 HEYBOX_WIKI_ID）",
            "options": [],
            "save": None,
        })
    if kind in ("full", "upload") and not (has_cookie and has_sig):
        missing = []
        if not has_cookie:
            missing.append("登录 cookie")
        if not has_sig:
            missing.append("请求签名")
        questions.append({
            "id": "secrets",
            "label": "平台登录态还没配齐（缺%s），要先按 references/workflow.md 备好吗？" % "、".join(missing),
            "options": [{"value": "ready", "label": "已备好"},
                        {"value": "stop", "label": "先停下"}],
            "save": None,
        })
    if kind == "full" and not source:
        questions.append({
            "id": "source",
            "label": "参考页面是哪个地址？（支持 MediaWiki 的 /wiki/ 链接或直接给 api.php）",
            "options": [{"value": "mediawiki", "label": "MediaWiki 站点"},
                        {"value": "other", "label": "普通网页，我自己先存成 HTML"}],
            "save": None,
        })
    if questions:
        return {"status": "needs-input", "kind": kind, "questions": questions,
                "pipeline": [], "note": "按 label 提问，不要念 value 里的标识符"}

    if kind == "rewrite":
        pipeline = [
            {"verb": "transcribe", "args": {"--title": ""},
             "why": "重出正文片段与文档"},
            {"verb": "sync", "args": {"--wiki": wiki, "--rewrite-only": True},
             "why": "把图片引用换成已上传的 CDN 地址，不重复上传"},
        ]
    elif kind == "upload":
        pipeline = [
            {"verb": "sync", "args": {"--wiki": wiki}, "why": "增量上传并重出平台版"},
            {"verb": "check", "args": {"--wiki": wiki}, "why": "确认登录态与签名仍然有效"},
        ]
    else:
        pipeline = [
            {"verb": "fetch", "args": {"--url": source} if source else {},
             "why": "抓成中间件 build/page.html"},
            {"verb": "images", "args": {}, "why": "抽图、命名、落 pictures/"},
            {"verb": "transcribe", "args": {}, "why": "转写成平台编码习惯的 HTML"},
            {"verb": "sync", "args": {"--wiki": wiki}, "why": "上传图片并产出平台版"},
            {"verb": "check", "args": {"--wiki": wiki}, "why": "连通性复核"},
        ]
    return {"status": "ready", "kind": kind, "source": source, "wiki": wiki,
            "questions": [], "pipeline": pipeline}


def finish(out_dir, gate, probe=True):
    checks = []

    def add(cid, passed, detail=""):
        checks.append({"id": cid, "ok": bool(passed), "detail": detail})
        return bool(passed)

    ok = True
    htmls = sorted(f for f in os.listdir(out_dir)
                   if f.lower().endswith((".html", ".htm")) and "平台版" in f)
    ok &= add("artifact.exists", bool(htmls), ", ".join(htmls) or "没有平台版 HTML")

    urls = set()
    for name in htmls:
        with open(os.path.join(out_dir, name), encoding="utf-8") as f:
            html = f.read()
        imgs = len(re.findall(r"<img ", html))
        anchors = len(re.findall(r"<a ", html))
        local = len(re.findall(r'src="pictures/', html))
        own = set(re.findall(r'src="(https://cdn\.max-c\.com/[^"]+)"', html))
        urls |= own
        ok &= add("html.no-anchor:%s" % name, anchors == 0, "%d 个 <a>" % anchors)
        ok &= add("html.no-local-src:%s" % name, local == 0, "%d 处本地图片引用" % local)
        ok &= add("html.cdn-only:%s" % name, imgs > 0 and imgs <= len(own),
                  "%d 张图 / %d 个 CDN 地址" % (imgs, len(own)))

    probe_note = "skipped"
    if probe and urls:
        bad = []
        for url in list(sorted(urls))[:3]:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    if r.status != 200:
                        bad.append("%s -> %s" % (url, r.status))
            except Exception as exc:  # noqa: BLE001
                bad.append("%s -> %s" % (url, type(exc).__name__))
        ok &= add("cdn.probe", not bad, "; ".join(bad) or "抽检 3 个地址均 200")
        probe_note = "probed 3"

    status = "ready" if ok else "blocked"
    return {"status": status, "stage": "finish", "gate": bool(gate), "checks": checks,
            "probe": probe_note, "exit_for_gate": 0 if ok else 1}


def main():
    ap = argparse.ArgumentParser(description="只读向导：ready / needs-input / blocked")
    ap.add_argument("--kind", choices=["full", "rewrite", "upload"], default=None)
    ap.add_argument("--source", default=None, help="参考页面地址")
    ap.add_argument("--wiki", type=int, default=None,
                    help="百科 ID；缺省读环境变量 HEYBOX_WIKI_ID")
    ap.add_argument("--stage", choices=["start", "finish"], default="start")
    ap.add_argument("--out", default=None)
    ap.add_argument("--gate", action="store_true")
    ap.add_argument("--no-probe", action="store_true")
    ap.add_argument("--demo-ask", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()

    if args.demo_ask:
        payload = {"cause": "login",
                   "detail": "secrets/xhh-sig.json 缺失或已失效",
                   "options": [{"value": "mint", "label": "用 mint_sig.js 重采签名"},
                               {"value": "stop", "label": "先停下"}]}
        print("heybox-wiki-upload ask %s: %s"
              % (payload["cause"], json.dumps(payload, ensure_ascii=False)), file=sys.stderr)
        return ASK_EXIT

    if args.stage == "finish":
        out = os.path.abspath(args.out or ROOT)
        result = finish(out, args.gate, probe=not args.no_probe)
        print(json.dumps(result, ensure_ascii=False, separators=(",", ":")))
        if args.gate and result["exit_for_gate"] != 0:
            return 1
        return 0 if result["status"] == "ready" else 2

    if not args.kind:
        print(json.dumps({"status": "needs-input",
                          "questions": [{"id": "kind",
                                         "label": "这次要做哪一段？",
                                         "options": [{"value": "full", "label": "整条链路：抓取→转写→配图→上传→生成"},
                                                     {"value": "rewrite", "label": "只重出 HTML"},
                                                     {"value": "upload", "label": "只上传已有图片"}]}]},
                         ensure_ascii=False))
        return 2

    wiki = args.wiki or (int(os.environ["HEYBOX_WIKI_ID"]) if os.environ.get("HEYBOX_WIKI_ID") else None)
    result = start(args.kind, args.source, wiki)
    print(json.dumps(result, ensure_ascii=False,
                     indent=2 if args.json else None,
                     separators=None if args.json else (",", ":")))
    return 0 if result["status"] == "ready" else 2


if __name__ == "__main__":
    sys.exit(main())
