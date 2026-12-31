import argparse
import json
import os
import re
import tempfile
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path, PurePosixPath
from urllib.parse import quote, unquote, urljoin, urlsplit, urlunsplit


SOURCE = "https://trails-game.com/walkthrough/zero-kai-walkthrough/"
MAX_BYTES = 4 * 1024 * 1024
MAX_ROWS = 12000
MAX_UNITS = 4096
HEADINGS = set("h1 h2 h3 h4 h5 h6".split())
VOID = set("area base br col embed hr img input link meta param source track wbr".split())
PARAGRAPH_END = HEADINGS | set(
    "address article aside blockquote details div dl dt dd fieldset figcaption "
    "figure footer form header hgroup hr li main menu nav ol p pre section "
    "summary table tbody td th thead tfoot tr ul".split()
)
BLOCKS = PARAGRAPH_END | {"caption", "center"}
EXCLUDED = set(
    "address aside audio button canvas embed footer form header iframe input "
    "nav noscript object script select style svg template textarea video".split()
)
EXCLUDED_MARKERS = set(
    "ad ads advertisement adsbygoogle cookie-banner cookie-consent privacy-policy "
    "comments cookie-notice elementor-accordion-icon elementor-widget-post-info "
    "expandall collapseall site-navigation table-of-contents toc wp-block-navigation".split()
)
FOLDED_CONTENT = {
    "accordion-body", "accordion-collapse", "accordion-content",
    "collapseomatic_content", "elementor-tab-content",
}
ACCORDIONS = {"accordion", "elementor-accordion"}
ACCORDION_ITEMS = {"accordion-item", "elementor-accordion-item"}
ACCORDION_TITLES = {"accordion-header", "accordion-title", "elementor-tab-title"}
HIDDEN_STYLE = re.compile(r"(?:^|;)\s*(?:display\s*:\s*none|visibility\s*:\s*hidden)\b", re.I)
FILE_LABEL = re.compile(r"^(?:\w+://|data:)|^[^\s]+\.(?:avif|gif|jpe?g|png|svg|webp)$", re.I)
DECORATION = re.compile(r"(?:^|[-_])(?:avatar|emoji|icon|logo|pixel|placeholder|spacer|tracker|tracking)(?:[-_.]|$)", re.I)
IMAGE_HOSTS = {"trails-game.com", "cdn.trails-game.com"}
IMAGE_SUFFIXES = {".avif", ".gif", ".jpeg", ".jpg", ".png", ".webp"}
CONTACT = re.compile(r"(?<![\w@])[\w.!#$%&'*+/=?^\x60{|}~-]+@[\w.-]+\.[A-Za-z]{2,}(?![\w@])")
CONTROLS = {code: None for code in range(32) if not chr(code).isspace()}
CONTROLS.update({0x200B: None, 0xFEFF: None})


@dataclass
class Element:
    tag: str
    attrs: dict = field(default_factory=dict)
    children: list = field(default_factory=list)

    @property
    def classes(self):
        return set(self.attrs.get("class", "").split())


class Document(HTMLParser):
    def __init__(self):
        super().__init__()
        self.root = Element("")
        self.stack = [self.root]

    def close_open(self, tags, boundaries=()):
        for index in range(len(self.stack) - 1, 0, -1):
            tag = self.stack[index].tag
            if tag in tags:
                del self.stack[index:]
                break
            if tag in boundaries:
                break

    def handle_starttag(self, tag, attrs):
        if tag in PARAGRAPH_END:
            self.close_open({"p"}, {"table", "td", "th"})
        if tag == "li":
            self.close_open({"li"}, {"ul", "ol", "menu"})
        if tag in {"td", "th", "tr", "tbody", "thead", "tfoot"}:
            self.close_open({"td", "th"}, {"tr", "table"})
        if tag in {"tr", "tbody", "thead", "tfoot"}:
            self.close_open({"tr"}, {"table", "tbody", "thead", "tfoot"})
        if tag in {"tbody", "thead", "tfoot"}:
            self.close_open({"tbody", "thead", "tfoot"}, {"table"})
        element = Element(tag, {name: value or "" for name, value in attrs})
        self.stack[-1].children.append(element)
        if tag not in VOID:
            self.stack.append(element)

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)

    def handle_endtag(self, tag):
        self.close_open({tag})

    def handle_data(self, data):
        self.stack[-1].children.append(data)


