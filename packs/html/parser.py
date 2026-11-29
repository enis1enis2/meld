"""HTML element-tree parser/renderer for the html pack."""
from html.parser import HTMLParser


class _Tree(HTMLParser):
    def __init__(self):
        super().__init__()
        self.roots = []
        self.stack = []

    def handle_starttag(self, tag, attrs):
        node = {"tag": tag, "attrs": dict(attrs), "children": []}
        (self.stack[-1]["children"] if self.stack else self.roots).append(node)
        self.stack.append(node)

    def handle_endtag(self, tag):
        if self.stack:
            self.stack.pop()

    def handle_data(self, data):
        if data.strip() and self.stack:
            self.stack[-1]["children"].append(data.strip())


def _emit(node):
    attrs = "".join(f' {key}="{value}"' for key, value in node["attrs"].items())
    body = "".join(_emit(c) if isinstance(c, dict) else str(c)
                   for c in node["children"])
    return f"<{node['tag']}{attrs}>{body}</{node['tag']}>"


def parse(text):
    docs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if "<" not in line or ">" not in line:
            raise ValueError(f"invalid html element: {line!r}")
        tree = _Tree()
        tree.feed(line)
        docs.append(tree.roots)
    return docs


def render(values):
    return ["".join(_emit(node) for node in roots) for roots in values]
