"""Inventory the Wikisource snapshots offline. Never execute scripts or load URLs."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = ROOT / "third_party/wikisource"
JS = UPSTREAM / "inline.js.in"
REVISION = re.compile(r"TemplateStyles:r(\d+)(?:/[\w./-]+)?")
RESOURCE = re.compile(r"@import\b|url\s*\(|image-set\s*\(|expression\s*\(", re.I)


def compact(source):
    """Remove formatting only for the known templates, preserving strings and regexes."""
    source = re.sub(r"/\*.*?\*/|^\s*//[^\n]*", "", source, flags=re.S | re.M)
    tokens = re.findall(r"""'[^']*'|"[^"]*"|/[^/]+/g?|\w+|[^\s]""", source)
    result = ""
    for token in tokens:
        if result and result[-1].isalnum() and token[0].isalnum():
            result += " "
        result += token
    return result


def check_js(body, template, fields):
    """Keep JSON as data. Compare all remaining characters to the source template."""
    values = {}
    for name in fields:
        prefix, template = template.split("$" + name, 1)
        if not body.startswith(prefix):
            raise ValueError(f"Unexpected code before {name}")
        value, end = json.JSONDecoder().raw_decode(body, len(prefix))
        if name == "CLASS" and not re.fullmatch(r"[\w -]+", value):
            raise ValueError("Unexpected classes")
        if name == "TOKENS" and set(value.values()) != {"+\\"}:
            raise ValueError("Unexpected user-specific tokens")
        values[name] = value
        body = body[end:]
    if body != template:
        raise ValueError("Unexpected trailing code")
    return values


class Page(HTMLParser):
    def __init__(self, record, templates):
        super().__init__()
        self.site = urlsplit(record["url"]).hostname
        if self.site not in {"en.wikisource.org", "zh.wikisource.org"}:
            raise ValueError(f"Unknown site: {self.site}")
        self.templates = templates
        self.block = None
        self.items = Counter()
        self.css = {}
        self.refs = set()
        self.revision = record["revision"]
        self.content = False
        self.version = None
        self.license = None

    def add(self, kind, value):
        self.items[kind, value] += 1

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if a.get("id") in {"mw-content-text", "catlinks"}:
            self.content = a["id"] == "mw-content-text"
        if tag in {"svg", "object", "iframe", "embed", "canvas", "video", "audio", "base", "applet"}:
            raise ValueError(f"Unexpected {tag}")
        if tag == "meta" and a.get("name") == "generator":
            self.version = a["content"]
        if tag == "script" and a.get("type") not in {None, "application/ld+json"}:
            raise ValueError("Unexpected script type")
        if tag in {"script", "style"}:
            self.block = (tag, a)
        if tag == "link" and a.get("rel") == "license":
            self.license = a["href"]
        for key, value in attrs:
            if key.startswith("on") or key == "srcdoc":
                raise ValueError(f"Unhandled executable attribute: {key}")
            if value is None:
                continue
            if key == "style":
                self.inline_style(a, value)
            if key in {"href", "src", "srcset", "action", "poster", "background", "data", "xlink:href"}:
                self.reference(tag, key, value, a)

    def reference(self, tag, key, value, attrs):
        if tag == "a" and key == "href" and value == self.templates["print"]:
            self.add("Skin.print", value)
            return
        if value.startswith("mw-data:"):
            self.refs.add(value.removeprefix("mw-data:"))
            self.add("TemplateStyles.ref", value)
            return
        if value.startswith("#"):
            self.add("fragment", value)
            return
        variants = value.split(",") if key == "srcset" else [value]
        for variant in variants:
            url = variant.strip().split()[0]
            target = urlsplit(url)
            if target.scheme not in {"", "http", "https"}:
                raise ValueError(f"Unexpected scheme in {tag}.{key}")
            kind = tag + "." + (attrs["rel"] if tag == "link" else key)
            if target.path == "/w/load.php":
                kind = "ResourceLoader." + tag
            self.add(kind, url)

    def inline_style(self, attrs, value):
        classes = attrs.get("class", "").split()
        if RESOURCE.search(value):
            raise ValueError("Unexpected CSS resource or expression")
        if "mw-logo-wordmark" in classes:
            origin = "Vector"
        elif "Special:CentralAutoLogin/" in attrs.get("src", ""):
            origin = "CentralAuth"
        elif any(re.fullmatch("quality[0-4e]", c) for c in classes):
            origin = "ProofreadPage"
        elif "mw-inputbox-centered" in classes:
            origin = "InputBox"
        elif self.content:
            origin = "Wikisource"
        else:
            raise ValueError("Unknown interface styling")
        self.add("style." + origin, value)

    def handle_data(self, data):
        if self.block:
            tag, attrs = self.block
            if tag == "style":
                key = attrs["data-mw-deduplicate"]
                if not REVISION.fullmatch(key) or RESOURCE.search(data):
                    raise ValueError(f"Unexpected CSS in {key}")
                self.css[key] = data
                self.add("TemplateStyles", data)
            elif "src" in attrs:
                raise ValueError("External script has embedded content")
            elif attrs.get("type") == "application/ld+json":
                if json.loads(data)["@type"] != "Article":
                    raise ValueError("Unknown metadata")
                self.add("JSON-LD", data)
            else:
                self.script(data)

    def handle_endtag(self, tag):
        if tag in ("script", "style"):
            self.block = None

    def script(self, data):
        if "RLCONF=" in data:
            prefix = self.site.split(".")[0] + "wikisource"
            template = self.templates["prefs"].replace("__COOKIE_PREFIX__", prefix)
            check_js(data, template + self.templates["config"],
                     ["CLASS", "CONFIG", "STATE", "MODULES"])
            kind = "ClientHtml"
        elif "mw.user.tokens.set" in data:
            kind = "options"
            check_js(data, self.templates[kind], ["TOKENS"])
        elif "node.outerHTML" in data:
            kind = "notice"
            notice = check_js(data, self.templates[kind], ["NOTICE"])["NOTICE"]
            # The HTML assigned to outerHTML is itself a separate document fragment.
            fragment = Page({"url": f"https://{self.site}/", "revision": self.revision}, self.templates)
            fragment.feed(notice)
            fragment.close()
            for (name, value), count in fragment.items.items():
                if name != "a.href":
                    raise ValueError("Unexpected component in site notice")
                self.items["notice.href", value] += count
        else:
            kind = "report"
            check_js(data, self.templates[kind], ["REPORT"])
        self.add("JS." + kind, data)

    def check(self, html):
        # Cross-check raw markup too, including tags hidden from the HTML parser.
        if re.search(r"(?<![\w-])data:|base64,|@font-face|<svg\b", html, re.I):
            raise ValueError("Review possible embedded asset")
        self.feed(html)
        self.close()
        if self.version not in {"MediaWiki 1.48.0-wmf.7", "MediaWiki 1.48.0-wmf.8"}:
            raise ValueError("Unknown generator")
        if self.license != "https://creativecommons.org/licenses/by-sa/4.0/deed." + self.site[:2]:
            raise ValueError("Review page license")
        if self.refs - self.css.keys():
            raise ValueError("Unresolved TemplateStyles reference")
        scripts = sum(n for (kind, _), n in self.items.items()
                      if kind.startswith("JS.") or kind in {"JSON-LD", "ResourceLoader.script"})
        if scripts != len(re.findall(r"<script\b", html, re.I)) or self.block:
            raise ValueError("Unaccounted script")
        if len(re.findall(r"<style\b", html, re.I)) != len(self.css):
            raise ValueError("Unaccounted stylesheet")


