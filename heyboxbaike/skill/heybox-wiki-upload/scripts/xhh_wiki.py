#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""小黑盒百科（wiki）图片上传客户端 —— 协议直连。

上传流程（与后台前端一致）：
  1. POST https://api.xiaoheihe.cn/wiki/get_upload_img_qiniu_token/
     form: wiki_id=<游戏ID>&name=<文件名>
     resp: {result:{bucket, key, scope, token}}
  2. POST https://upload.qiniup.com  multipart: key / token / file
  3. 线上地址 = https://cdn.max-c.com/<key>   （key 形如 wiki/<WIKI_ID>/xxx.png）

鉴权：
  * Cookie 登录态：secrets/xhh-cookies.json
  * 请求签名：secrets/xhh-sig.json，内容 {"hkey","_time","nonce"}
    由浏览器控制台片段 tools/mint_sig.js 采集，长期有效；失效时重新采集一次即可。

用法：
  python scripts/xhh_wiki.py check   <WIKI_ID>
  python scripts/xhh_wiki.py upload  <WIKI_ID> pictures/xxx.png
  python scripts/xhh_wiki.py list    <WIKI_ID> 0 10
  python scripts/xhh_wiki.py delete  <WIKI_ID> <image_id>
"""

import hashlib
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

API_ROOT = "https://api.xiaoheihe.cn"
QINIU_UPLOAD = "https://upload.qiniup.com"
CDN_ROOT = "https://cdn.max-c.com"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36")

ROOT = os.path.abspath(os.environ.get("HEYBOX_WIKI_ROOT") or os.getcwd())
SECRETS = os.path.abspath(os.environ.get("HEYBOX_WIKI_SECRETS")
                          or os.path.join(ROOT, "secrets"))
COOKIE_FILE = os.path.join(SECRETS, "xhh-cookies.json")
SIG_FILE = os.path.join(SECRETS, "xhh-sig.json")
DEVICE_ID = os.environ.get("HEYBOX_WIKI_DEVICE_ID") or uuid.uuid4().hex
# 平台不校验 device_id，这里用随机值即可；需要固定时用环境变量覆盖。


class XhhError(RuntimeError):
    pass


# ------------------------------------------------------------------ 登录态
def load_json(path):
    if not os.path.exists(path):
        raise XhhError("缺少文件: %s" % path)
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)


def cookies():
    return load_json(COOKIE_FILE)


def signature():
    sig = load_json(SIG_FILE)
    for k in ("hkey", "_time", "nonce"):
        if k not in sig:
            raise XhhError("签名文件缺字段 %s，请用 mint_sig.js 重新采集" % k)
    return sig


# ------------------------------------------------------------------ 请求
def _query(wiki_id=None, extra=None):
    ck = cookies()
    q = {
        "app": "heybox",
        "heybox_id": ck.get("heybox_id", ""),
        "os_type": "web",
        "x_app": "heybox_website",
        "x_client_type": "weboutapp",
        "x_os_type": "Windows",
        "web_version": "",
        "device_id": DEVICE_ID,
        "version": "999.0.4",
    }
    q.update(signature())
    if extra:
        q.update(extra)
    return q


def _clean_payload(payload):
    """空列表等无意义值直接丢掉（平台对 `tag_id=` 空数组会回 param error）。"""
    if not payload:
        return {}
    clean = {}
    for key, value in payload.items():
        if isinstance(value, (list, tuple)):
            if not value:
                continue
            clean[key] = ",".join(str(v) for v in value)
        elif value is None:
            continue
        else:
            clean[key] = value
    return clean


def api_post(path, payload=None, query=None):
    """POST 表单到 wiki API，返回解析后的 JSON。"""
    url = API_ROOT + path + "?" + urllib.parse.urlencode(_query(extra=query))
    body = urllib.parse.urlencode(_clean_payload(payload)).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "User-Agent": UA,
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/json, text/plain, */*",
        "Origin": "https://c.xiaoheihe.cn",
        "Referer": "https://c.xiaoheihe.cn/",
        "Cookie": "; ".join("%s=%s" % (k, v) for k, v in cookies().items() if v),
    })
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read().decode("utf-8")
    try:
        return json.loads(raw)
    except ValueError:
        raise XhhError("返回非 JSON: %s" % raw[:200])


def qiniu_upload(file_path, key, token, timeout=180):
    boundary = "----Xhh" + uuid.uuid4().hex
    name = os.path.basename(file_path)
    with open(file_path, "rb") as f:
        blob = f.read()
    chunks = []
    for field, value in (("key", key), ("token", token)):
        chunks.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n"
                       % (boundary, field, value)).encode("utf-8"))
    chunks.append(("--%s\r\nContent-Disposition: form-data; name=\"file\"; filename=\"%s\"\r\n"
                   "Content-Type: application/octet-stream\r\n\r\n"
                   % (boundary, name)).encode("utf-8"))
    chunks.append(blob)
    chunks.append(("\r\n--%s--\r\n" % boundary).encode("utf-8"))
    body = b"".join(chunks)
    req = urllib.request.Request(QINIU_UPLOAD, data=body, method="POST", headers={
        "User-Agent": UA,
        "Content-Type": "multipart/form-data; boundary=%s" % boundary,
        "Content-Length": str(len(body)),
    })
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "replace")


# ------------------------------------------------------------------ 业务
def get_token(wiki_id, name):
    res = api_post("/wiki/get_upload_img_qiniu_token/", {"wiki_id": wiki_id, "name": name})
    if str(res.get("status")) != "ok":
        raise XhhError("取上传凭证失败: %s" % json.dumps(res, ensure_ascii=False)[:200])
    return res["result"]


def upload_file(file_path, wiki_id):
    name = os.path.basename(file_path)
    info = get_token(wiki_id, name)
    qiniu_upload(file_path, info["key"], info["token"])
    url = CDN_ROOT + "/" + info["key"].lstrip("/")
    return url, info["key"]


def verify(url, local_path=None):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
        ctype = r.headers.get("Content-Type", "")
    ok = bool(data)
    same = None
    if local_path and os.path.exists(local_path):
        with open(local_path, "rb") as f:
            same = hashlib.md5(f.read()).hexdigest() == hashlib.md5(data).hexdigest()
    return {"status": r.status, "bytes": len(data), "type": ctype, "content_match": same}


def list_images(wiki_id, offset=0, limit=20, query=None):
    q = {"wiki_id": wiki_id, "offset": offset, "limit": limit}
    if query:
        q["query"] = query
    return api_post("/wiki/get_img_list/", {}, q)


def delete_image(wiki_id, image_id):
    return api_post("/wiki/update_img/", {"id": image_id, "opt": "delete"}, {"wiki_id": wiki_id})


def main(argv):
    if not argv:
        print(__doc__)
        return 1
    cmd, rest = argv[0], argv[1:]
    try:
        if cmd == "check":
            res = list_images(int(rest[0]), 0, 2)
            print("ok, count =", res.get("result", {}).get("count"))
        elif cmd == "upload":
            wiki_id = int(rest[0])
            for p in rest[1:]:
                url, key = upload_file(p, wiki_id)
                print("%s -> %s" % (p, url), verify(url, p))
        elif cmd == "list":
            res = list_images(int(rest[0]), int(rest[1]), int(rest[2]),
                              rest[3] if len(rest) > 3 else None)
            for im in res.get("result", {}).get("imgs", []):
                print(im["id"], im["name"], im["url"])
        elif cmd == "delete":
            print(delete_image(int(rest[0]), int(rest[1])))
        else:
            print("未知命令", cmd)
            return 2
    except XhhError as e:
        print("错误:", e)
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
