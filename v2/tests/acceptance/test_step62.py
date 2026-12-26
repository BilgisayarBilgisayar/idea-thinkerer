"""Acceptance tests of step 62 (S2 brief, recipe 1.4): the server.

Written by the planner with the brief (RECIPE 6.2); the builder doesn't change this file (RECIPE 6.3).
Every request goes to a real server on a free port of 127.0.0.1, with a made-up data folder.
"""
import support  # noqa: F401

import contextlib
import http.client
import io
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

if not (support.CODE / "steps" / "62-report.md").exists():
    raise unittest.SkipTest("step 62 isn't built yet (no v2\\steps\\62-report.md)")

from thinkerer.context import Context  # noqa: E402
from thinkerer.store import ideas  # noqa: E402
from thinkerer.web import routes, server, site  # noqa: E402

LINE = "Plant reminder: waters the plants"
GONE = "A film list"                                 # an idea that became the app Films
MARKED = "Dark mode (project `Piano`)"
PNG = b"\x89PNG\r\n\x1a\nnot really a picture"
TOKEN = "t" * 32
V1_UI = support.REPO / "runner" / "webui.py"


def write(path: Path, data="x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode("utf-8"))


def make_root(root: Path) -> None:
    """A data folder with two apps, the idea thinkerer itself, an idea, an approved idea, and files that may and may not go out."""
    write(root / "projects.toml", "[projects.Piano]\npath = 'C:\\nowhere\\Piano'\n")
    for name, kind in (("Piano", "your_folder"), ("Films", "built_here"), ("_claude", "itself")):
        write(root / "projects" / name / "app.json", json.dumps({"name": name, "title": f"{name} title", "kind": kind,
                                                                 "from": ["a-film-list"] if name == "Films" else []}))
    write(root / "ideas" / "inbox.md", f"# Inbox\n\n## Your ideas\n- {LINE}\n- {GONE}\n- {MARKED}\n")
    write(root / "ideas" / "inbox.json", json.dumps({GONE: {"proposal": "a-film-list.md", "at": 1.0, "app": "Films"},
                                                     MARKED: {"proposal": "dark-mode.md", "at": 1.0, "app": "Piano"}}))
    write(root / "ideas" / "proposals" / "plant-reminder.md", "# Plant reminder\nStatus: PROPOSED\n\n## What it is\nx\n")
    write(root / "ideas" / "proposals" / "_template.md", "# Template\nStatus: PROPOSED\n\n## What it is\nx\n")
    write(root / "projects" / "Films" / "proposals" / "a-film-list.md", "# A film list\nStatus: APPROVED\n\n## What it is\nx\n")
    piano = root / "projects" / "Piano"
    write(piano / "work" / "20261201-tuner" / "item.json", json.dumps({"id": "20261201-tuner", "app": "Piano", "title": "Tuner"}))
    write(piano / "work" / "20261201-tuner" / "PROGRESS.md", "State: ACTIVE\n- [ ] 01 One\n")
    write(piano / "attachments" / "photo.png", PNG)
    write(piano / "attachments" / "two words é.jpg", PNG)
    write(piano / "attachments" / "two words é.txt", "hello é")
    write(piano / "attachments" / "page.html", "<script>alert(1)</script>")
    write(piano / "attachments" / "drawing.svg", "<svg onload='alert(1)'/>")
    write(piano / "attachments" / "old code" / "main.py", "print(1)")
    write(piano / "work" / "20261201-tuner" / "attachments" / "notes.txt", "hello")
    write(piano / "work" / "20261201-tuner" / "design" / "1-home.png", PNG)
    write(piano / "work" / "20261201-tuner" / "design" / "1-home.html", "<script>alert(1)</script>")
    write(piano / "looks" / "l1" / "a.png", PNG)
    write(piano / "looks" / "l1" / "a.html", "<script>alert(1)</script>")
    write(piano / "looks" / "l1" / "a.jpg", PNG)
    write(piano / "MANUAL.html", "<h1>Piano's manual</h1>")
    write(piano / "MAP.md", "# Map: Piano\n")
    write(piano / "timeline.jsonl", "{}\n")
    write(root / "projects" / "_claude" / "MANUAL.html", "<h1>The idea thinkerer</h1>")
    key = ideas.idea_key(LINE)
    write(root / "ideas" / "attachments" / key / "sketch.png", PNG)
    write(root / "ideas" / "attachments" / key / "notes.txt", "idea notes")
    write(root / "ideas" / "attachments" / ideas.idea_key(GONE) / "old.png", PNG)
    write(root / "ideas" / "wishes" / key / "q1.png", PNG)
    write(root / "ideas" / "wishes" / key / "q1.html", "<script>alert(1)</script>")
    write(root / "ideas" / "wishes" / f"{key}.json", "{}")
    write(root / "ideas" / "about-me.md", "private words")
    write(root / "state" / "settings.json", json.dumps({"appearance": "day"}))
    write(root / "logs" / "x.log", "log")


class Reply:
    def __init__(self, r: http.client.HTTPResponse) -> None:
        self.status, self.headers, self.body = r.status, r.headers, r.read()

    @property
    def text(self) -> str:
        return self.body.decode("utf-8")

    @property
    def json(self):
        return json.loads(self.body)


class Web(unittest.TestCase):
    """One server for a class, its pages and actions made up by the test."""

    @classmethod
    def setUpClass(cls):
        cls._root = support.temp_root()
        cls.root = cls._root.__enter__()
        cls.addClassCleanup(cls._root.__exit__, None, None, None)
        cls.data, cls.static = cls.root / "data", cls.root / "static"
        make_root(cls.data)
        write(cls.static / "main.js", "export {};\n")
        write(cls.static / "map" / "stage.js", "export {};\n")
        write(cls.static / "base.css", "body{}\n")
        write(cls.static / "notes.txt", "x")
        cls.calls: list = []
        cls.version = "1"
        cls.site = site.Site(views={"home": cls.home, "app": cls.app, "idea": cls.idea},
                             actions={"note": cls.note, "crash": cls.crash, "move": cls.move, "away": cls.away},
                             attach={"app": cls.upload}, live=lambda ctx: cls.version, side=lambda ctx, query: {"apps": 2})
        cls.server = server.make_server(lambda: Context.load(str(cls.data), env={}), port=0, site=cls.site, token=TOKEN,
                                        static=cls.static)
        cls.port = cls.server.server_address[1]
        cls.origin = f"http://127.0.0.1:{cls.port}"
        thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(cls.server.server_close)
        cls.addClassCleanup(cls.server.shutdown)

    def setUp(self):
        self.calls.clear()

    # the made-up pages and actions
    @classmethod
    def home(cls, ctx, query):
        if query.get("fail"):
            raise RuntimeError("the home page broke")
        return {"hello": "<b>&", "query": dict(query)}

    @classmethod
    def app(cls, ctx, query):
        return {"name": query["name"], "tab": query.get("tab", "")}

    @classmethod
    def idea(cls, ctx, query):
        return {"key": query["key"]}

    @classmethod
    def note(cls, ctx, target, fields):
        cls.calls.append((target, dict(fields)))
        site.same(fields.get("h"), "the text as it is now\n")
        return site.Done("Saved.")

    @classmethod
    def crash(cls, ctx, target, fields):
        raise RuntimeError("the action broke")

    @classmethod
    def move(cls, ctx, target, fields):
        return site.Done("Approved.", go=str(fields["to"]))

    @classmethod
    def away(cls, ctx, target, fields):
        raise site.Refused(409, "A run is going on this app.", why="busy")

    @classmethod
    def upload(cls, ctx, target, upload):
        cls.calls.append((target, upload))
        return site.Done(f"{len(upload.files)} added.")

    # requests
    def ask(self, method: str, path: str, body: bytes | None = None, **headers: str | None) -> Reply:
        """One request. `headers` use _ for -; a header given as None is left out."""
        sent: dict[str, str | None] = {"Host": f"127.0.0.1:{self.port}"}
        if method == "POST":
            sent |= {"Origin": self.origin, "X-Token": TOKEN, "Content-Length": str(len(body or b""))}
        sent |= {k.replace("_", "-"): v for k, v in headers.items()}
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        with contextlib.closing(c):
            c.putrequest(method, path, skip_host=True, skip_accept_encoding=True)
            for k, v in sent.items():
                if v is not None:
                    c.putheader(k, v)
            c.endheaders(body)
            return Reply(c.getresponse())

    def get(self, path: str, **headers) -> Reply:
        return self.ask("GET", path, **headers)

    def act(self, action="note", target="Piano", fields=None, at="/app/Piano", **headers) -> Reply:
        body = {"action": action, "target": target, "fields": fields if fields is not None else {}, "at": at}
        return self.ask("POST", "/api/act", json.dumps(body).encode(), **{"Content_Type": "application/json", **headers})


NOW_HASH = {"h": site.text_hash("the text as it is now\n")}


class Pages(Web):
    def test_the_shell(self):
        """U025: each page answers the same small shell; an unknown page, app or idea is a 404 page without the app's script."""
        key = ideas.idea_key(LINE)
        for path in ("/", "/ideas", "/apps", "/settings", "/activity", "/app/Piano", "/app/Piano?tab=map&in=a&part=b",
                     "/app/_claude", f"/idea/{key}", "/idea/plant-reminder"):
            with self.subTest(path=path):
                r = self.get(path)
                self.assertEqual((r.status, r.headers["Content-Type"]), (200, "text/html; charset=utf-8"))
                self.assertIn('<script type="module" src="/static/main.js"></script>', r.text)
                self.assertIn(f'<meta name="token" content="{TOKEN}">', r.text)
                self.assertEqual(len(re.findall(r"<script", r.text)), 1)          # nothing inline
                self.assertNotIn("http-equiv", r.text)
                self.assertNotRegex(r.text, r"\s(style|on\w+)=")
                self.assertRegex(r.text, r'<html lang="en" class="day"')          # settings.json: appearance = day
        for path in ("/nope", "/ideas/", "//", "/app/", "/app/Nobody", "/app/piano", "/app/Piano/x", "/idea/idea-0000000000",
                     "/idea/nope", "/idea/..%2f..%2fabout-me", "/idea/_template", "/app/..", "/app/%2e%2e", "/file/ideas/about-me.md",
                     "/raw/ideas/about-me.md", "/app/%zz", "/api/nope"):
            with self.subTest(path=path):
                r = self.get(path)
                self.assertEqual(r.status, 404)
                self.assertNotIn("private words", r.text)
                self.assertNotIn("<script", r.text)
                self.assertNotIn(TOKEN, r.text)

    def test_views(self):
        """E07, S043: a page's data comes as JSON, with the side panel's, the live version, the theme and the token; one that isn't
        built yet, or whose app or idea isn't there, is a 404 with words."""
        r = self.get("/api/view/home?a=1&a=2&b=")
        self.assertEqual((r.status, r.headers["Content-Type"]), (200, "application/json; charset=utf-8"))
        self.assertEqual(r.json["view"], {"hello": "<b>&", "query": {"a": "1", "b": ""}})
        self.assertEqual({k: r.json[k] for k in ("page", "side", "theme", "token")},
                         {"page": "home", "side": {"apps": 2}, "theme": "day", "token": TOKEN})
        self.assertEqual(r.json["live"], self.get("/api/live").json["live"])
        self.assertEqual(self.get("/api/view/app?name=Piano&tab=map").json["view"], {"name": "Piano", "tab": "map"})
        for path in ("/api/view/settings", "/api/view/nope", "/api/view/app?name=Nobody", "/api/view/app", "/api/view/idea?key=nope",
                     "/api/view/idea?key=_template", "/api/view/idea?key=..%2Fabout-me", "/api/view/app?name=..", "/api/view/"):
            with self.subTest(path=path):
                r = self.get(path)
                self.assertEqual(r.status, 404)
                self.assertTrue(r.json["error"])
                self.assertEqual(set(r.json), {"error", "why"})

    def test_an_approved_idea_sends_you_to_its_app(self):
        """U025, S054: the idea's page and its data both lead to the app's page once the idea is an app."""
        for name in (ideas.idea_key(GONE), "a-film-list"):
            self.assertEqual((self.get(f"/idea/{name}").status, self.get(f"/idea/{name}").headers["Location"]), (303, "/app/Films"))
            r = self.get(f"/api/view/idea?key={name}")
            self.assertEqual((r.status, r.json["go"]), (200, "/app/Films"))
            self.assertIsNone(r.json["view"])

    def test_v1s_addresses(self):
        """SPEC 8.1: v1's three addresses lead to their new place, and nowhere else."""
        for old, new in (("/project/Piano", "/app/Piano"), ("/project/Piano?tab=conversation", "/app/Piano"),
                         ("/project/Piano?tab=map&in=a&part=b%26c&done=x&err=y", "/app/Piano?tab=map&in=a&part=b%26c"),
                         ("/project/Piano?tab=requests", "/app/Piano?tab=about"), ("/project/Piano?tab=audits", "/app/Piano?tab=about"),
                         ("/project/Piano?tab=progress", "/app/Piano?tab=work"), ("/project/Piano?tab=guide", "/app/Piano?tab=work"),
                         ("/project/Piano?tab=//evil.example", "/app/Piano"),
                         ("/work/20261201-tuner", "/app/Piano?tab=work"), ("/idea/20261201-tuner", "/app/Piano?tab=work"),
                         ("/idea/20261201-tuner?tab=map&in=a", "/app/Piano?tab=map&in=a"),
                         ("/work/plant-reminder", "/idea/plant-reminder"), ("/work/a-film-list?done=APPROVED", "/app/Films")):
            with self.subTest(old=old):
                r = self.get(old)
                self.assertEqual((r.status, r.headers["Location"]), (303, new))
        for old in ("/project/Nobody", "/project/..", "/work/nope", "/work/requests", "/project/%2F%2Fevil.example"):
            with self.subTest(old=old):
                self.assertEqual(self.get(old).status, 404)

    def test_live(self):
        """S047, U030: the live answer is a version that changes with the pages' files and with a new server, and the theme."""
        first = self.get("/api/live").json
        self.assertEqual(set(first), {"live", "theme"})
        self.assertEqual(self.get("/api/live").json, first)
        type(self).version = "2"
        self.assertNotEqual(self.get("/api/live").json["live"], first["live"])
        type(self).version = "1"
        other = server.make_server(lambda: None, port=0, site=self.site)
        self.addCleanup(other.server_close)
        self.assertNotEqual(other.started, self.server.started)
        self.assertNotEqual(other.token, self.server.token)
        self.assertGreaterEqual(len(other.token), 32)


class Theme(unittest.TestCase):
    def test_the_theme(self):
        """U030: always day, always night, or (also for a value it doesn't know) your night hours."""
        with support.temp_root() as root:
            make_root(root)
            ctx = Context.load(str(root), env={})
            t = support.NOW
            for settings, want in (({"appearance": "day"}, "day"), ({"appearance": "night"}, "night"),
                                   ({"appearance": "auto", "night_start": support.hhmm(t - 3600), "night_end": support.hhmm(t + 3600)}, "night"),
                                   ({"night_start": support.hhmm(t + 3600), "night_end": support.hhmm(t + 7200)}, "day"),
                                   ({"appearance": ["night"], "night_start": support.hhmm(t + 3600), "night_end": support.hhmm(t + 7200)}, "day")):
                with self.subTest(settings=settings):
                    ctx.settings = settings
                    self.assertEqual(server.theme(ctx, t), want)


class Safety(Web):
    def test_headers(self):
        """S044, S046, S051: every answer carries the strict policy, nosniff, no-store and same-origin, errors and redirects too."""
        def check_headers(h, what: str) -> None:
            with self.subTest(what=what):
                policy = dict(p.strip().partition(" ")[::2] for p in h["Content-Security-Policy"].split(";"))
                self.assertEqual(policy["default-src"], "'none'")
                self.assertEqual((policy["script-src"], policy["style-src"], policy["connect-src"]), ("'self'", "'self'", "'self'"))
                self.assertEqual((policy["img-src"], policy["frame-src"], policy["form-action"]), ("'self' data:", "'self'", "'none'"))
                self.assertEqual((policy["frame-ancestors"], policy["base-uri"]), ("'none'", "'none'"))
                self.assertNotIn("unsafe", h["Content-Security-Policy"])
                self.assertNotIn("http", h["Content-Security-Policy"])
                self.assertEqual((h["Referrer-Policy"], h["X-Content-Type-Options"], h["Cache-Control"]),
                                 ("same-origin", "nosniff", "no-store"))
                self.assertEqual(h["Cross-Origin-Resource-Policy"], "same-origin")
                self.assertIsNone(h["Access-Control-Allow-Origin"])

        for path in ("/", "/nope", "/api/view/home", "/api/live", "/static/main.js", "/app/Piano/file/attachments/photo.png",
                     "/project/Piano", "/health"):
            check_headers(self.get(path).headers, path)
        check_headers(self.get("/", Host="evil.example").headers, "400 host")
        check_headers(self.act(fields=NOW_HASH, Origin="http://evil.example").headers, "403 origin")
        check_headers(self.ask("PUT", "/").headers, "405 put")
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(b"BAD REQUEST LINE\r\n\r\n")
            r = http.client.HTTPResponse(s)
            r.begin()
            r.read()
            check_headers(r.headers, "send_error")

    def test_hosts(self):
        """S044, S045: only 127.0.0.1 and localhost with this port are answered; another Host gets 400 and nothing else."""
        self.assertEqual(self.get("/", Host=f"localhost:{self.port}").status, 200)
        for host in ("evil.example", f"evil.example:{self.port}", "127.0.0.1", "127.0.0.1:1", f"127.0.0.1:{self.port}.evil.example",
                     f"127.0.0.1.evil.example:{self.port}", "", None):
            with self.subTest(host=host):
                r = self.get("/", Host=host)
                self.assertEqual(r.status, 400)
                self.assertNotIn(TOKEN, r.text)
                self.assertEqual(self.act(Host=host, fields=NOW_HASH).status, 400)
        self.assertEqual(self.calls, [])

    def test_origin_and_token(self):
        """S044, S045, S047: a post needs this page's exact Origin and token: null, none, another port or an old token is a 403 that
        says which, and nothing runs."""
        for origin in (self.origin, f"http://localhost:{self.port}"):
            self.assertEqual(self.act(fields=NOW_HASH, Origin=origin).status, 200)
        self.calls.clear()
        for origin in ("null", None, "", "http://evil.example", f"https://127.0.0.1:{self.port}", "http://127.0.0.1", "http://127.0.0.1:1",
                       f"{self.origin}.evil.example", f"{self.origin}/"):
            with self.subTest(origin=origin):
                r = self.act(fields=NOW_HASH, Origin=origin)
                self.assertEqual((r.status, r.json["why"]), (403, "origin"))
                r = self.ask("POST", "/api/attach/app/Piano", b"", Origin=origin)
                self.assertEqual((r.status, r.json["why"]), (403, "origin"))
        for token in ("x" * 32, "", None, TOKEN + "x", "é"):
            with self.subTest(token=token):
                headers = {"X_Token": token.encode("utf-8").decode("latin-1") if token else token}
                r = self.act(fields=NOW_HASH, **headers)
                self.assertEqual((r.status, r.json["why"]), (403, "token"))
                self.assertNotIn(TOKEN, r.text)
                r = self.ask("POST", "/api/attach/app/Piano", b"", **headers)
                self.assertEqual((r.status, r.json["why"]), (403, "token"))
        self.assertEqual(self.calls, [])

    def test_a_bad_post(self):
        """S048, S053: not JSON, not an object, too long, an unknown action or address: refused with a code, and nothing runs."""
        good = json.dumps({"action": "note", "target": "", "fields": {}}).encode()
        for body, headers, want in ((good, {"Content_Type": "text/plain"}, (415, "bad")), (good, {"Content_Type": None}, (415, "bad")),
                                    (b"{", {}, (400, "bad")), (b"[]", {}, (400, "bad")), (b"\xff", {}, (400, "bad")),
                                    (b"[" * 100_000, {}, (400, "bad")), (b'{"action": 1}', {}, (400, "bad")),
                                    (b'{"action": "note", "fields": []}', {}, (400, "bad")),
                                    (b'{"action": "note", "target": 3, "fields": {}}', {}, (400, "bad")),
                                    (b'{"action": "note", "target": "", "fields": {"x": NaN}}', {}, (400, "bad")),
                                    (b'{"action": "nope", "target": "", "fields": {}}', {}, (404, "missing")),
                                    (good + b" " * 256_001, {}, (413, "too_big"))):
            with self.subTest(body=body[:40], headers=headers):
                r = self.ask("POST", "/api/act", body, **{"Content_Type": "application/json", **headers})
                self.assertEqual((r.status, r.json["why"]), want)
                self.assertTrue(r.json["error"])
        for path in ("/", "/api/view/home", "/api/live", "/pause", "/settings", "/api/attach/nope/x", "/api/attach/", "/api/attach/app",
                     "/api/attach/app/..", "/api/attach/app/%2e%2e", "/api/attach/app/a%2fb"):
            with self.subTest(path=path):
                self.assertEqual(self.ask("POST", path, good, Content_Type="application/json").status, 404)
        for method in ("PUT", "DELETE", "OPTIONS"):
            self.assertGreaterEqual(self.ask(method, "/").status, 400)
        self.assertEqual(self.calls, [])

    def test_a_post_cut_off(self):
        """S048, U002: a post whose end never came runs nothing, also when what did come could be read."""
        body, kind = upload_body(("note", None, b"half"))
        for path, sent, ctype in (("/api/act", json.dumps({"action": "note", "target": "", "fields": NOW_HASH}).encode(), "application/json"),
                                  ("/api/attach/app/Piano", body, kind)):
            for missing, runs in ((10, 0), (0, 1)):                    # and the same post whole does run
                self.calls.clear()
                with self.subTest(path=path, missing=missing), socket.create_connection(("127.0.0.1", self.port), timeout=20) as s:
                    s.sendall((f"POST {path} HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\nOrigin: {self.origin}\r\nX-Token: {TOKEN}\r\n"
                               f"Content-Type: {ctype}\r\nContent-Length: {len(sent) + missing}\r\n\r\n").encode() + sent)
                    s.shutdown(socket.SHUT_WR)
                    while s.recv(4096):
                        pass
                    self.assertEqual(len(self.calls), runs)

    def test_a_length_that_is_not_one(self):
        """S048: a post without a usable Content-Length is refused at once, not waited for."""
        for length in (None, "-1", "+2", "1_0", "many", "1e3"):
            with self.subTest(length=length):
                began = time.monotonic()
                r = self.ask("POST", "/api/act", b"{}", Content_Type="application/json", Content_Length=length)
                self.assertEqual((r.status, r.json["why"]), (411, "bad"))
                self.assertLess(time.monotonic() - began, 5)

    def raw(self, head: str, body: bytes = b"") -> bytes:
        """The answer to a request written by hand, whose client then sends nothing more but stays."""
        with socket.create_connection(("127.0.0.1", self.port), timeout=15) as s:
            s.sendall(head.replace("\n", "\r\n").encode() + b"\r\n\r\n" + body)
            got = b""
            while b"\r\n\r\n" not in got:
                piece = s.recv(4096)
                if not piece:
                    break
                got += piece
            return got

    def test_said_twice(self):
        """S045, S048: two Hosts, two lengths or a body in pieces: a request two programs could read in two ways is refused."""
        body = json.dumps({"action": "note", "target": "", "fields": NOW_HASH}).encode()
        host, own = f"Host: 127.0.0.1:{self.port}", f"Origin: {self.origin}\nX-Token: {TOKEN}\nContent-Type: application/json"
        size = f"Content-Length: {len(body)}"
        for head, status in ((f"{host}\nHost: evil.example\n{own}\n{size}", 400), (f"{host}\n{own}\n{size}\n{size}0", 411),
                             (f"{host}\n{own}\n{size}\nTransfer-Encoding: chunked", 411), (f"{host}\n{own}\nTransfer-Encoding: chunked", 411)):
            with self.subTest(head=head[-60:]):
                self.assertIn(f" {status} ".encode(), self.raw(f"POST /api/act HTTP/1.1\n{head}", body).split(b"\r\n")[0])
        self.assertEqual(self.calls, [])
        self.assertIn(b" 200 ", self.raw(f"POST /api/act HTTP/1.1\n{host}\n{own}\n{size}", body).split(b"\r\n")[0])
        self.assertEqual(len(self.calls), 1)

    def test_a_post_that_never_ends(self):
        """S048: a refused post that says it is huge and then only drips is let go after DRAIN seconds, with its answer."""
        self.assertLessEqual(server.DRAIN, 30)
        with mock.patch.object(server, "DRAIN", 0.5):
            began = time.monotonic()
            got = self.raw(f"POST /api/act HTTP/1.1\nHost: 127.0.0.1:{self.port}\nOrigin: http://evil.example\nContent-Length: 2000000000", b"x" * 5000)
            self.assertIn(b" 403 ", got.split(b"\r\n")[0])
            self.assertLess(time.monotonic() - began, 8)


class Actions(Web):
    def test_an_action(self):
        """S048, S053: an action gets its target and fields, and the answer has its notice and the page it was pressed on, drawn again."""
        r = self.act(fields={**NOW_HASH, "text": "two\nlines é", "on": True, "many": ["a", "b"]}, at="/app/Piano?tab=map")
        self.assertEqual(r.status, 200)
        self.assertEqual(self.calls, [("Piano", {**NOW_HASH, "text": "two\nlines é", "on": True, "many": ["a", "b"]})])
        self.assertEqual((r.json["notice"], r.json["page"], r.json["view"]), ("Saved.", "app", {"name": "Piano", "tab": "map"}))
        self.assertIsNone(r.json["go"])
        self.assertEqual(r.json["side"], {"apps": 2})

    def test_stale_and_refused(self):
        """S048, S056: a page opened before the text changed gets 409 with words; so does an action that refuses."""
        for h in ("0" * 12, "", None, 5, ["x"]):
            r = self.act(fields={"h": h})
            self.assertEqual((r.status, r.json["why"]), (409, "stale"))
            self.assertIn("changed", r.json["error"])
        self.assertEqual((self.act("away").status, self.act("away").json), (409, {"error": "A run is going on this app.", "why": "busy"}))

    def test_hashes(self):
        """S048: the hash is of the text with one kind of line end, so an editor's line ends are no change."""
        self.assertEqual(site.text_hash("a\r\nb\r\n"), site.text_hash("a\nb\n"))
        self.assertNotEqual(site.text_hash("a\nb\n"), site.text_hash("a\nb"))
        self.assertRegex(site.text_hash(""), r"^[0-9a-f]{12}$")

    def test_where_it_goes(self):
        """S054: an address that isn't this app's is replaced by "/", in what a page sends and in what an action answers."""
        for to, want in (("/app/Piano?tab=work", "/app/Piano?tab=work"), ("/idea/x#top", "/idea/x#top"), ("//evil.example", "/"),
                         ("https://evil.example", "/"), ("/\\evil.example", "/"), ("/app/Piano\r\nX: y", "/"), ("javascript:alert(1)", "/"),
                         ("", "/"), ("/app/a/b", "/")):
            with self.subTest(to=to):
                r = self.act("move", fields={"to": to})
                self.assertEqual((r.status, r.json["go"], r.json["notice"], r.json["view"]), (200, want, "Approved.", None))
        for at in ("//evil.example", "https://evil.example/", "", None, 5, "/nope"):
            with self.subTest(at=at):
                self.assertEqual(self.act(fields=NOW_HASH, at=at).json["page"], "home")

    def test_a_page_that_fails_after_the_action(self):
        """S048: the action was done, so the answer says so; the page's own trouble goes to the log."""
        r = self.act(fields=NOW_HASH, at="/?fail=1")
        self.assertEqual((r.status, r.json["notice"], r.json["view"]), (200, "Saved.", None))
        self.assertEqual(len(self.calls), 1)

    def test_an_error(self):
        """Z31: an error on a page or in an action is a short notice, with the details in logs\\webui-errors.log, once while it lasts."""
        log = self.data / "logs" / "webui-errors.log"
        log.unlink(missing_ok=True)
        for _ in range(3):
            r = self.get("/api/view/home?fail=secret-words")
            self.assertEqual((r.status, r.json["why"]), (500, "failed"))
            self.assertIn("webui-errors.log", r.json["error"])
            self.assertNotIn("the home page broke", r.text)
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)                                    # a page that polls doesn't fill the disk
        self.assertIn("the home page broke", lines[0])
        self.assertNotIn("secret-words", lines[0])                         # an address can hold the user's words
        self.assertEqual((self.act("crash").status, self.act("crash").json["why"]), (500, "failed"))
        lines = log.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 2)
        self.assertIn("the action broke", lines[1])