def clean(text):
    text = CONTACT.sub("", text.translate(CONTROLS))
    return " ".join(text.split())


def excluded(element):
    attrs = element.attrs
    classes = element.classes
    element_id = attrs.get("id", "").lower()
    if (element.tag in EXCLUDED or EXCLUDED_MARKERS & (classes | {element_id})
            or attrs.get("role") in {"banner", "contentinfo", "dialog", "navigation", "search"}
            or attrs.get("href", "").lower().startswith(("mailto:", "tel:"))):
        return True
    if classes & FOLDED_CONTENT or element_id.startswith("swapexcerpt-"):
        return False
    return ("hidden" in attrs or attrs.get("aria-hidden") == "true"
            or bool(HIDDEN_STYLE.search(attrs.get("style", ""))))


def elements(root):
    pending = [root]
    while pending:
        element = pending.pop()
        if isinstance(element, Element) and not excluded(element):
            yield element
            pending.extend(reversed(element.children))


def is_chapter(element):
    return element.tag == "h4" and "chapter" in element.classes


def guide_root(root):
    nodes = list(elements(root))
    post = next((node for node in nodes
                 if "elementor-widget-theme-post-content" in node.classes
                 and any(map(is_chapter, elements(node)))), None)
    candidates = list(elements(post)) if post else nodes
    for node in candidates:
        if node.classes & ACCORDIONS and any(map(is_chapter, elements(node))):
            return node
    if post:
        return post
    for node in candidates:
        if node.tag in {"main", "article"} or "entry-content" in node.classes:
            if any(map(is_chapter, elements(node))):
                return node
    if any(map(is_chapter, candidates)):
        return next((node for node in candidates if node.tag == "body"), root)
    raise ValueError("No guide chapters found (expected h4.chapter).")


def image_label(*labels):
    for raw in labels:
        label = clean(raw)
        if (label and label.lower() not in {"image", "photo", "picture", "placeholder"}
                and not FILE_LABEL.search(label)):
            return label
    return ""


def image_url(candidate):
    if not candidate or any(ord(character) < 32 for character in candidate):
        return ""
    try:
        parsed = urlsplit(urljoin(SOURCE, candidate.strip()))
    except ValueError:
        return ""
    if parsed.scheme != "https" or parsed.netloc.lower() not in IMAGE_HOSTS:
        return ""
    path = unquote(parsed.path)
    if (not path.startswith("/wp-content/uploads/") or "\\" in path or ".." in path.split("/")
            or any(ord(character) < 32 for character in path)
            or re.search(r"%(?![0-9a-f]{2})", parsed.path, re.I)):
        return ""
    filename = PurePosixPath(path)
    if filename.suffix.lower() not in IMAGE_SUFFIXES or DECORATION.search(filename.name):
        return ""
    encoded_path = quote(parsed.path, safe="/%:@!$&'()*+,;=")
    return urlunsplit(("https", parsed.netloc.lower(), encoded_path, "", ""))


def srcset_urls(attributes):
    for key in ("data-srcset", "data-lazy-srcset", "srcset"):
        candidates = []
        for entry in attributes.get(key, "").split(","):
            fields = entry.split()
            if fields:
                descriptor = fields[1] if len(fields) == 2 else "1x"
                preference = float(descriptor[:-1]) if re.fullmatch(r"[0-9]+(?:\.[0-9]+)?[wx]", descriptor) else 0
                candidates.append((preference, fields[0]))
        yield from (url for _, url in sorted(candidates, reverse=True))


