"""The server (S2 brief, step 62): what the acceptance tests don't cover. Made-up data folders only."""
import support  # noqa: F401

import contextlib
import http.client
import io
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from thinkerer import __main__ as cli
from thinkerer.context import Context
from thinkerer.web import server, site

TOKEN = "k" * 32


def put(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def data_folder(root: Path) -> None:
    put(root / "projects" / "Piano" / "app.json", json.dumps({"name": "Piano", "title": "Piano", "kind": "built_here"}))
    put(root / "state" / "settings.json", json.dumps({"appearance": "night"}))


class Served(unittest.TestCase):
    """A server on a free port for each test, with the views and actions the test gives."""

    def setUp(self):
        manager = support.temp_root()
        self.root = manager.__enter__()
        self.addCleanup(manager.__exit__, None, None, None)
        data_folder(self.root)
        self.broken_make = False

    def make(self) -> Context:
        if self.broken_make:
            raise RuntimeError("no context")
        return Context.load(str(self.root), env={})

    def serve(self, views=None, actions=None, attach=None, static=None) -> None:
        tables = site.Site(views=views or {}, actions=actions or {}, attach=attach or {}, live=lambda ctx: "7")
        self.server = server.make_server(self.make, port=0, site=tables, token=TOKEN, static=static or self.root)
        self.port = self.server.server_address[1]
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def ask(self, method: str, path: str, body: bytes | None = None, ctype: str = "application/json"):
        """(status, headers, body) of one request from the app's own page."""
        sent = {}
        if method == "POST":
            sent = {"Origin": f"http://127.0.0.1:{self.port}", "X-Token": TOKEN, "Content-Type": ctype}
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=20)
        with contextlib.closing(connection):
            connection.request(method, path, body, sent)
            answer = connection.getresponse()
            return answer.status, answer.headers, answer.read()

    def act(self, action: str, at: str = "/", **fields):
        status, _, body = self.ask("POST", "/api/act", json.dumps({"action": action, "fields": fields, "at": at}).encode())
        return status, json.loads(body)

    def log(self) -> list[dict]:
        path = self.root / "logs" / "webui-errors.log"
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


class AfterAnAction(Served):
    def test_the_page_after_an_action_has_the_new_settings(self):
        """U030, E07: an action that changes the settings is answered with the new theme."""
        def day(ctx, target, fields):
            put(ctx.state / "settings.json", json.dumps({"appearance": "day"}))
            return site.Done("Saved.")

        self.serve(views={"home": lambda ctx, query: {}}, actions={"day": day})
        self.assertEqual(self.act("day")[1]["theme"], "day")

    def test_a_page_that_is_refused_or_cannot_be_sent(self):
        """S048, Z31: the action stays "done" when its page is then refused, or holds what JSON can't say; the theme and
        the live version are still right, and only the second is an error."""
        def refused(ctx, query):
            raise site.Refused(404, "Gone.", "missing")

        self.serve(views={"home": refused, "ideas": lambda ctx, query: {"x": float("nan")}},
                   actions={"ok": lambda ctx, target, fields: site.Done("Done.")})
        for at, logged in (("/", 0), ("/ideas", 1), ("/activity", 1)):          # the last: a page nobody built
            with self.subTest(at=at):
                status, answer = self.act("ok", at)
                self.assertEqual((status, answer["notice"], answer["view"], answer["theme"]), (200, "Done.", None, "night"))
                self.assertEqual(answer["live"], f"{self.server.started}-7")
                self.assertEqual(len(self.log()), logged)

    def test_an_upload_pressed_on_an_idea_that_moved(self):
        """U002, S054: an upload's `at` that leads to an app now is answered with where to go; a file named "at" isn't
        handed to the handler."""
        got: list = []
        put(self.root / "ideas" / "proposals" / "x.md", "# X\n")
        put(self.root / "projects" / "Piano" / "app.json",
            json.dumps({"name": "Piano", "kind": "built_here", "from": ["gone"]}))
        self.serve(attach={"app": lambda ctx, target, upload: got.append(upload) or site.Done("Added.")})
        body = (b'--b\r\nContent-Disposition: form-data; name="at"\r\n\r\n/idea/gone\r\n'
                b'--b\r\nContent-Disposition: form-data; name="at"; filename="at.txt"\r\n\r\nx\r\n--b--\r\n')
        status, _, out = self.ask("POST", "/api/attach/app/Piano", body, "multipart/form-data; boundary=b")
        answer = json.loads(out)
        self.assertEqual((status, answer["go"], answer["view"]), (200, "/app/Piano", None))
        self.assertEqual(got[0].files, ())


