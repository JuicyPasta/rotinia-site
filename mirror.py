"""Copy Rotinia's pages from the pages repository into a site of their own.

usage: python mirror.py <checkout of juicypasta.github.io> <out folder>

The pages are written in JuicyPasta/juicypasta.github.io, under rotinia/, and
are also served at https://juicypasta.github.io/rotinia/, where the app and its
store listings point for support and privacy. This puts the same files at the
root of https://rotinia.ottoapp.dev/:

  * every file of rotinia/ is copied as it is, except the tests (test/ folders);
  * in text files, the pages' address on the old host becomes the new one
    (canonical links, hreflang, og: tags, JSON-LD, and the address written
    out without https:// in print footers and diagrams), so a page that still
    names the old host there is right here, and one that already names the new
    host is left as it is;
  * the pages in STAYS are copied untouched and keep the old host as their
    canonical address: the stores link to them there;
  * sitemap.xml lists the source sitemap's Rotinia pages at the new address
    (an entry may be at either address), robots.txt points to it, and the
    IndexNow key file and the Google ownership file at the root of the source
    are copied;
  * CNAME names the host.

Nothing is fetched and nothing is decided here: what the source has is what
the site gets. Nothing should be published if a page names a canonical
address that is not its own here, or if a page or stylesheet points at a file
the site doesn't have: the pages may only use files of their own folder (a
`../site.css` above rotinia/ would be missing here). A page with no canonical
link is published as it is and named in the output.
"""
import re
import shutil
import sys
from pathlib import Path, PurePosixPath
from urllib.parse import unquote

APP = "rotinia"
HOST = f"{APP}.ottoapp.dev"
OLD = f"https://juicypasta.github.io/{APP}"
NEW = f"https://{HOST}"
# the pages' own address, with or without a path after it; never "rotinia-data" or the like
PAGES = re.compile(re.escape(OLD) + r"(?![-\w])(/?)")
# the same address written out without https:// (print footers, a diagram's credit line)
BARE = re.compile(r"(?<![\w./-])" + re.escape(OLD.removeprefix("https://")) + r"(?![-\w])")
# the same pages at the new address
NEW_PAGES = re.compile(re.escape(NEW) + r"(?![-\w.])(/?)")
TEXT = {".html", ".xml", ".json", ".js", ".mjs", ".css", ".txt", ".webmanifest", ".svg"}
# canonical at the old host (the App Store and Google Play listings link to it there)
STAYS = {"privacy.html"}
CANONICAL_TAG = re.compile(r"<link\b[^>]*\brel=[\"']canonical[\"'][^>]*>", re.I)
HREF = re.compile(r"\bhref=[\"']([^\"']*)[\"']", re.I)
KEY_FILE = re.compile(r"[0-9a-f]{32}\.txt")
# Search Console's proof of ownership: a public file, served unchanged
OWNERSHIP = re.compile(r"google[0-9a-f]{16}\.html")
# what a page or stylesheet loads or links to: href/src in HTML, url() in CSS, relative imports in JS
REFS = {
    ".html": re.compile(r"\b(?:href|src)\s*=\s*[\"']([^\"']*)[\"']", re.I),
    ".css": re.compile(r"url\(\s*[\"']?([^\"')]*)[\"']?\s*\)|@import\s+[\"']([^\"']*)[\"']", re.I),
    ".js": re.compile(r"(?:\bfrom|\bimport)\s*\(?\s*[\"'](\.{1,2}/[^\"']*)[\"']"),
    ".mjs": re.compile(r"(?:\bfrom|\bimport)\s*\(?\s*[\"'](\.{1,2}/[^\"']*)[\"']"),
}
ELSEWHERE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//|#)", re.I)


def rewrite(text):
    """The pages' old address -> the new one: `.../rotinia/x` -> `.../x`, and the address alone -> the site's root.

    Written out without https://, `juicypasta.github.io/rotinia/x` -> `rotinia.ottoapp.dev/x`."""
    return BARE.sub(HOST, PAGES.sub(NEW + "/", text))


def address(rel):
    """Where a file of the site is served: `es/x/index.html` -> `https://rotinia.ottoapp.dev/es/x/`."""
    path = PurePosixPath(rel).as_posix()
    if path == "index.html":
        path = ""
    elif path.endswith("/index.html"):
        path = path[: -len("index.html")]
    return f"{NEW}/{path}"


def canonicals(html):
    """The addresses a page's canonical links name, in order."""
    found = []
    for tag in CANONICAL_TAG.findall(html):
        href = HREF.search(tag)
        found.append(href.group(1) if href else "(no href)")
    return found


