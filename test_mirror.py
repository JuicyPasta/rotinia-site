"""mirror.py: the pages' address is rewritten and nothing else is, privacy keeps the old host, the sitemap is the
app's alone, a page without a canonical link still goes out, and a page that would break here stops the run."""
from pathlib import Path

import pytest

import mirror

APP, OLD, NEW = mirror.APP, mirror.OLD, mirror.NEW


def page(canonical=None, more=""):
    return (f'<link rel="canonical" href="{canonical}">' if canonical else "<title>a page</title>") + more


def test_the_pages_address_becomes_the_new_one():
    assert mirror.rewrite(f'<link rel="canonical" href="{OLD}/">') == f'<link rel="canonical" href="{NEW}/">'
    assert mirror.rewrite(f'hreflang="es" href="{OLD}/es/a-page/"') == f'hreflang="es" href="{NEW}/es/a-page/"'
    assert mirror.rewrite(f'"url":"{OLD}"') == f'"url":"{NEW}/"'
    assert mirror.rewrite(f"{OLD}/icon.png") == f"{NEW}/icon.png"
    assert mirror.rewrite(f"{OLD}/a-tool/?x=1&y=2") == f"{NEW}/a-tool/?x=1&y=2"
    # written out without https://, as in a print footer or a diagram's credit line
    assert mirror.rewrite(f"Free log: juicypasta.github.io/{APP}/es/a-page/ ·") == f"Free log: {mirror.HOST}/es/a-page/ ·"
    assert mirror.rewrite(f'<text class="src">juicypasta.github.io/{APP}</text>') == f'<text class="src">{mirror.HOST}</text>'


def test_other_addresses_are_left_alone():
    for same in [f"https://juicypasta.github.io/{APP}-data/v1/", f"https://juicypasta.github.io/{APP}x/",
                 f"juicypasta.github.io/{APP}-data/", f"https://example.com/juicypasta.github.io/{APP}/",
                 "https://juicypasta.github.io/latecup/", "https://juicypasta.github.io/", f"https://example.com/{APP}/",
                 f"{NEW}/a-tool/", "https://jetcalm.app/", "https://apps.apple.com/app/id123?pt=126820905&amp;ct=web&amp;mt=8"]:
        assert mirror.rewrite(same) == same


def test_where_a_file_is_served():
    assert mirror.address("index.html") == f"{NEW}/"
    assert mirror.address("es/a-page/index.html") == f"{NEW}/es/a-page/"
    assert mirror.address("support.html") == f"{NEW}/support.html"


def source(tmp_path):
    src = tmp_path / "src"
    pages = src / APP
    for folder in ["a-tool/test", "es/a-page", "img"]:
        (pages / folder).mkdir(parents=True)
    # one page still names the old host, one already names the new one: both are right on the site
    (pages / "index.html").write_text(page(f"{OLD}/", '<link rel="stylesheet" href="landing.css"><img src="img/hero.png">'
                                           '<a href="privacy.html">Privacy</a><a href="mailto:x@example.com">Mail</a>'))
    (pages / "a-tool" / "index.html").write_text(page(
        f"{NEW}/a-tool/", '<link rel="stylesheet" href="../style.css"><link rel="stylesheet" href="page.css">'
        '<script type="module" src="app.js"></script><a href="../">Home</a><a href="../es/a-page/#top">es</a>'))
    (pages / "es" / "a-page" / "index.html").write_text(page(
        f"{OLD}/es/a-page/", f'<meta property="og:image" content="{OLD}/icon.png"><link rel="stylesheet" href="../../style.css">'
        '<script type="module" src="../../a-tool/app.js"></script><img src="../../icon.png">'))
    (pages / "privacy.html").write_text("<title>Privacy</title><p>A link back: " f'<a href="{OLD}/">home</a></p>')
    (pages / "support.html").write_text(page(None, '<a href="./">Home</a>'))
    (pages / "a-tool" / "app.js").write_text("import * as M from './menu.js';\nconst a = `${x}/y.png`;\n")
    (pages / "a-tool" / "menu.js").write_text("export const M = 1;")
    (pages / "a-tool" / "page.css").write_text(".a { background: url('../img/hero.png') } .b { background: url(data:image/png;base64,AA) }")
    (pages / "a-tool" / "test" / "page.test.mjs").write_text("// a test, not a page")
    (pages / "style.css").write_text("body { color: black }")
    (pages / "landing.css").write_text("body { color: black }")
    (pages / "icon.png").write_bytes(b"\x89PNG\r\n")
    (pages / "img" / "hero.png").write_bytes(b"\x89PNG\r\n")
    (src / "0123456789abcdef0123456789abcdef.txt").write_text("0123456789abcdef0123456789abcdef\n")
    (src / "notes.txt").write_text("not a key")
    (src / "google0123456789abcdef.html").write_text("google-site-verification: google0123456789abcdef.html")
    (src / "sitemap.xml").write_text(
        "<urlset>\n  <url><loc>https://juicypasta.github.io/</loc><lastmod>2026-11-27</lastmod></url>\n"
        "  <url><loc>https://juicypasta.github.io/latecup/</loc></url>\n"
        f"  <url><loc>{OLD}/</loc><lastmod>2026-12-01</lastmod></url>\n"
        f"  <url><loc>{NEW}/a-tool/</loc><lastmod>2026-12-02</lastmod></url>\n"
        f"  <url><loc>{OLD}/es/a-page/</loc></url>\n"
        f"  <url><loc>{OLD}/privacy.html</loc></url>\n"
        f"  <url><loc>{OLD}/support.html</loc></url>\n</urlset>\n")
    return src


