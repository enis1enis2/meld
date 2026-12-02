"""Markdown-to-HTML renderer for the markdown pack."""
import markdown

# Canonical markdown evaluation returns rendered HTML, not raw source text.
EVAL_RENDER = True


def parse(text):
    docs = []
    for line in text.splitlines():
        if not line.strip():
            continue
        if "[" in line and "]" not in line:
            raise ValueError(f"unbalanced markdown link: {line!r}")
        docs.append(line.strip())
    return docs


def render(values):
    lines = []
    for value in values:
        source = value if str(value).startswith("#") else "# " + str(value)
        lines.append(markdown.markdown(source).strip())
    return lines