def sitemap(source_xml):
    """The <url> entries of the source sitemap that are Rotinia's, at the new address (the pages in STAYS left out)."""
    urls = re.findall(r"<url>\s*<loc>(.*?)</loc>(?:\s*<lastmod>(.*?)</lastmod>)?\s*</url>", source_xml, flags=re.S)
    stay = {f"{NEW}/{name}" for name in STAYS}
    rows, seen = [], set()
    for loc, lastmod in urls:
        loc = loc.strip()
        if PAGES.match(loc):
            new = rewrite(loc)
        elif NEW_PAGES.match(loc):
            new = NEW_PAGES.sub(NEW + "/", loc, count=1)
        else:
            continue
        if new in stay or new in seen:
            continue
        seen.add(new)
        rows.append(f"  <url><loc>{new}</loc>" + (f"<lastmod>{lastmod}</lastmod>" if lastmod else "") + "</url>")
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(rows) + "\n</urlset>\n"), len(rows)


def check(out):
    """Every page that names a canonical address names its own here (the old host's for STAYS).

    Returns (what is wrong, the pages with no canonical link)."""
    wrong, without = [], []
    for f in sorted(out.rglob("*.html")):
        rel = f.relative_to(out).as_posix()
        if OWNERSHIP.fullmatch(rel):
            continue
        found = canonicals(f.read_text(encoding="utf-8"))
        if not found:
            without.append(rel)
            continue
        want = f"{OLD}/{rel}" if rel in STAYS else address(rel)
        if found != [want]:
            wrong.append(f"{rel}: canonical {found}, should be {want}")
    return wrong, without


def broken(out):
    """Every local file a page, stylesheet or script refers to is in the site. Returns what is missing."""
    missing = []
    for f in sorted(p for p in out.rglob("*") if p.is_file() and p.suffix.lower() in REFS):
        rel = f.relative_to(out).as_posix()
        for m in REFS[f.suffix.lower()].finditer(f.read_text(encoding="utf-8")):
            ref = next((g for g in m.groups() if g is not None), "").strip()
            path = unquote(ref.split("#")[0].split("?")[0])
            if not path or ELSEWHERE.match(ref) or "{" in ref:
                continue
            parts = []
            for part in (path.lstrip("/") if path.startswith("/") else f"{PurePosixPath(rel).parent}/{path}").split("/"):
                if part in ("", "."):
                    continue
                if part == "..":
                    if not parts:
                        parts = None
                        break
                    parts.pop()
                else:
                    parts.append(part)
            target = out.joinpath(*parts) if parts is not None else None
            if target is None or not (target.is_file() or (target / "index.html").is_file()):
                where = "above the site" if target is None else "missing"
                missing.append(f"{rel}: {ref} ({where})")
    return missing


def mirror(source, out):
    source, out = Path(source), Path(out)
    pages = source / APP
    if not (pages / "index.html").is_file():
        raise SystemExit(f"{pages}/index.html is not there: nothing is written")
    if out.exists():
        shutil.rmtree(out)
    files = changed = 0
    for f in sorted(p for p in pages.rglob("*") if p.is_file()):
        rel = f.relative_to(pages)
        if any(part.startswith(".") for part in rel.parts) or "test" in rel.parts[:-1]:
            continue
        to = out / rel
        to.parent.mkdir(parents=True, exist_ok=True)
        files += 1
        if f.suffix.lower() in TEXT and rel.as_posix() not in STAYS:
            text = f.read_text(encoding="utf-8")
            new = rewrite(text)
            changed += new != text
            to.write_text(new, encoding="utf-8")
        else:
            shutil.copyfile(f, to)
    xml, n = sitemap((source / "sitemap.xml").read_text(encoding="utf-8")) if (source / "sitemap.xml").is_file() else ("", 0)
    if n:
        (out / "sitemap.xml").write_text(xml, encoding="utf-8")
        (out / "robots.txt").write_text(f"User-agent: *\nAllow: /\n\nSitemap: {NEW}/sitemap.xml\n", encoding="utf-8")
    for key in sorted(source.glob("*.txt")):
        if KEY_FILE.fullmatch(key.name) and key.read_text(encoding="utf-8").strip() == key.stem:
            shutil.copyfile(key, out / key.name)
    for proof in sorted(source.glob("google*.html")):
        if OWNERSHIP.fullmatch(proof.name):
            shutil.copyfile(proof, out / proof.name)
    (out / "CNAME").write_text(HOST + "\n", encoding="utf-8")
    (out / ".nojekyll").write_text("")
    wrong, without = check(out)
    wrong += broken(out)
    if wrong:
        shutil.rmtree(out)
        raise SystemExit("nothing should be published:\n  " + "\n  ".join(wrong))
    return files, changed, n, without


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    files, changed, n, without = mirror(sys.argv[1], sys.argv[2])
    print(f"{files} files, {changed} with the address rewritten, {n} pages in the sitemap"
          + (f"; no canonical link: {', '.join(without)}" if without else ""))