def audit():
    templates = {name: compact(body) for name, body in
                 re.findall(r"^@@ (\w+)\n(.*?)(?=^@@ |\Z)", JS.read_text(encoding="utf-8"), re.M | re.S)}
    # Retain the two line breaks emitted by MediaWiki between fragments.
    templates["config"] = templates["config"].replace(";RLSTATE", ";\nRLSTATE")
    templates["options"] = templates["options"].replace(";}]", ";\n}]")
    prefs = (UPSTREAM / "clientprefs.js").read_text(encoding="utf-8")
    templates["prefs"] = compact(prefs).replace("$VARS.jsClass", "$CLASS")
    sources = ROOT / "sources"
    files = set(sources.rglob("*.html"))
    pages = {}
    for manifest in sorted(sources.glob("*/pages.json")):
        for record in json.loads(manifest.read_text(encoding="utf-8")):
            if record.get("wikisource_status") == 404:
                continue
            if "oldid=" not in record["revision"] or (
                    urlsplit(record["revision"]).hostname != urlsplit(record["url"]).hostname):
                raise ValueError(f"Missing revision in {manifest}")
            path = manifest.parent / "html" / record["file"]
            files.remove(path)
            page = Page(record, templates)
            try:
                page.check(path.read_text(encoding="utf-8"))
            except Exception as error:
                raise ValueError(f"{path.name} ({path.parent.parent.name}): {error}") from error
            pages[path.relative_to(ROOT).as_posix()] = page
    if files:
        raise ValueError(f"Pages missing from manifests: {files}")
    return pages


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="List hashes, origins and occurrences")
    args = parser.parse_args()
    pages = audit()
    inventory = defaultdict(lambda: defaultdict(dict))
    versions = Counter()
    styles = {}
    literals = {}
    for path, page in pages.items():
        versions[page.version] += 1
        for (kind, value), count in page.items.items():
            digest = sha256(value.encode()).hexdigest()
            inventory[kind][digest][path] = count
            # Keep URL and CSS lookup possible without duplicating page-specific JSON.
            if args.json and not kind.startswith("JS.") and kind != "JSON-LD":
                literals[digest] = value
        for key, css in page.css.items():
            url = f"https://{page.site}/w/index.php?oldid={REVISION.fullmatch(key)[1]}"
            digest = sha256(css.encode()).hexdigest()
            if styles.setdefault(url, digest) != digest:
                raise ValueError(f"Inconsistent CSS at {url}")
    if args.json:
        records = {path: {"revision": page.revision, "generator": page.version,
                          "license": page.license} for path, page in pages.items()}
        json.dump({"pages": records, "styles": styles, "components": inventory, "values": literals},
                  sys.stdout, indent=2, sort_keys=True)
        return
    print(len(pages), "pages", dict(versions))
    print("Occurrences / distinct values")
    for kind, values in sorted(inventory.items()):
        print(kind, sum(sum(files.values()) for files in values.values()), len(values))
    print(len(styles), "TemplateStyles revisions")
    for group in ("JS.", "style."):
        variants = {digest for kind, values in inventory.items() if kind.startswith(group)
                    for digest in values}
        print(group, len(variants), "distinct values across origins")


if __name__ == "__main__":
    main()