def picture(node, anchor, sources, caption):
    attrs = node.attrs
    if any(DECORATION.search(class_name) for class_name in node.classes):
        return None
    for axis in ("width", "height"):
        dimension = attrs.get(axis, "")
        if re.fullmatch(r"[0-9]{1,2}", dimension) and int(dimension) <= 24:
            return None
    label = image_label(attrs.get("alt", ""), attrs.get("title", ""), anchor.get("data-dt-img-description", ""))
    candidates = [anchor.get("href", "")]
    candidates.extend(attrs.get(key, "") for key in ("data-src", "data-lazy-src", "data-original", "src"))
    candidates.extend(srcset_urls(attrs))
    for source in sources:
        candidates.extend(srcset_urls(source))
    for candidate in candidates:
        url = image_url(candidate)
        if url:
            return {"kind": "image", "text": label or caption or "配图", "url": url}
    return ["note", label] if label and label != caption else None


def plain_text(root, separator=" "):
    parts = []
    pending = [root]
    while pending:
        node = pending.pop()
        if isinstance(node, str):
            parts.append(node)
        elif not excluded(node):
            if node.tag != "img":
                if node.tag == "br" or node.tag in BLOCKS:
                    parts.append("\0")
                if node.tag in BLOCKS:
                    pending.append("\0")
                pending.extend(reversed(node.children))
    return separator.join(line for part in "".join(parts).split("\0") if (line := clean(part)))


def units(text):
    return len(text.encode("utf-16-le")) // 2


def span(cell, attr, maximum):
    value = cell.attrs.get(attr, "")
    if value.isascii() and value.isdecimal() and len(value) <= 5:
        return min(int(value), maximum)
    return 1


def table_records(table):
    pending = list(reversed(table.children))
    records = []
    while pending:
        node = pending.pop()
        if not isinstance(node, Element) or excluded(node):
            continue
        if node.tag in {"thead", "tbody", "tfoot"}:
            pending.extend(reversed(node.children))
        elif node.tag in {"tr", "caption"}:
            records.append(node)
    occupied = {}
    for index, record in enumerate(records):
        if record.tag == "caption":
            yield "note", plain_text(record)
            continue
        cells = []
        for cell in record.children:
            if not isinstance(cell, Element) or cell.tag not in {"th", "td"} or excluded(cell):
                continue
            while occupied.get(len(cells), -1) >= index:
                cells.append("")
            width = max(1, span(cell, "colspan", 1000))
            height = span(cell, "rowspan", len(records)) or len(records)
            if height > 1:
                for column in range(len(cells), len(cells) + width):
                    occupied[column] = index + height - 1
            cells.extend([plain_text(cell, " / ")] + [""] * (width - 1))
        if any(cells):
            yield "table", "\t".join(cells)
        for node, anchor, sources in image_elements(record):
            yield "image", picture(node, anchor, sources, "")


def image_elements(root):
    pending = [(root, {}, ())]
    while pending:
        node, anchor, sources = pending.pop()
        if not isinstance(node, Element) or excluded(node):
            continue
        if node.tag == "a":
            anchor = node.attrs
        if node.tag == "picture":
            sources = picture_sources(node)
        if node.tag == "img":
            yield node, anchor, sources
        pending.extend((child, anchor, sources) for child in reversed(node.children))


def picture_sources(node):
    return [child.attrs for child in node.children
            if isinstance(child, Element) and child.tag == "source" and not excluded(child)]


