"""Home's looks (homelooks.py): the data the looks draw, the dock that switches them, the scripts served, and
the pick remembered. Temporary folders only; the scripts themselves run in a browser, not here."""
import http.client
import json
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from urllib.parse import urlencode

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))

import homelooks  # noqa: E402
import webui  # noqa: E402

PROPOSAL = """# Throwaway test idea
Status: PROPOSED
Origin: test
Inbox line: "test idea"
Priority:
Cost estimate: about 1 window

## Your notes

## What it is
A test.
"""
SRC = HERE.parent / "web" / "src" / "home"


def data_of(page: str) -> dict:
    found = re.search(r'<script type="application/json" class="hl-data">(.*?)</script>', page, re.S)
    assert found, "no Home data on the page"
    return json.loads(found.group(1))


class LookTests(unittest.TestCase):
    def test_places_in_the_loop(self):
        self.assertEqual(homelooks.need_stage("bad"), "problem")
        self.assertEqual(homelooks.need_stage("ok"), "take")
        self.assertEqual(homelooks.need_stage("warn"), "decide")
        self.assertEqual(homelooks.need_stage(""), "decide")
        self.assertEqual(homelooks.task_stage("propose"), "write")
        self.assertEqual(homelooks.task_stage("revise"), "write")
        self.assertEqual(homelooks.task_stage("execute"), "build")
        self.assertEqual(homelooks.task_stage("audit"), "build")

    def test_the_pick_and_its_default(self):
        self.assertEqual(homelooks.look_of({}), "loop")               # the user's pick of 12-14
        self.assertEqual(homelooks.look_of({"home_look": "tonight"}), "tonight")
        for old in ("cards", "letter", "nonsense"):                    # looks that went: the default
            self.assertEqual(homelooks.look_of({"home_look": old}), "loop", old)
        self.assertEqual(list(homelooks.LOOKS), ["loop", "tonight"])

    def test_the_dock(self):
        dock = homelooks.dock("tonight", '<input type="hidden" name="key" value="home_look">')
        self.assertEqual(re.findall(r'data-home-look="([a-z]+)"', dock), ["loop", "tonight"])
        self.assertIn('value="tonight" data-home-look="tonight" class="on" aria-pressed="true"', dock)
        self.assertNotIn("Cards", dock)
        self.assertIn('action="/settings"', dock)

    def test_only_its_own_scripts_are_served(self):
        self.assertIsNotNone(homelooks.script_file("home.js"))
        for name in ("../webui.py", "home.css", "Home.js", "x/home.js", "missing.js", "", ".js"):
            self.assertIsNone(homelooks.script_file(name), name)

    def test_every_source_is_compiled(self):
        """runner\\web\\src\\home\\*.ts compiled to static\\home\\*.js (npm run build), each import there too."""
        sources = sorted(p.stem for p in SRC.glob("*.ts"))
        self.assertIn("home", sources)
        for stem in sources:
            js = homelooks.STATIC / f"{stem}.js"
            self.assertTrue(js.is_file(), f"{stem}.ts isn't compiled: run npm run build in runner\\web")
            for imp in re.findall(r'from "\./([^"]+)"', js.read_text(encoding="utf-8")):
                self.assertIsNotNone(homelooks.script_file(imp), f"{js.name} imports {imp}")
        for js in homelooks.STATIC.glob("*.js"):
            self.assertIn(js.stem, sources, f"{js.name} has no source")
        self.assertEqual(set(sources), {"common", "home", *homelooks.LOOKS})     # one source per look

    def test_tonight_has_its_day_sky(self):
        """The day hours get their own sky (the app's night hours turned around, no real sun times), and
        the clouds stand still for those who ask for less motion."""
        src = (SRC / "tonight.ts").read_text(encoding="utf-8")
        for part in ("function days(", 'class="dy"', 'class="dawn"', 'class="dusk"', 'class="cl"', "sun low", "moon("):
            self.assertIn(part, src)
        self.assertNotIn("fetch(", src)
        css = homelooks.css()
        self.assertIn(":root.day{--tn-day", css)
        self.assertRegex(css, r"prefers-reduced-motion:reduce\)\{\.tn-sky \.cl\{animation:none")
        self.assertNotIn(".lt", css)                                     # Letter is gone

    def test_the_page_falls_back_to_the_cards(self):
        body = homelooks.page("tonight", "<form></form>", '<div data-live="home">cards</div>', "<form>idea</form>")
        self.assertTrue(body.startswith('<div class="hl" data-look="tonight">'))
        self.assertIn("<noscript><style>", body)          # without the script, the cards show
        self.assertIn('<div class="hl-compose"><form>idea</form></div>', body)
        self.assertIn('data-look="loop"', homelooks.page("cards", "", "", ""))
        self.assertIn(".hl .hl-classic{display:none}", homelooks.css())   # with it, only when a look fails


