"""Generate deterministic XML and text sitemaps from canonical, indexable HTML."""
import argparse
from html.parser import HTMLParser
from pathlib import Path
from xml.sax.saxutils import escape

BASE = "https://spk-c.github.io/ninfer-all-rtx4090/"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canonicals = []
        self.noindex = False

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "link" and "canonical" in a.get("rel", "").lower().split():
            self.canonicals.append(a.get("href"))
        if tag == "meta" and a.get("name", "").lower() in ("robots", "googlebot"):
            self.noindex |= bool({"noindex", "none"} & set(a.get("content", "").lower().replace(",", " ").split()))


def render(root):
    urls = []
    for path in sorted(root.glob("*.html")):
        page = Page()
        page.feed(path.read_text(encoding="utf-8"))
        if path.name == "404.html" or page.noindex:
            continue
        expected = BASE + ("" if path.name == "index.html" else path.name)
        if page.canonicals != [expected]:
            raise SystemExit(f"{path.name}: expected canonical {expected}")
        urls.append(expected)
    if BASE not in urls:
        raise SystemExit("Indexable home page missing")
    urls.sort()
    xml = '<?xml version="1.0" encoding="UTF-8"?>\n'
    xml += '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
    xml += "".join(f"  <url><loc>{escape(url)}</loc></url>\n" for url in urls)
    xml += "</urlset>\n"
    return {"sitemap.xml": xml, "sitemap.txt": "\n".join(urls) + "\n"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("site", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    for name, content in render(args.site).items():
        target = args.site / name
        expected = content.encode("utf-8")
        if args.check:
            if not target.is_file() or target.read_bytes() != expected:
                raise SystemExit(f"{target}: missing or stale sitemap")
        else:
            target.write_bytes(expected)
        print(f"{name}: {'verified' if args.check else 'generated'}")


if __name__ == "__main__":
    main()