class GuideRows:
    def __init__(self):
        self.rows = []
        self.parts = []
        self.excerpts = {}
        self.chapter_seen = False

    def add(self, kind, text):
        self.add_row([kind, text], kind, text)

    def add_row(self, row, kind, text):
        if not text.strip():
            return
        if units(text) > MAX_UNITS:
            raise ValueError(f"A {kind} row exceeds {MAX_UNITS} UTF-16 units.")
        if kind == "chapter":
            self.chapter_seen = True
        if not self.rows and kind != "chapter":
            self.rows.append(["chapter", "前言"])
        if len(self.rows) == MAX_ROWS:
            raise ValueError(f"The guide exceeds {MAX_ROWS} rows.")
        self.rows.append(row)

    def add_picture(self, row):
        if isinstance(row, dict):
            self.add_row(row, row["kind"], row["text"])
        elif row:
            self.add(*row)

    def flush(self, kind):
        if self.parts:
            self.add(kind, clean("".join(self.parts)))
            self.parts.clear()

    def table(self, element):
        lines = []
        length = 0
        for kind, text in table_records(element):
            if not text:
                continue
            size = units(text) if kind == "table" else 0
            if lines and (kind != "table" or length + 1 + size > MAX_UNITS):
                self.add("table", "\n".join(lines))
                lines.clear()
                length = 0
            if kind == "table":
                if size > MAX_UNITS:
                    raise ValueError(f"A table record exceeds {MAX_UNITS} UTF-16 units.")
                length += size + bool(lines)
                lines.append(text)
            elif kind == "image":
                self.add_picture(text)
            else:
                self.add(kind, text)
        if lines:
            self.add("table", "\n".join(lines))

    def render(self, root):
        pending = [(root, "body", False, "", {}, ())]
        while pending:
            node, kind, exiting, caption, anchor, sources = pending.pop()
            if exiting:
                self.flush(kind)
                continue
            if isinstance(node, str):
                self.parts.append(node)
                continue
            if excluded(node):
                continue
            tag = node.tag
            classes = node.classes
            node_id = node.attrs.get("id", "")
            if tag in {"br", "hr"}:
                self.flush(kind)
                continue
            if tag == "img":
                row = picture(node, anchor, sources, caption)
                if row:
                    self.flush(kind)
                    self.add_picture(row)
                continue
            if tag == "table":
                self.flush(kind)
                self.table(node)
                continue
            if is_chapter(node):
                row_kind = "chapter"
            elif "text-divider" in classes:
                row_kind = "section"
            elif tag in HEADINGS or tag == "summary" or classes & (ACCORDION_TITLES | {"collapseomatic"}):
                row_kind = "heading"
            else:
                row_kind = None
            if row_kind:
                self.flush(kind)
                self.add(row_kind, plain_text(node))
                continue
            note_block = (tag in {"blockquote", "figcaption"} or "collapseomatic_excerpt" in classes
                          or node_id.startswith("swapexcerpt-"))
            if note_block:
                self.flush(kind)
                if tag == "figcaption" and self.rows and isinstance(self.rows[-1], dict):
                    if self.rows[-1]["text"] == plain_text(node):
                        continue
                if node_id.startswith("excerpt-"):
                    self.excerpts[node_id] = plain_text(node)
                if node_id.startswith("swapexcerpt-") and self.excerpts.get(node_id[4:]) == plain_text(node):
                    continue
                kind = "note"
            children = node.children
            if classes & ACCORDION_ITEMS:
                titles = {plain_text(child) for child in elements(node) if is_chapter(child)}
                children = [
                    child for child in children
                    if not (isinstance(child, Element) and child.classes & ACCORDION_TITLES
                            and plain_text(child) in titles)
                ]
            if tag == "figure":
                caption = next((plain_text(child) for child in children
                                if isinstance(child, Element) and child.tag == "figcaption" and not excluded(child)), "")
            if tag == "a":
                anchor = node.attrs
            if tag == "picture":
                sources = picture_sources(node)
            if tag in BLOCKS or note_block:
                self.flush(kind)
                pending.append((node, kind, True, caption, anchor, sources))
            pending.extend((child, kind, False, caption, anchor, sources) for child in reversed(children))
        self.flush("body")
        return self.rows


def convert_html(html):
    document = Document()
    document.feed(html)
    document.close()
    guide = GuideRows()
    rows = guide.render(guide_root(document.root))
    if not guide.chapter_seen:
        raise ValueError("No nonempty guide chapters found.")
    result = {"schema": 1, "source": SOURCE, "rows": rows}
    encoded = json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if len(encoded) > MAX_BYTES:
        raise ValueError("The UTF-8 JSON exceeds 4 MiB.")
    return encoded


def write_output(path, data):
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".guide-", delete=False) as output:
            temporary_path = Path(output.name)
            output.write(data)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Convert a locally saved guide HTML page to UTF-8 JSON.")
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.output.exists() and args.input.samefile(args.output):
            raise ValueError("Use a different path for the HTML input and JSON output.")
        encoded = convert_html(args.input.read_text(encoding="utf-8-sig"))
        write_output(args.output, encoded)
    except (OSError, ValueError) as error:
        parser.exit(1, f"prepare: {error}\n")


if __name__ == "__main__":
    main()