class HomeHttpTests(unittest.TestCase):
    """A real server on a free port, serving a temporary project folder."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        (root / "ideas" / "proposals").mkdir(parents=True)
        (root / "ideas" / "inbox.md").write_text("# Inbox\n\n## Your ideas\n\n- A plant reminder\n", encoding="utf-8")
        (root / "ideas" / "proposals" / "throwaway-test-idea.md").write_text(PROPOSAL, encoding="utf-8")
        (root / "state").mkdir()
        now = time.time()
        (root / "state" / "usage.json").write_text(json.dumps({
            "five_hour": {"util": 40.0, "resets_at": now + 3600}, "seven_day": {"util": 20.0, "resets_at": now + 86400},
            "at": now, "source": "test"}), encoding="utf-8")
        (root / "state" / "runs.json").write_text(json.dumps([
            {"kind": "execute", "title": "Tide Clock: tides: step 02", "ok": False, "started": now - 7200, "ended": now - 6000},
        ]), encoding="utf-8")
        self.root = root
        self.site = webui.Site(root, problems=lambda st, runs: ["**Alert:** test alert"], activity=lambda: None,
                               launch=lambda args: None)
        self.server = webui.Server(self.site, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.01}, daemon=True).start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.tmp.cleanup()

    def request(self, method, path, form=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        body = urlencode(form) if form is not None else None
        hdrs = {"Content-Type": "application/x-www-form-urlencoded",
                "Origin": f"http://127.0.0.1:{self.port}"} if body is not None else {}
        conn.request(method, path, body=body, headers=hdrs)
        r = conn.getresponse()
        out = (r.status, r.getheader("Location"), r.getheader("Content-Type"), r.getheader("Content-Security-Policy"),
               r.read().decode("utf-8"))
        conn.close()
        return out

    def test_home_carries_its_data_and_its_cards(self):
        page = self.request("GET", "/")[4]
        self.assertIn('<div class="hl" data-look="loop">', page)
        self.assertIn('<script type="module" src="/static/home/home.js"></script>', page)
        for card in ("Needs you", "Next up", "Recently", "A new idea", 'action="/ideas"'):
            self.assertIn(card, page)                       # the cards are all there, whatever the look
        d = data_of(page)
        self.assertEqual([n["stage"] for n in d["needs"]], ["problem", "decide"])
        self.assertIn("test alert", d["needs"][0]["html"])
        self.assertEqual(d["tasks"][0]["kind"], "propose")
        self.assertEqual(d["tasks"][0]["stage"], "write")
        self.assertIn('action="/run"', d["run"])           # "Do it now", as the cards have it
        self.assertIn(self.site.token, d["run"])
        self.assertEqual(d["recent"][0]["title"], "Tide Clock · step 02")
        self.assertFalse(d["recent"][0]["ok"])
        self.assertEqual(d["window"]["util"], 40.0)
        self.assertLess(d["window"]["zoneStart"], d["window"]["zoneEnd"])
        self.assertLess(d["window"]["zoneEnd"], d["window"]["reset"])
        self.assertEqual(d["week"]["used"], 20.0)
        self.assertFalse(d["paused"])
        self.assertIsNone(d["running"])
        self.assertEqual(len(d["night"]), 2)
        self.assertIn("hl-data", self.request("GET", "/live/home?here=/")[4])    # renewed with the live part
        self.assertNotIn('class="hl"', self.request("GET", "/ideas")[4])         # only Home loads the script

    def test_the_scripts_are_served(self):
        status, _, ctype, csp, body = self.request("GET", "/static/home/home.js")
        self.assertEqual(status, 200)
        self.assertTrue(ctype.startswith("text/javascript"))
        self.assertIn("script-src 'self'", csp)
        self.assertIn("import", body)
        self.assertEqual(self.request("GET", "/static/home/..%2Fwebui.py")[0], 404)
        self.assertEqual(self.request("GET", "/static/home/missing.js")[0], 404)

    def test_the_pick_is_remembered(self):
        form = {"t": self.site.token, "key": "home_look", "value": "tonight", "back": "/"}
        status, location = self.request("POST", "/settings", form)[:2]
        self.assertEqual((status, location), (303, "/"))
        self.assertEqual(json.loads((self.root / "state" / "settings.json").read_text(encoding="utf-8"))["home_look"],
                         "tonight")
        page = self.request("GET", "/")[4]
        self.assertIn('<div class="hl" data-look="tonight">', page)
        self.assertIn('data-home-look="tonight" class="on" aria-pressed="true"', page)
        for gone in ("nonsense", "cards", "letter"):
            self.assertEqual(self.request("POST", "/settings", {**form, "value": gone})[0], 404, gone)
        self.assertIn("err=stale", self.request("POST", "/settings", {**form, "t": "old"})[1])
        self.assertEqual(json.loads((self.root / "state" / "settings.json").read_text(encoding="utf-8"))["home_look"],
                         "tonight")

    def test_an_old_pick_shows_the_default(self):
        (self.root / "state" / "settings.json").write_text(json.dumps({"home_look": "letter"}), encoding="utf-8")
        page = self.request("GET", "/")[4]
        self.assertIn('<div class="hl" data-look="loop">', page)
        self.assertIn('data-home-look="loop" class="on" aria-pressed="true"', page)
        self.assertNotIn('data-home-look="letter"', page)


if __name__ == "__main__":
    unittest.main()