class Files(Web):
    def test_pictures(self):
        """S049, S050, S052: attached pictures, look PNGs and an idea's drawings are shown as they are."""
        key = ideas.idea_key(LINE)
        for path, kind in (("/app/Piano/file/attachments/photo.png", "image/png"),
                           ("/app/Piano/file/attachments/two%20words%20%C3%A9.jpg", "image/jpeg"),
                           ("/app/Piano/file/work/20261201-tuner/design/1-home.png", "image/png"),
                           ("/app/Piano/file/looks/l1/a.png", "image/png"),
                           (f"/idea/{key}/file/attachments/sketch.png", "image/png"),
                           (f"/idea/{key}/file/wishes/q1.png", "image/png")):
            with self.subTest(path=path):
                r = self.get(path)
                self.assertEqual((r.status, r.headers["Content-Type"], r.body), (200, kind, PNG))
                self.assertTrue(r.headers["Content-Disposition"].startswith("inline"))

    def test_downloads(self):
        """S049: any other attachment is a download, never a page; a name with spaces and letters survives."""
        key = ideas.idea_key(LINE)
        for path, name in (("/app/Piano/file/attachments/page.html", "page.html"), ("/app/Piano/file/attachments/drawing.svg", "drawing.svg"),
                           ("/app/Piano/file/attachments/two%20words%20%C3%A9.txt", "two%20words%20%C3%A9.txt"),
                           ("/app/Piano/file/attachments/old%20code/main.py", "main.py"),
                           ("/app/Piano/file/work/20261201-tuner/attachments/notes.txt", "notes.txt"),
                           (f"/idea/{key}/file/attachments/notes.txt", "notes.txt")):
            with self.subTest(path=path):
                r = self.get(path)
                self.assertEqual((r.status, r.headers["Content-Type"]), (200, "application/octet-stream"))
                self.assertEqual(r.headers["Content-Disposition"], f"attachment; filename*=UTF-8''{name}")

    def test_what_is_never_sent(self):
        """S043, S049, S050, S052, U025: a look's HTML, any other file of the data folder and every way out of it is a 404."""
        key = ideas.idea_key(LINE)
        for path in ("work/20261201-tuner/design/1-home.html", "looks/l1/a.html", "looks/l1/a.jpg", "looks/a.png", "MAP.md", "app.json",
                     "timeline.jsonl", "MANUAL.html", "work/20261201-tuner/PROGRESS.md", "work/20261201-tuner/item.json",
                     "attachments", "attachments/", "attachments/old%20code", "attachments/nope.png", "attachments/../MAP.md",
                     "attachments/%2e%2e/MAP.md", "attachments/..%2fMAP.md", "attachments/..%5cMAP.md", "attachments%2fphoto.png",
                     "attachments/%2e%2e/%2e%2e/%2e%2e/ideas/about-me.md", "attachments/photo.png::$DATA", "attachments/photo.png%00.txt",
                     "attachments/con.png", "/attachments/photo.png", "C:/Windows/win.ini", "attachments/C:%5cWindows%5cwin.ini",
                     "work/../attachments/photo.png", "work/%2e/attachments/photo.png", "", "."):
            with self.subTest(path=path):
                r = self.get(f"/app/Piano/file/{path}")
                self.assertEqual(r.status, 404)
                self.assertNotIn("private words", r.text)
        for path in (f"/idea/{key}/file/wishes/q1.html", f"/idea/{key}/file/wishes/../{key}.json", f"/idea/{key}/file/inbox.md",
                     f"/idea/{key}/file/attachments/../../about-me.md", f"/idea/{ideas.idea_key(GONE)}/file/attachments/old.png",
                     "/idea/nope/file/attachments/sketch.png",
                     "/idea/idea-0000000000/file/attachments/sketch.png", "/app/Nobody/file/attachments/photo.png",
                     "/app/../file/attachments/photo.png", "/app/Piano/file"):
            with self.subTest(path=path):
                self.assertEqual(self.get(path).status, 404)

    @unittest.skipUnless(os.name == "nt", "a junction is Windows' own")
    def test_a_link_inside_attachments(self):
        """S049: a folder link in the attachments folder leads nowhere."""
        link = self.data / "projects" / "Piano" / "attachments" / "out"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.data / "ideas")], capture_output=True)
        self.assertEqual(made.returncode, 0)
        self.addCleanup(os.rmdir, link)
        self.assertEqual(self.get("/app/Piano/file/attachments/out/about-me.md").status, 404)

    def test_static(self):
        """S046, S051: only the scripts and styles that are there, by their exact name."""
        self.assertEqual(self.get("/static/main.js").headers["Content-Type"], "text/javascript; charset=utf-8")
        self.assertEqual(self.get("/static/map/stage.js").status, 200)
        self.assertEqual(self.get("/static/base.css").headers["Content-Type"], "text/css; charset=utf-8")
        for path in ("Main.js", "main.JS", "notes.txt", "", "map", "map/", "../data/projects.toml", "%2e%2e/data/projects.toml",
                     "map/../main.js", "map//stage.js", "main.js/", "main.js%00", "main.js::$DATA", "nope.js"):
            with self.subTest(path=path):
                self.assertEqual(self.get(f"/static/{path}").status, 404)

    def test_manuals(self):
        """W021: a manual is served whole under v1's own sandbox policy; one that isn't there is a 404."""
        r = self.get("/manual/Piano")
        self.assertEqual((r.status, r.headers["Content-Type"], r.text), (200, "text/html; charset=utf-8", "<h1>Piano's manual</h1>"))
        self.assertEqual((r.headers["X-Content-Type-Options"], r.headers["Cross-Origin-Resource-Policy"]), ("nosniff", "same-origin"))
        policy = r.headers["Content-Security-Policy"]
        self.assertEqual(policy, server.MANUAL_CSP)
        self.assertIn("sandbox", policy)
        self.assertNotIn("script-src", policy)
        self.assertNotIn("allow-scripts", policy)
        self.assertNotIn("allow-same-origin", policy)
        if V1_UI.exists():
            said = re.search(r"^MANUAL_CSP = \((.*?)\)$", V1_UI.read_text(encoding="utf-8"), re.S | re.M)
            self.assertEqual(policy, "".join(re.findall(r'"([^"]*)"', said[1])))
        for path in ("/manual/thinkerer", "/manual/_claude"):
            self.assertEqual(self.get(path).text, "<h1>The idea thinkerer</h1>")
        for path in ("/manual/Films", "/manual/piano", "/manual/Nobody", "/manual/", "/manual/..", "/manual/Piano/MANUAL.html"):
            self.assertEqual(self.get(path).status, 404)