def test_a_folder_is_copied_with_its_sitemap(tmp_path):
    src, out = source(tmp_path), tmp_path / "out"
    files, changed, n, without = mirror.mirror(src, out)
    assert (files, changed, n) == (12, 2, 4)
    assert without == ["privacy.html", "support.html"]
    assert (out / "index.html").read_text().startswith(f'<link rel="canonical" href="{NEW}/">')
    assert f'href="{NEW}/a-tool/"' in (out / "a-tool" / "index.html").read_text()
    spanish = (out / "es" / "a-page" / "index.html").read_text()
    assert f'href="{NEW}/es/a-page/"' in spanish and f'content="{NEW}/icon.png"' in spanish
    assert (out / "icon.png").read_bytes() == b"\x89PNG\r\n"
    assert not (out / "a-tool" / "test").exists()
    sm = (out / "sitemap.xml").read_text()
    assert f"<loc>{NEW}/</loc><lastmod>2026-12-01</lastmod>" in sm
    assert f"<loc>{NEW}/a-tool/</loc><lastmod>2026-12-02</lastmod>" in sm
    assert f"<loc>{NEW}/support.html</loc>" in sm
    assert "latecup" not in sm and "juicypasta" not in sm and "privacy" not in sm
    assert f"Sitemap: {NEW}/sitemap.xml" in (out / "robots.txt").read_text()
    assert (out / "0123456789abcdef0123456789abcdef.txt").read_text().strip() == "0123456789abcdef0123456789abcdef"
    assert (out / "google0123456789abcdef.html").is_file()
    assert not (out / "notes.txt").exists()
    assert (out / "CNAME").read_text() == f"{mirror.HOST}\n"
    assert (out / ".nojekyll").exists()


def test_privacy_is_copied_untouched(tmp_path):
    src, out = source(tmp_path), tmp_path / "out"
    mirror.mirror(src, out)
    assert (out / "privacy.html").read_text() == (src / APP / "privacy.html").read_text()


def test_privacy_may_name_the_old_host_but_not_the_new(tmp_path):
    src, out = source(tmp_path), tmp_path / "out"
    (src / APP / "privacy.html").write_text(page(f"{OLD}/privacy.html"))
    assert "privacy.html" not in mirror.mirror(src, out)[3]
    (src / APP / "privacy.html").write_text(page(f"{NEW}/privacy.html"))
    with pytest.raises(SystemExit):
        mirror.mirror(src, out)
    assert not out.exists()


def test_a_sitemap_that_already_names_the_new_host(tmp_path):
    xml, n = mirror.sitemap(
        f"<urlset><url><loc>{NEW}/a-tool/</loc></url>"
        f"<url><loc>{OLD}/a-tool/</loc></url><url><loc>{NEW}/privacy.html</loc></url></urlset>")
    assert n == 1 and xml.count(f"<loc>{NEW}/a-tool/</loc>") == 1


@pytest.mark.parametrize("wrong", [
    page(f"{NEW}/es/a-page/"),                          # another page's address
    page("https://juicypasta.github.io/latecup/"),       # another site's
    page(f"{NEW}/a-tool/") * 2,                          # two of them
    '<link rel="canonical">',                            # no address at all
])
def test_a_page_with_a_wrong_canonical_stops_the_run(tmp_path, wrong):
    src, out = source(tmp_path), tmp_path / "out"
    (src / APP / "a-tool" / "index.html").write_text(wrong)
    with pytest.raises(SystemExit) as stop:
        mirror.mirror(src, out)
    assert "a-tool/index.html" in str(stop.value)
    assert not out.exists()


@pytest.mark.parametrize("ref", [
    '<link rel="stylesheet" href="../../site.css">',    # a stylesheet above the app's folder
    '<img src="../../../img/hero.png">',                 # above the site
    '<img src="/nothing-here.png">',                     # the site's root
    '<script type="module" src="../../a-tool/gone.js"></script>',
    '<a href="../../no-such-page/">x</a>',
])
def test_a_page_that_would_break_here_stops_the_run(tmp_path, ref):
    src, out = source(tmp_path), tmp_path / "out"
    (src / APP / "es" / "a-page" / "index.html").write_text(page(f"{OLD}/es/a-page/", ref))
    with pytest.raises(SystemExit) as stop:
        mirror.mirror(src, out)
    assert "es/a-page/index.html" in str(stop.value)
    assert not out.exists()


def test_a_broken_import_or_url_stops_the_run(tmp_path):
    src, out = source(tmp_path), tmp_path / "out"
    (src / APP / "a-tool" / "app.js").write_text("import { x } from '../../shared/x.js';")
    with pytest.raises(SystemExit) as stop:
        mirror.mirror(src, out)
    assert "a-tool/app.js" in str(stop.value)
    (src / APP / "a-tool" / "app.js").write_text("")
    (src / APP / "a-tool" / "page.css").write_text("@import '../../landing.css';")
    with pytest.raises(SystemExit) as stop:
        mirror.mirror(src, out)
    assert "a-tool/page.css" in str(stop.value)


def test_nothing_is_written_when_the_pages_are_not_there(tmp_path):
    (tmp_path / "src").mkdir()
    with pytest.raises(SystemExit) as stop:
        mirror.mirror(tmp_path / "src", tmp_path / "out")
    assert "nothing is written" in str(stop.value)
    assert not (tmp_path / "out").exists()
