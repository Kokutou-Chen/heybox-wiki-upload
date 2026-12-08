#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""转写：把中间件 HTML 翻成平台编辑器的书写习惯，产出正文片段与完整文档。

规则（与来源站点无关，只与平台要什么有关）：
  * 标题保留 h2/h3/h4 三级，带轻量内联样式；
  * 属性类列表展开成 <ul><li><p>…</p></li></ul>；
  * 粗体保留、斜体保留，其余行内样式丢弃；
  * 超链接一律剥成纯文本，正文里不留 <a>；
  * 宽 <100px 的小图（DLC 图标、标记）转成行内文字徽章；
  * 图片按 pictures/images.json 换成本地路径，统一带 width/height、data-original、class=lazy；
  * 站点特有的修正（断句、图注截断等）通过 --fixes 传入「原文 → 替换」的 JSON，不写死在代码里。

用法:
    python scripts/run.py transcribe --page build/page.html --images pictures/images.json \
        --title "生态群落" --fragment out/content.html --doc out/page.html
"""

import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from dom import parse, find, find_all  # noqa: E402

BADGE = ('<span style="display:inline-block;margin:0 2px;padding:0 4px;border:1px solid #d7c6a4;'
         'border-radius:3px;background:#fdf6e6;color:#8a6a35;font-size:12px;line-height:16px;'
         'vertical-align:1px;">{}</span>')
TABLE_STYLE = ("width:100%;border-collapse:collapse;margin:18px 0;font-size:15px;"
               "line-height:1.7;")
CELL_STYLE = "border:1px solid #e3e0d8;padding:6px 10px;vertical-align:top;"
CAPTION_STYLE = ("text-align:center;color:#8b8b8b;font-size:13px;line-height:20px;"
                 "margin:8px 0 24px;")
H_STYLE = {
    "h2": ("margin:52px 0 20px;padding:10px 0 10px 14px;border-left:6px solid #6f8f4e;"
           "background:#f5f7f0;font-size:22px;line-height:32px;color:#2b3324;font-weight:600;"),
    "h3": ("margin:40px 0 14px;padding-bottom:8px;border-bottom:2px solid #e8e4d9;"
           "font-size:19px;line-height:30px;color:#33402a;font-weight:600;"),
    "h4": ("margin:22px 0 10px;font-size:16px;line-height:26px;color:#4d5c3d;font-weight:600;"),
}


def esc(text):
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def tidy(text):
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s+([，。、；：？！）])", r"\1", text)
    text = re.sub(r"([，。、；：：（])\s+", r"\1", text)
    return text.strip()


def first(node, tag=None, pred=None):
    for kid in node.kids:
        if kid.tag is None:
            continue
        if (tag is None or kid.tag == tag) and (pred is None or pred(kid)):
            return kid
        found = first(kid, tag, pred)
        if found is not None:
            return found
    return None


class Transcriber:
    def __init__(self, images=None, img_prefix="pictures/", min_icon=100):
        self.images = images or {}
        self.img_prefix = img_prefix
        self.min_icon = min_icon

    # ---------- 行内 ----------
    def inline(self, node):
        out = []
        for kid in node.kids:
            if kid.tag is None:
                out.append(esc(re.sub(r"\s+", " ", kid.text)))
                continue
            tag, cls = kid.tag, kid.attrs.get("class") or ""
            if "mw-editsection" in cls:
                continue
            if tag in ("b", "strong"):
                out.append("<b>" + self.inline(kid) + "</b>")
            elif tag in ("i", "em"):
                out.append("<em>" + self.inline(kid) + "</em>")
            elif tag == "br":
                out.append("<br>")
            elif tag == "img":
                alt = kid.attrs.get("alt") or ""
                if alt.startswith("由DLC添加的内容"):
                    out.append(BADGE.format(esc(alt.split("：", 1)[-1].strip())))
            elif tag == "sup":
                badges = [i.attrs.get("alt") or "" for i in find_all(kid, "img")]
                badges = [b for b in badges if b.startswith("由DLC添加的内容")]
                if badges:
                    out.append("".join(
                        BADGE.format(esc(b.split("：", 1)[-1].strip())) for b in badges))
                else:
                    out.append(self.inline(kid))
            else:
                out.append(self.inline(kid))
        return "".join(out)

    # ---------- 图片 ----------
    def img(self, node, extra_style=""):
        if node is None:
            return ""
        meta = self.images.get(node.attrs.get("src"))
        if not meta:
            return ""
        width = meta.get("w") or 400
        height = meta.get("h") or 240
        alt = meta.get("alt") or ""
        src = self.img_prefix + os.path.basename(meta["path"])
        style = "max-width:100%;height:auto;display:block;margin:22px auto 0;" + extra_style
        return (f'<img width="{width}" height="{height}" style="{style}" src="{src}" '
                f'data-original="{src}" alt="{esc(alt)}" class="lazy">')

    def thumb(self, div):
        img = first(div, "img")
        cap_div = first(div, "div", lambda n: "thumbcaption" in (n.attrs.get("class") or ""))
        blocks = [self.img(img, "border-radius:6px;")]
        if cap_div is not None:
            cap = tidy("".join(k.text if k.tag is None else "" for k in cap_div.kids)) or ""
            cap = tidy(self._text(cap_div))
            # 图注里带「放大」等噪声时，取最后一段文字
            if cap:
                blocks.append(f'<p style="{CAPTION_STYLE}">{esc(cap)}</p>')
        return [b for b in blocks if b]

    def _text(self, node):
        buf = []
        for kid in node.kids:
            if kid.tag is None:
                buf.append(kid.text)
            elif kid.tag == "img":
                continue
            else:
                buf.append(self._text(kid))
        return "".join(buf)

    # ---------- 块 ----------
    def walk(self, node):
        out = []
        for kid in node.kids:
            if kid.tag is None:
                continue
            tag, cls = kid.tag, kid.attrs.get("class") or ""
            if "mw-editsection" in cls or "toc" in cls.split(" ") or "toclevel" in cls:
                continue
            if tag in ("script", "style"):
                continue
            if tag in ("h2", "h3", "h4"):
                title = tidy(self._text_without(kid, ("mw-editsection",)))
                title = re.sub(r"\[编辑\]\s*$", "", title).strip()
                if title:
                    out.append(f'<{tag} style="{H_STYLE[tag]}">{esc(title)}</{tag}>')
            elif tag == "p":
                inner = tidy(self.inline(kid))
                if inner and inner != "<br>":
                    out.append(f"<p>{inner}</p>")
            elif tag == "ul" and "gallery" in cls:
                # 图集：每项是一张图，取图并保留说明文字
                for li in kid.kids:
                    if li.tag != "li":
                        continue
                    img = first(li, "img")
                    if img is None:
                        continue
                    block = self.img(img, "border-radius:6px;")
                    if block:
                        out.append(block)
                    cap = tidy(self._text(li))
                    if cap:
                        out.append('<p style="%s">%s</p>' % (CAPTION_STYLE, esc(cap)))
            elif tag == "ul":
                items = [tidy(self.inline(li)) for li in kid.kids if li.tag == "li"]
                items = [i for i in items if i]
                if items:
                    out.append("<ul>\n" + "\n".join(f"<li><p>{i}</p></li>" for i in items) + "\n</ul>")
            elif tag == "table":
                out.extend(self.table(kid))
            elif tag == "div":
                if "thumb" in cls:
                    out.extend(self.thumb(kid))
                elif "center" in cls:
                    out.append(self.img(first(kid, "img"), "border-radius:6px;"))
                else:
                    out.extend(self.walk(kid))
            elif tag == "hr":
                continue
            else:
                out.extend(self.walk(kid))
        return [x for x in out if x]

    def _own_rows(self, node):
        """只取属于当前表格的行，不吞掉嵌套表格的行。"""
        rows = []
        for kid in node.kids:
            if kid.tag is None:
                continue
            if kid.tag == "tr":
                rows.append(kid)
            elif kid.tag != "table":
                rows.extend(self._own_rows(kid))
        return rows

    def table(self, node):
        cls = node.attrs.get("class") or ""
        blocks = []
        if "infobox" in cls:
            # 信息框多为竖排布局，整张搬过来只会变成几十行窄格子；只取其中的图
            seen = set()
            for img in find_all(node, "img"):
                src = img.attrs.get("src")
                if src in seen:
                    continue
                seen.add(src)
                block = self.img(img, "border-radius:6px;")
                if block:
                    blocks.append(block)
            return blocks

        rows = []
        for tr in self._own_rows(node):
            cells = []
            for cell in tr.kids:
                if cell.tag not in ("td", "th"):
                    continue
                text = tidy(self.inline(cell))
                imgs = "".join(self.img(i) for i in find_all(cell, "img"))
                content = (text + imgs).strip()
                if not content:
                    continue
                tag = "th" if cell.tag == "th" else "td"
                cells.append('<%s style="%s">%s</%s>' % (tag, CELL_STYLE, content, tag))
            if cells:
                rows.append("<tr>" + "".join(cells) + "</tr>")
        if rows:
            blocks.append('<table style="%s">%s</table>' % (TABLE_STYLE, "".join(rows)))
        return blocks

    def _text_without(self, node, skip_classes=()):
        buf = []
        for kid in node.kids:
            if kid.tag is None:
                buf.append(kid.text)
                continue
            cls = kid.attrs.get("class") or ""
            if any(s in cls for s in skip_classes) or kid.tag == "img":
                continue
            buf.append(self._text_without(kid, skip_classes))
        return "".join(buf)


def run(page, images_path, title="", fragment="out/content.html", doc="out/page.html",
        img_prefix="pictures/", fixes_path=None):
    html = open(page, encoding="utf-8").read()
    root = parse(html)
    body = find(root, "div", lambda n: "mw-parser-output" in (n.attrs.get("class") or "")) or root
    images = {}
    if images_path and os.path.exists(images_path):
        with open(images_path, encoding="utf-8") as f:
            images = json.load(f)
    content = "\n".join(Transcriber(images, img_prefix).walk(body))

    if fixes_path and os.path.exists(fixes_path):
        with open(fixes_path, encoding="utf-8") as f:
            for old, new in json.load(f).items():
                content = content.replace(old, new)

    wrapper = ('max-width:880px;margin:0 auto;padding:28px 20px 64px;'
               'font-family:-apple-system,BlinkMacSystemFont,"PingFang SC","Microsoft YaHei",'
               '"Hiragino Sans GB",sans-serif;font-size:16px;line-height:1.95;color:#2e2e2e;'
               'background:#ffffff;word-break:break-word;')
    document = ("<!DOCTYPE html>\n<html lang=\"zh-CN\">\n<head>\n<meta charset=\"utf-8\">\n"
                "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">\n"
                f"<title>{esc(title or '百科词条')}</title>\n</head>\n"
                f"<body style=\"margin:0;padding:0;background:#ffffff;\">\n"
                f"<div style=\"{wrapper}\">\n{content}\n</div>\n</body>\n</html>\n")

    for path, text in ((fragment, content), (doc, document)):
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
    return {"fragment": os.path.abspath(fragment), "doc": os.path.abspath(doc),
            "chars": len(content), "images": content.count("<img"),
            "links": content.count("<a ")}


def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(description="转写成平台编码习惯的 HTML")
    ap.add_argument("--page", default="build/page.html")
    ap.add_argument("--images", default="pictures/images.json")
    ap.add_argument("--title", default="")
    ap.add_argument("--fragment", default="out/content.html")
    ap.add_argument("--doc", default="out/page.html")
    ap.add_argument("--img-prefix", default="pictures/")
    ap.add_argument("--fixes", default=None, help="站点修正 JSON：{原文: 替换}")
    args = ap.parse_args(argv)
    info = run(args.page, args.images, args.title, args.fragment, args.doc,
               args.img_prefix, args.fixes)
    print(json.dumps(info, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