def upload_body(*parts: tuple[str, str | None, bytes], boundary: str = "----b0undary") -> tuple[bytes, str]:
    out = b""
    for name, filename, data in parts:
        file = f'; filename="{filename}"' if filename is not None else ""
        kind = "\r\nContent-Type: application/octet-stream" if filename is not None else ""
        out += f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"{file}{kind}\r\n\r\n'.encode() + data + b"\r\n"
    return out + f"--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


class Uploads(Web):
    def test_a_browser_upload(self):
        """U002: text fields and files arrive with their names and exact bytes; an empty file field is dropped."""
        raw = b"\r\n--not the end\r\n\x00\xff" + bytes(range(256))
        body, kind = upload_body(("note", None, "two\r\nlines é".encode()), ("files", "a é.png", raw), ("files", "", b""), ("files", "b.txt", b""))
        fields, files = server.parse_multipart(body, kind)
        self.assertEqual(fields, {"note": "two\r\nlines é"})
        self.assertEqual(files, [("files", "a é.png", raw), ("files", "b.txt", b"")])
        self.assertEqual(server.parse_multipart(body, "multipart/form-data"), ({}, []))
        self.assertEqual(server.parse_multipart(body, 'multipart/form-data; boundary="----b0undary"')[0], fields)
        self.assertEqual(server.parse_multipart(b"", kind), ({}, []))

    def test_the_route(self):
        """U002, S045: an upload goes to its kind's handler with its target; the answer is an action's."""
        body, kind = upload_body(("note", None, b"for the tuner"), ("files", "x.png", PNG), ("at", None, b"/app/Piano?tab=work"))
        r = self.ask("POST", "/api/attach/app/Piano/20261201-tuner", body, Content_Type=kind)
        self.assertEqual((r.status, r.json["notice"], r.json["view"]), (200, "1 added.", {"name": "Piano", "tab": "work"}))
        [(target, upload)] = self.calls
        self.assertEqual(target, "Piano/20261201-tuner")
        self.assertEqual(upload.fields["note"], "for the tuner")
        self.assertEqual([(f.field, f.name, f.data) for f in upload.files], [("files", "x.png", PNG)])
        r = self.ask("POST", "/api/attach/app/Piano", b"{}", Content_Type="application/json")
        self.assertEqual((r.status, r.json["why"]), (415, "bad"))

    def test_too_big(self):
        """U002: an upload over the limit is read to its end, then refused, so the browser gets the answer and not a broken connection."""
        with mock.patch.object(server, "MAX_BODY", 1000):
            body, kind = upload_body(("files", "x.bin", b"x" * 3_000_000))
            r = self.ask("POST", "/api/attach/app/Piano", body, Content_Type=kind)
            self.assertEqual((r.status, r.json["why"]), (413, "too_big"))
            self.assertIn("MB", r.json["error"])
            for headers, why in (({"Origin": "http://evil.example"}, "origin"), ({"X_Token": "x"}, "token")):      # who asks comes first
                r = self.ask("POST", "/api/attach/app/Piano", body, **{"Content_Type": kind, **headers})
                self.assertEqual((r.status, r.json["why"]), (403, why))
        self.assertEqual(self.calls, [])


