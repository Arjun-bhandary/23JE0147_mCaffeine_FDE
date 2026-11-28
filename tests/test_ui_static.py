"""The web pages: served from static/ only, with the security headers, and written so the rules hold:
no inline scripts or styles (the CSP forbids them), no innerHTML, no float maths on money."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import CONTENT_SECURITY_POLICY, app

STATIC = Path(__file__).resolve().parent.parent / "static"
PAGES = sorted(p.name for p in STATIC.glob("*.html"))
APP_JS = (STATIC / "app.js").read_text()
# The code without its comments (the header comment itself names the forbidden calls).
APP_JS_CODE = re.sub(r"(?m)//.*$", "", re.sub(r"/\*.*?\*/", "", APP_JS, flags=re.S))
client = TestClient(app)


def test_the_csp_is_what_was_agreed():
    assert CONTENT_SECURITY_POLICY == "default-src 'self'; frame-ancestors 'none'"


@pytest.mark.parametrize("path", ["/", "/login.html", "/upload.html", "/po.html", "/app.js", "/style.css"])
def test_pages_and_assets_are_served_with_security_headers(path):
    r = client.get(path)
    assert r.status_code == 200
    assert r.headers["content-security-policy"] == CONTENT_SECURITY_POLICY
    assert r.headers["x-content-type-options"] == "nosniff"


@pytest.mark.parametrize("path", ["/api/me", "/api/no-such-thing", "/no-such-page"])
def test_error_responses_carry_the_headers_too(path, users):
    assert client.get(path).headers["content-security-policy"] == CONTENT_SECURITY_POLICY


def test_only_the_static_folder_is_served():
    for path in ["/../app/main.py", "/app/main.py", "/.env", "/%2e%2e/app/config.py", "/db/schema.sql"]:
        r = client.get(path)
        assert r.status_code == 404, path
        assert "SESSION_SECRET" not in r.text and "CREATE TABLE" not in r.text


@pytest.mark.parametrize("page", PAGES)
def test_html_has_no_inline_script_style_or_handlers(page):
    html = (STATIC / page).read_text()
    assert not re.search(r"<script(?![^>]*\bsrc=)", html, re.I), "inline <script>"
    assert not re.search(r"<script[^>]*>(?!\s*</script>)", html, re.I), "code inside a <script> tag"
    assert not re.search(r"<style\b", html, re.I), "<style> block"
    assert not re.search(r"\sstyle\s*=", html, re.I), "style= attribute"
    assert not re.search(r"\son[a-z]+\s*=", html, re.I), "on...= handler attribute"
    assert "javascript:" not in html.lower()


@pytest.mark.parametrize("forbidden", ["innerHTML", "outerHTML", "insertAdjacentHTML", "document.write",
                                       "eval(", "new Function", "parseFloat", "Number(", ".toFixed("])
def test_app_js_never_parses_html_or_does_float_maths(forbidden):
    assert forbidden not in APP_JS_CODE


# --- The JavaScript itself, run in Node (skipped if Node isn't installed) --------------------------

NODE = shutil.which("node")
needs_node = pytest.mark.skipif(NODE is None, reason="node is not installed")

HARNESS = """
const vm = require("vm"), fs = require("fs");
const context = vm.createContext({});
vm.runInContext(fs.readFileSync(process.argv[1], "utf8"), context);
const results = vm.runInContext(process.argv[2], context);
console.log(JSON.stringify(results));
"""


def run_js(expression: str):
    out = subprocess.run([NODE, "-e", HARNESS, str(STATIC / "app.js"), expression],
                         capture_output=True, text=True, check=True).stdout
    return json.loads(out)


@needs_node
def test_app_js_has_no_syntax_errors():
    subprocess.run([NODE, "--check", str(STATIC / "app.js")], check=True)


@needs_node
def test_money_dates_and_times_are_formatted_from_the_text():
    assert run_js("""[
        formatMoney("254200.00"), formatMoney("124500"), formatMoney("0.355"), formatMoney("60000.00"),
        formatMoney("12345678.90"), formatMoney(null), formatQuantity("1200"), formatQuantity("100000"),
        formatQuantity("12.5"), formatDate("2026-11-05"), formatDate(null),
        formatWhen("2026-11-27T12:38:30.987088+00:00"), formatWhen("2026-11-27T18:45:00+00:00")
    ]""") == ["₹2,54,200.00", "₹1,24,500.00", "₹0.355", "₹60,000.00", "₹1,23,45,678.90", "", "1,200",
              "1,00,000", "12.5", "05-11-2026", "", "27-11-2026 18:08", "28-11-2026 00:15"]


@needs_node
@pytest.mark.parametrize("search, target", [
    ("?next=%2Fpo.html%3Fid%3D5", "/po.html?id=5"),
    ("", "/"),
    ("?next=https%3A%2F%2Fevil.example", "/"),     # another site: refused
    ("?next=%2F%2Fevil.example", "/"),             # protocol-relative: refused
    ("?next=%2F%5Cevil.example", "/"),             # "/\\evil" (browsers treat it as //evil): refused
])
def test_login_only_returns_to_pages_of_this_site(search, target):
    assert run_js(f"globalThis.URLSearchParams = class {{ constructor(s) {{ this.p = new Map("
                  f"s.replace(/^\\?/, '').split('&').filter(Boolean).map(kv => kv.split('=').map(decodeURIComponent))); }}"
                  f" get(k) {{ return this.p.has(k) ? this.p.get(k) : null; }} }};"
                  f" globalThis.location = {{ search: {json.dumps(search)} }}; safeNext()") == target


def test_every_element_id_app_js_looks_up_exists_in_a_page():
    html = " ".join((STATIC / page).read_text() for page in PAGES)
    ids_in_html = set(re.findall(r'\bid="([^"]+)"', html))
    used = (set(re.findall(r'byId\("([^"]+)"\)', APP_JS_CODE)) | set(re.findall(r'showMessage\("([^"]+)"', APP_JS_CODE))
            | set(re.findall(r'setCount\("([^"]+)"', APP_JS_CODE)))
    assert used and used <= ids_in_html, sorted(used - ids_in_html)


def test_the_po_form_has_a_field_for_every_header_name_the_checks_use():
    po_html = (STATIC / "po.html").read_text()
    fields = set(re.findall(r'data-field="([^"]+)"', po_html))
    assert {"po_number", "po_date", "vendor_name", "document_total", "reason"} <= fields


@needs_node
def test_file_sizes_are_shown_without_float_formatting():
    assert run_js("[formatBytes(300), formatBytes(48213), formatBytes(2411724), formatBytes(5 * 1024 * 1024)]") == \
        ["1 KB", "47 KB", "2.3 MB", "5.0 MB"]


def test_upload_page_has_a_drop_zone_around_a_real_file_input():
    html = (STATIC / "upload.html").read_text()
    zone = re.search(r'<label id="drop-zone"[^>]*for="file"[^>]*>(.*?)</label>', html, re.S)
    assert zone and 'type="file"' in zone.group(1) and 'id="file-info"' in zone.group(1)
    assert "up to 5 MB" in zone.group(1)


def test_favicon_is_served_and_every_page_links_it():
    r = client.get("/favicon.svg")
    assert r.status_code == 200 and r.headers["content-type"].startswith("image/svg+xml")
    assert "<script" not in r.text and "style=" not in r.text
    for page in PAGES:
        assert '<link rel="icon" href="/favicon.svg"' in (STATIC / page).read_text(), page


def test_po_page_totals_and_history_containers_exist():
    html = (STATIC / "po.html").read_text()
    assert 'id="totals" class="totals-box"' in html and '<ol id="history" class="timeline">' in html
