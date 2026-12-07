#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""环境探针：只报告，不安装。

用法:
    python scripts/check_env.py            # 人读表格
    python scripts/check_env.py --json     # 机器读
    python scripts/check_env.py --strict   # 缺失项一律视为失败

设计约束:
  * 只用标准库（空环境也能跑，模板不该成为安装负担）
  * 不执行任何下载/安装动作，只输出"该装什么、从哪个镜像装"
  * 全局已有的依赖标记 reuse=True，提示复用而不是重装
"""

import argparse
import importlib
import json
import os
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8")

MIN_PYTHON = (3, 9)

# 本技能只用标准库：不需要额外 Python 包，也不需要外部二进制。
# 保留列表结构，方便以后接入图像处理时按同样格式追加。
MODULES = []

BINARIES = []

PYPI_MIRROR = "https://pypi.tuna.tsinghua.edu.cn/simple"
PYPI_MIRRORS = [
    PYPI_MIRROR,
    "https://mirrors.aliyun.com/pypi/simple/",
    "https://mirrors.ustc.edu.cn/pypi/simple",
]


def parse_version(text):
    nums = []
    for part in str(text).replace("-", ".").split("."):
        digits = "".join(ch for ch in part if ch.isdigit())
        if not digits:
            break
        nums.append(int(digits))
    return tuple(nums)


def at_least(have, want):
    have, want = parse_version(have), parse_version(want)
    width = max(len(have), len(want))
    have = have + (0,) * (width - len(have))
    want = want + (0,) * (width - len(want))
    return have >= want


def probe_python():
    ok = sys.version_info[:2] >= MIN_PYTHON
    return {
        "executable": sys.executable,
        "version": "%d.%d.%d" % sys.version_info[:3],
        "min_required": "%d.%d" % MIN_PYTHON,
        "ok": ok,
        "status": "present" if ok else "version-low",
        "reuse": True,
    }


def probe_venv():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    for relative in (os.path.join(".venv", "Scripts", "python.exe"),
                     os.path.join(".venv", "bin", "python")):
        candidate = os.path.join(root, relative)
        if os.path.isfile(candidate):
            return {"path": candidate, "present": True}
    return {"path": os.path.join(root, ".venv"), "present": False}


def probe_modules():
    findings = []
    for import_name, dist_name, minimum, required in MODULES:
        item = {
            "name": dist_name,
            "import": import_name,
            "min": minimum,
            "required": required,
        }
        try:
            module = importlib.import_module(import_name)
        except Exception as exc:  # noqa: BLE001 - 任何 import 失败都算缺失
            item.update(status="missing", version=None, reuse=False,
                        detail=type(exc).__name__)
            item["install"] = "pip install -i %s '%s>=%s'" % (PYPI_MIRROR, dist_name, minimum)
        else:
            version = getattr(module, "__version__", "0")
            good = at_least(version, minimum)
            item.update(
                status="present" if good else "version-low",
                version=version,
                reuse=good,
                detail=None if good else "低于最低要求 %s" % minimum,
            )
            if not good:
                item["install"] = "pip install -i %s '%s>=%s'" % (PYPI_MIRROR, dist_name, minimum)
        findings.append(item)
    return findings


def probe_binaries():
    findings = []
    for name, why, required, fallback in BINARIES:
        path = shutil.which(name)
        item = {"name": name, "why": why, "required": required,
                "fallback": fallback}
        if path:
            item.update(status="present", path=path, reuse=True)
        else:
            item.update(status="missing", path=None, reuse=False)
            item["install"] = "winget/apt 或从镜像下载；置 PATH 后重跑本脚本"
        findings.append(item)
    return findings


def collect():
    python = probe_python()
    modules = probe_modules()
    binaries = probe_binaries()
    critical_missing = [m["name"] for m in modules if m["required"] and m["status"] != "present"]
    if not python["ok"]:
        critical_missing.insert(0, "python>=%d.%d" % MIN_PYTHON)
    optional_missing = [b["name"] for b in binaries if not b["required"] and b["status"] == "missing"]
    reusable = sum(1 for m in modules + binaries if m.get("reuse"))
    return {
        "kind": "env-check",
        "python": python,
        "venv": probe_venv(),
        "python_modules": modules,
        "binaries": binaries,
        "summary": {
            "ok": not critical_missing,
            "reusable": reusable,
            "critical_missing": critical_missing,
            "optional_missing": optional_missing,
        },
        "mirrors": {"pypi": PYPI_MIRRORS, "note": "安装前先看是否已 present；present 即复用"},
    }


def render(report, strict):
    lines = []
    py = report["python"]
    lines.append("Python  %s  %s  (%s)" % (py["version"], "OK" if py["status"] == "present" else py["status"], py["executable"]))
    venv = report["venv"]
    lines.append("venv    %s" % ("已存在 " + venv["path"] if venv["present"] else "未创建（需要时再建，勿覆盖全局）"))
    lines.append("")
    lines.append("-- Python 包 --")
    for m in report["python_modules"]:
        mark = {"present": "[ok]", "missing": "[--]", "version-low": "[!!]"}[m["status"]]
        note = "复用" if m["reuse"] else (m.get("install") or "")
        lines.append("  %s %-8s %-8s %s" % (mark, m["name"], m.get("version") or "-", note))
    lines.append("")
    lines.append("-- 外部命令 --")
    for b in report["binaries"]:
        mark = "[ok]" if b["status"] == "present" else ("[--]" if b["required"] else "[! ]")
        note = b["path"] if b["status"] == "present" else (b.get("install") or b["fallback"])
        lines.append("  %s %-8s %s" % (mark, b["name"], note))
    lines.append("")
    s = report["summary"]
    lines.append("可复用 %d 项；关键缺失 %d 项；可选缺失 %d 项" % (
        s["reusable"], len(s["critical_missing"]), len(s["optional_missing"])))
    if s["optional_missing"]:
        lines.append("  可选缺失：%s（不阻断，按降级方案继续）" % ", ".join(s["optional_missing"]))
    if s["critical_missing"]:
        lines.append("  关键缺失：%s" % ", ".join(s["critical_missing"]))
        lines.append("  下一步：建 .venv 后 pip install -i %s <包>" % PYPI_MIRROR)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description="环境探针：只报告，不安装")
    parser.add_argument("--json", action="store_true", help="输出一行 JSON")
    parser.add_argument("--strict", action="store_true", help="可选缺失也算失败")
    args = parser.parse_args()

    report = collect()
    ok = report["summary"]["ok"] and (not args.strict or not report["summary"]["optional_missing"])

    if args.json:
        print(json.dumps(report, ensure_ascii=False, separators=(",", ":")))
    else:
        print(render(report, args.strict))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