class Addresses(unittest.TestCase):
    CASES = (("/", ("home", {})), ("/?a=1", ("home", {"a": "1"})), ("/ideas", ("ideas", {})), ("/apps", ("apps", {})),
             ("/settings#you", ("settings", {})), ("/activity", ("activity", {})),
             ("/app/Piano", ("app", {"name": "Piano"})), ("/app/Piano?tab=map&in=a%26b", ("app", {"name": "Piano", "tab": "map", "in": "a&b"})),
             ("/app/Piano?name=Other", ("app", {"name": "Piano"})), ("/idea/a-b", ("idea", {"key": "a-b"})),
             ("/idea/caf%C3%A9?x=a+b", ("idea", {"key": "café", "x": "a b"})), ("/?a=1&a=2", ("home", {"a": "1"})),
             ("", None), ("ideas", None), ("//evil.example", None), ("///", None), ("/\\evil.example", None), ("https://evil.example/", None),
             ("javascript:alert(1)", None), ("/ideas/", None), ("/app/", None), ("/app/a/b", None), ("/app/a%2Fb", None), ("/app/a%5Cb", None),
             ("/app/..", None), ("/app/%2e%2e", None), ("/app/%", None), ("/app/%zz", None), ("/app/%E0%A4%A", None), ("/app/%FF", None),
             ("/app/a%00", None), ("/app/a\nb", None), ("/manual/Piano", None), ("/app/Piano/file/attachments/x.png", None),
             ("/static/main.js", None), ("/api/live", None), ("/nope", None), ("/" + "a" * 3000, None))

    def test_the_table(self):
        """S054: which addresses are the app's own pages, and what each asks for; the same table is the TypeScript side's."""
        for url, want in self.CASES:
            with self.subTest(url=url[:60]):
                got = routes.address(url)
                self.assertEqual(None if got is None else (got.page, dict(got.query)), want)
        table = json.loads((support.CODE / "web" / "fixtures" / "ROUTES.json").read_text(encoding="utf-8"))
        self.assertEqual([(c["url"], None if c["page"] is None else (c["page"], c["query"])) for c in table],
                         [(url, want) for url, want in self.CASES])

    def test_odd_values(self):
        """S054: what isn't a text is no address either."""
        for value in (None, 5, ["/"], b"/"):
            self.assertIsNone(routes.address(value))
            self.assertEqual(routes.back(value), "/")
        self.assertEqual(routes.back("/apps?x=1"), "/apps?x=1")