class Refusals(Served):
    def test_numbers_that_are_not_finite(self):
        """S048, S053: a number too big for JSON (it reads as infinity) is refused like NaN, and nothing runs."""
        ran: list = []
        self.serve(actions={"a": lambda ctx, target, fields: ran.append(1) or site.Done("x")})
        for number in (b"1e999", b"-1e999", b"Infinity"):
            status, _, body = self.ask("POST", "/api/act", b'{"action": "a", "fields": {"n": ' + number + b"}}")
            self.assertEqual((status, json.loads(body)["why"]), (400, "bad"))
        self.assertEqual(ran, [])

    def test_other_methods(self):
        """S044, S046: a method nobody knows is a 405 with the policy; HEAD gets no body."""
        self.serve()
        for method in ("PUT", "PATCH", "BREW", "HEAD"):
            with self.subTest(method=method):
                status, headers, body = self.ask(method, "/")
                self.assertEqual(status, 405)
                self.assertIn("default-src 'none'", headers["Content-Security-Policy"])
                self.assertEqual(body == b"", method == "HEAD")

    def test_a_request_without_a_version(self):
        """S044, Z31: "GET /" as in HTTP/0.9 has no Host: it is refused like any other without one, and is no error."""
        self.serve()
        with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
            s.sendall(b"GET /\r\n\r\n")
            self.assertIn(b" 400 ", s.recv(4096).split(b"\r\n")[0])
        self.assertEqual(self.log(), [])

    def test_the_real_tables_are_empty(self):
        """E07, U025: until step 63 every page says it isn't built yet, and no action or upload is taken."""
        real = site.site()
        self.assertEqual((dict(real.views), dict(real.actions), dict(real.attach), real.side), ({}, {}, {}, None))
        self.serve()
        status, _, body = self.ask("GET", "/api/view/home")
        self.assertEqual((status, json.loads(body)["error"]), (404, "This page isn't built yet."))
        self.assertEqual(self.act("note")[0], 404)
        self.assertEqual(self.ask("POST", "/api/attach/app/Piano", b"", "multipart/form-data; boundary=b")[0], 404)


    def test_a_header_sent_twice(self):
        """S044, S045, S047: two Origins or two tokens are refused, in either order: which one counts must never be a question."""
        ran: list = []
        self.serve(actions={"a": lambda ctx, target, fields: ran.append(1) or site.Done("x")})
        own, body = f"http://127.0.0.1:{self.port}", b'{"action": "a"}'

        def ask(origins, tokens) -> tuple[int, str | None]:
            lines = ["POST /api/act HTTP/1.1", f"Host: 127.0.0.1:{self.port}", "Content-Type: application/json",
                     f"Content-Length: {len(body)}", *(f"Origin: {o}" for o in origins), *(f"X-Token: {t}" for t in tokens)]
            with socket.create_connection(("127.0.0.1", self.port), timeout=10) as s:
                s.sendall("\r\n".join(lines).encode() + b"\r\n\r\n" + body)
                answer = http.client.HTTPResponse(s)
                answer.begin()
                return answer.status, json.loads(answer.read()).get("why")

        self.assertEqual(ask([own], [TOKEN])[0], 200)
        self.assertEqual(len(ran), 1)
        for origins in ([own, "http://evil.example"], ["http://evil.example", own], [own, own], []):
            with self.subTest(origins=origins):
                self.assertEqual(ask(origins, [TOKEN]), (403, "origin"))
        for tokens in ([TOKEN, "x"], ["x", TOKEN], [TOKEN, TOKEN], []):
            with self.subTest(tokens=tokens):
                self.assertEqual(ask([own], tokens), (403, "token"))
        self.assertEqual(len(ran), 1)

    def test_no_link_in_static_is_followed(self):
        """S049, S043: a junction or symlink among the scripts leads nowhere, at any part of the path."""
        put(self.root / "outside" / "sub" / "leak.js", "leak()")
        put(self.root / "static" / "map" / "own.js", "own()")
        links = []

        def linked(name: str, make) -> None:
            with contextlib.suppress(OSError, subprocess.CalledProcessError):
                make(self.root / "static" / name)
                links.append(name)

        if os.name == "nt":
            for name, to in (("junction", "outside"), ("map/junction", "outside/sub")):
                linked(name, lambda link, to=to: subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(self.root / to)],
                                                                check=True, capture_output=True))
                self.addCleanup(lambda link=self.root / "static" / name: os.path.isjunction(link) and os.rmdir(link))
        linked("folder", lambda link: link.symlink_to(self.root / "outside", target_is_directory=True))
        linked("leak.js", lambda link: link.symlink_to(self.root / "outside" / "sub" / "leak.js"))
        if not links:
            self.skipTest("this PC lets neither a symlink nor a junction be made: nothing to check")
        self.serve(static=self.root / "static")
        self.assertEqual(self.ask("GET", "/static/map/own.js")[0], 200)
        for name in links:
            for path in (name, f"{name}/leak.js", f"{name}/sub/leak.js"):
                with self.subTest(path=path):
                    self.assertEqual(self.ask("GET", f"/static/{path}")[0], 404)


