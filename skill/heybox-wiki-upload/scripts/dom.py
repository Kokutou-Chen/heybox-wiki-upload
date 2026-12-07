import re, json
from html.parser import HTMLParser

VOID = {"br", "img", "hr", "input", "meta", "link", "area", "base", "col", "embed", "source", "wbr"}

class Node:
    __slots__ = ("tag", "attrs", "kids", "parent", "text")
    def __init__(self, tag=None, attrs=None, text=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.kids = []
        self.parent = None
        self.text = text

class Tree(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.root = Node("root")
        self.cur = self.root

    def handle_starttag(self, tag, attrs):
        n = Node(tag, dict(attrs))
        n.parent = self.cur
        self.cur.kids.append(n)
        if tag not in VOID:
            self.cur = n

    def handle_startendtag(self, tag, attrs):
        n = Node(tag, dict(attrs))
        n.parent = self.cur
        self.cur.kids.append(n)

    def handle_endtag(self, tag):
        n = self.cur
        while n is not self.root and n.tag != tag:
            n = n.parent
        if n is not self.root:
            self.cur = n.parent

    def handle_data(self, data):
        t = Node(None, text=data)
        t.parent = self.cur
        self.cur.kids.append(t)

def parse(html):
    t = Tree()
    t.feed(html)
    t.close()
    return t.root

def txt(n):
    if n.tag is None:
        return n.text
    return "".join(txt(k) for k in n.kids)

def cls(n):
    return (n.attrs.get("class") or "")

def find(node, tag=None, predicate=None):
    for k in node.kids:
        if k.tag is None:
            continue
        if (tag is None or k.tag == tag) and (predicate is None or predicate(k)):
            return k
    return None

def find_all(node, tag=None, predicate=None, out=None):
    out = [] if out is None else out
    for k in node.kids:
        if k.tag is None:
            continue
        if (tag is None or k.tag == tag) and (predicate is None or predicate(k)):
            out.append(k)
        find_all(k, tag, predicate, out)
    return out