def health(port: int, wait: float = 15.0):
    end = time.monotonic() + wait
    while True:
        try:
            c = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            with contextlib.closing(c):
                c.request("GET", "/health")
                return json.loads(c.getresponse().read())
        except OSError:
            if time.monotonic() > end:
                raise
            time.sleep(0.1)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class Starting(unittest.TestCase):
    def run_main(self, root: Path, port: int, opened: list, **more):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = server.main(lambda: Context.load(str(root), env={}), port=port, browser=True, open_browser=opened.append, **more)
        return code, out.getvalue()

    def test_the_command(self):
        """Z23: `python -m thinkerer web` serves on 127.0.0.1 with the port asked for, and opens no browser when told not to."""
        with support.temp_root() as root:
            make_root(root)
            port = free_port()
            p = subprocess.Popen([sys.executable, "-m", "thinkerer", "web", "--data", str(root), "--port", str(port), "--no-browser"],
                                 cwd=support.CODE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            try:
                self.assertEqual(health(port)["app"], "idea-thinkerer-v2")
                with self.assertRaises(OSError):                               # only this PC's own address
                    socket.create_connection(("127.0.0.2", port), timeout=1).close()
            finally:
                p.terminate()
                said = p.communicate(timeout=10)[0].decode("utf-8", "replace")
            self.assertNotIn("Traceback", said)

    def test_started_twice(self):
        """Z23: a second start with the same data opens the page of the one that runs; another program on the port is said in words."""
        with support.temp_root() as one, support.temp_root() as two:
            make_root(one)
            make_root(two)
            running = server.make_server(lambda: Context.load(str(one), env={}), port=0)
            self.addCleanup(running.server_close)
            port = running.server_address[1]
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            self.addCleanup(thread.join, 5)
            self.addCleanup(running.shutdown)
            opened: list = []
            code, said = self.run_main(one, port, opened)
            self.assertEqual((code, opened), (0, [f"http://127.0.0.1:{port}/"]))
            opened.clear()
            code, said = self.run_main(two, port, opened)                      # the same program on other data is another program
            self.assertEqual((code, opened), (1, []))
            self.assertIn(str(port), said)
        with socket.socket() as other, support.temp_root() as root:
            make_root(root)
            other.bind(("127.0.0.1", 0))
            other.listen(1)
            code, said = self.run_main(root, other.getsockname()[1], opened)
            self.assertEqual((code, opened), (1, []))

    def test_it_stops_when_nobody_looks(self):
        """Z23: without a request it stops by itself; the port is free afterwards."""
        with support.temp_root() as root:
            make_root(root)
            port, opened = free_port(), []
            began = time.monotonic()
            code, _ = self.run_main(root, port, opened, idle=0.6)
            self.assertEqual((code, opened), (0, [f"http://127.0.0.1:{port}/"]))
            self.assertLess(time.monotonic() - began, 10)
            with socket.socket() as s:
                s.bind(("127.0.0.1", port))

    def test_no_data_folder(self):
        """Z23: without a data folder the command says so and ends with 1."""
        with support.temp_root() as cwd:
            env = {k: v for k, v in os.environ.items() if k != "THINKERER_DATA"}
            out = subprocess.run([sys.executable, "-m", "thinkerer", "web", "--data", str(cwd / "nope"), "--no-browser", "--port", "0"],
                                 cwd=support.CODE, env=env, capture_output=True, text=True, timeout=30)
            self.assertEqual(out.returncode, 1)
            self.assertTrue(out.stderr.startswith("web: "))


if __name__ == "__main__":
    unittest.main()