class ErrorLog(Served):
    def test_one_line_for_each_change_of_error(self):
        """Z31: a different error is written again, also when it was seen before another one; a hang-up is none."""
        def fails(ctx, query):
            raise ValueError(query["say"])

        self.serve(views={"home": fails})
        for say in ("a", "a", "b", "a"):
            self.ask("GET", f"/api/view/home?say={say}")
        self.assertEqual([line["error"] for line in self.log()], ["ValueError: a", "ValueError: b", "ValueError: a"])
        self.assertEqual({line["where"] for line in self.log()}, {"GET /api/view/home"})
        self.assertEqual(set(self.log()[0]), {"at", "where", "error"})
        for err, more in ((ConnectionResetError(), 0), (TimeoutError(), 0), (KeyError("k"), 1)):
            before = len(self.log())
            try:
                raise err
            except Exception:
                self.server.handle_error(None, None)
            self.assertEqual(len(self.log()) - before, more)

    def test_a_context_that_cannot_be_made(self):
        """Z31: when no Context can be made, the answer is still the short notice, and the log is the one known before."""
        self.serve()
        self.assertEqual(self.ask("GET", "/api/live")[0], 200)
        self.broken_make = True
        status, _, body = self.ask("GET", "/api/live")
        self.assertEqual((status, json.loads(body)["why"]), (500, "failed"))
        self.assertEqual(self.log()[-1]["error"], "RuntimeError: no context")


class Starting(unittest.TestCase):
    def test_what_names_a_data_folder(self):
        """Z23: /health names the data folder by 12 hex of its path, one spelling of it on Windows."""
        with support.temp_root() as one, support.temp_root() as two:
            self.assertRegex(server.data_id(one), r"^[0-9a-f]{12}$")
            self.assertNotEqual(server.data_id(one), server.data_id(two))
            if sys.platform == "win32":
                self.assertEqual(server.data_id(one), server.data_id(Path(str(one).upper())))

    def test_something_else_answers_on_the_port(self):
        """Z23: an answer that isn't this program's (not HTTP, not JSON) doesn't count as running."""
        for said in (b"hello\r\n", b"HTTP/1.0 200 OK\r\nContent-Length: 3\r\n\r\n[1]"):
            with self.subTest(said=said), socket.socket() as other, support.temp_root() as root:
                other.bind(("127.0.0.1", 0))
                other.listen(1)

                def answer():
                    with contextlib.suppress(OSError):
                        connection, _ = other.accept()
                        with connection:
                            connection.recv(4096)
                            connection.sendall(said)

                thread = threading.Thread(target=answer, daemon=True)
                thread.start()
                self.assertFalse(server.already_running(other.getsockname()[1], root))
                thread.join(5)

    def test_a_port_that_is_no_port(self):
        """Z23: a port out of range is said in words and ends with 1."""
        with support.temp_root() as root:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = server.main(lambda: Context.load(str(root), env={}), port=70000, browser=False)
            self.assertEqual(code, 1)
            self.assertIn("70000", out.getvalue())

    @unittest.skipUnless(sys.platform == "win32", "a message box is Windows' own")
    def test_without_a_console_it_is_a_message_box(self):
        """Z23: under pythonw.exe (no stdout, no stderr) the reason for not starting is a message box."""
        with support.temp_root() as root, mock.patch("ctypes.windll.user32.MessageBoxW") as box, \
                mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            code = cli.run_web(cli.build_parser().parse_args(["web", "--data", str(root / "nope"), "--no-browser"]))
        self.assertEqual(code, 1)
        self.assertTrue(box.call_args.args[1].startswith("web: "))

    def test_the_command_serves_the_folder_it_found(self):
        """Z23: `web` hands the server the port, the browser choice and a new Context of its data folder each time."""
        with support.temp_root() as root, mock.patch.object(cli.server, "main", return_value=5) as started:
            code = cli.main(["web", "--data", str(root), "--port", "1234"])
            self.assertEqual(code, 5)
            make = started.call_args.args[0]
            self.assertEqual(make().data, root.resolve())
            self.assertIsNot(make(), make())
            self.assertEqual(started.call_args.kwargs, {"port": 1234, "browser": True})

    def test_requests_keep_it_awake(self):
        """Z23: each request starts the idle time again, by the monotonic clock."""
        with support.temp_root() as root:
            data_folder(root)
            running = server.make_server(lambda: Context.load(str(root), env={}), port=0)
            thread = threading.Thread(target=running.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            thread.start()
            try:
                running.last_request = time.monotonic() - 1000
                connection = http.client.HTTPConnection("127.0.0.1", running.server_address[1], timeout=10)
                with contextlib.closing(connection):
                    connection.request("GET", "/api/live")
                    connection.getresponse().read()
                self.assertLess(time.monotonic() - running.last_request, 100)
            finally:
                running.shutdown()
                running.server_close()
                thread.join(5)


if __name__ == "__main__":
    unittest.main()
