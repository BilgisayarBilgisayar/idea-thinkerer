"""The server the pages come from, on this PC only (S2 brief, step 62; SPEC 8.1 and 8.4).

`GET` of a page answers one small shell; `GET /api/view/<page>` its data as JSON; `POST /api/act` and
`POST /api/attach/<kind>/<target>` do something. Who may post is judged by the headers before anything sent is
kept. What a page shows and what a button does come from a `Site`. Models: v1's `webui.Handler`, `Server`,
`serve`, `tell` and `parse_multipart`.
"""
from __future__ import annotations

import contextlib
import ctypes
import hashlib
import html
import http.client
import json
import math
import os
import re
import secrets
import socket
import socketserver
import sys
import threading
import time
import webbrowser
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

from ..context import Context
from ..engine import quota
from ..store import attachments, files
from . import routes
from .site import Answer, Done, Live, Problem, Refused, Site, Upload, UploadedFile
from .site import site as real_site

CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; "
       "frame-src 'self'; form-action 'none'; frame-ancestors 'none'; base-uri 'none'")
# A manual is a page Claude wrote: no script at all, nothing from anywhere, in a sandbox of its own (v1's).
MANUAL_CSP = ("default-src 'none'; style-src 'unsafe-inline'; img-src data:; form-action 'none'; "
              "frame-ancestors 'self'; base-uri 'none'; sandbox allow-popups allow-popups-to-escape-sandbox")
MAX_BODY = attachments.MAX_UPLOAD + 2 * 1024 * 1024     # one upload, with its fields
MAX_FIELDS = 256_000                                    # one action
DRAIN = 10.0                                            # seconds a refused body is read before the answer goes
LINGER = 1.0                                            # seconds what is left is read after the answer went
IDLE_EXIT = 3 * 3600
APP = "idea-thinkerer-v2"
ERROR_LOG = "webui-errors.log"
FAILED = "Something went wrong. The details are in logs\\webui-errors.log."
UNBUILT = "This page isn't built yet."
NOTHING = "Nothing here."
TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8"}
PICTURES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
            ".webp": "image/webp", ".bmp": "image/bmp"}
HTML = "text/html; charset=utf-8"
NOT_FOUND = ('<!doctype html>\n<html lang="en"><head><meta charset="utf-8"><title>Idea thinkerer</title></head>\n'
             '<body><p>Nothing here.</p><p><a href="/">Home</a></p></body></html>\n')
SHELL = """<!doctype html>
<html lang="en" class="{theme}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>Idea thinkerer</title>
<meta name="token" content="{token}"><link rel="icon" href="data:,"><link rel="stylesheet" href="/static/base.css"><script type="module" src="/static/main.js"></script></head>
<body><div class="frame"><aside id="side"></aside><main id="page" tabindex="-1"></main></div><p id="offline" role="status" hidden>Not connected. This page tries again every 10 seconds.</p>
<div id="notice" role="status" aria-live="polite"></div><noscript><p>These pages are drawn by the app's own script: they need JavaScript on.</p></noscript></body></html>
"""


def theme(ctx: Context, now: float) -> Literal["day", "night"]:
    """Your choice in Settings, else your night hours (also for a value it doesn't know)."""
    chosen = ctx.settings.get("appearance")
    if chosen == "day":
        return "day"
    if chosen == "night":
        return "night"
    return "night" if quota.period_at(ctx.settings, now) == "night" else "day"


def parse_multipart(body: bytes, ctype: str) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """A multipart/form-data body (Python 3.13 has no cgi module): its fields, and its files as
    [(field, filename, data)]. File inputs left empty are dropped."""
    m = re.search(r'boundary=(?:"([^"]+)"|([^;\s]+))', ctype, re.IGNORECASE)
    if not m:
        return {}, []
    delimiter = b"--" + (m.group(1) or m.group(2)).encode("latin-1", "replace")
    form: dict[str, str] = {}
    found: list[tuple[str, str, bytes]] = []
    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--"):                     # the closing delimiter
            break
        head, sep, data = part.removeprefix(b"\r\n").partition(b"\r\n\r\n")
        if not sep:
            continue
        data = data.removesuffix(b"\r\n")
        disposition = re.search(r"(?im)^content-disposition:(.*)$", head.decode("utf-8", "replace"))
        if not disposition:
            continue
        name = re.search(r'\bname="([^"]*)"', disposition.group(1))
        if not name:
            continue
        filename = re.search(r'\bfilename="([^"]*)"', disposition.group(1))
        if filename is None:
            form.setdefault(name.group(1), data.decode("utf-8", "replace"))
        elif filename.group(1):
            found.append((name.group(1), filename.group(1), data))
    return form, found


def data_id(data: Path) -> str:
    """12 hex digits that name a data folder, so two servers on different data aren't taken for one."""
    spelled = os.path.normcase(str(data.resolve()))
    return hashlib.sha256(spelled.encode("utf-8", "surrogatepass")).hexdigest()[:12]


class Server(ThreadingHTTPServer):
    """127.0.0.1 only, one per port. `token` guards posts; `started` tells an open page of a restart."""
    daemon_threads = True
    allow_reuse_address = False      # on Windows, reuse would let a second server share the port
    request_queue_size = 32
    token: str
    started: str
    last_request: float

    def __init__(self, make: Callable[[], Context], port: int, site: Site, token: str, static: Path) -> None:
        self.make = make
        self.site = site
        self.token = token
        self.static = static
        self.started = secrets.token_hex(6)
        self.last_request = time.monotonic()
        self.logs: Path | None = None            # the data folder's logs\, known after the first Context
        self._logged: tuple[str, str] | None = None
        self._log_lock = threading.Lock()
        super().__init__(("127.0.0.1", port), Handler)

    def server_bind(self) -> None:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        socketserver.TCPServer.server_bind(self)        # skips HTTPServer's slow reverse DNS lookup
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]

    def context(self) -> Context:
        ctx = self.make()
        self.logs = ctx.logs
        return ctx

    def note_error(self, where: str, err: BaseException) -> None:
        """One JSON line in logs\\webui-errors.log, not repeated while the same error is the last one."""
        now = (where, f"{type(err).__name__}: {err}")
        with self._log_lock:
            if now == self._logged:
                return
            try:
                if self.logs is None:
                    self.logs = self.make().logs
                line = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "where": where, "error": now[1]}
                files.append_line(self.logs / ERROR_LOG, json.dumps(line))
            except Exception:                              # noqa: BLE001  (the log itself can't be written)
                return
            self._logged = now

    def handle_error(self, request: Any, client_address: Any) -> None:
        err = sys.exc_info()[1]
        if err is not None and not isinstance(err, (ConnectionError, TimeoutError)):   # a hang-up is no error
            self.note_error("connection", err)


class Handler(BaseHTTPRequestHandler):
    """One request. Every method comes to `serve`; every answer gets the headers in `end_headers`."""
    server: Server
    server_version = "IdeaThinkerer/2"
    sys_version = ""
    timeout = 60
    default_request_version = "HTTP/1.0"      # else a broken request line is answered without any header
    policy = CSP

    def __getattr__(self, name: str) -> Callable[[], None]:
        if name.startswith("do_"):
            return self.serve
        raise AttributeError(name)

    def log_message(self, format: str, *args: Any) -> None:       # noqa: A002  (no console under pythonw)
        pass

    def end_headers(self) -> None:
        self.send_header("Content-Security-Policy", self.policy)
        self.send_header("X-Content-Type-Options", "nosniff")
        # Not "no-referrer": with it a browser says "Origin: null" on posts, which is refused.
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        super().end_headers()

    # ---- the answers -----------------------------------------------------------------------------

    def reply(self, status: int, data: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
        try:
            self.send_response(status)
            for key, value in (extra or {}).items():
                self.send_header(key, value)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(data)
        except OSError:                          # the browser hung up
            self.close_connection = True

    def reply_json(self, status: int, value: Answer | Live | Problem | dict[str, str]) -> None:
        data = json.dumps(value, allow_nan=False).encode("ascii")
        self.reply(status, data, "application/json; charset=utf-8")

    def problem(self, status: int, text: str, why: str) -> None:
        self.reply_json(status, {"error": text, "why": why})

    def not_found(self) -> None:
        self.reply(404, NOT_FOUND.encode("utf-8"), HTML)

    def redirect(self, location: str) -> None:
        self.reply(303, b"", HTML, {"Location": location})

    # ---- every request ---------------------------------------------------------------------------

    def serve(self) -> None:
        self.server.last_request = time.monotonic()
        words = self.requestline.split()
        target = words[1] if len(words) > 1 else ""     # not self.path, which has one "/" for "//"
        path = target.partition("?")[0]
        port = self.server.server_address[1]
        hosts = (f"127.0.0.1:{port}", f"localhost:{port}")
        sent = self.headers.get_all("Host", []) if self.headers else []     # a request without a version has none at all
        try:
            if len(sent) != 1 or sent[0] not in hosts:           # refuses DNS-rebinding tricks
                self.reply(400, b"Unexpected Host header.", "text/plain; charset=utf-8")
                self.linger()
            elif self.command == "POST":
                self.post(path, hosts)
            elif self.command == "GET":
                self.get(target, path)
            else:
                self.problem(405, "Only GET and POST are answered here.", "bad")
                self.linger()
        except Refused as no:
            self.problem(no.status, no.text, no.why)
        except Exception as err:                                  # noqa: BLE001
            self.server.note_error(f"{self.command} {path}", err)
            self.problem(500, FAILED, "failed")

    def linger(self) -> None:
        """After an answer to a request whose body wasn't read: take what is still on its way, for a moment, so
        that Windows doesn't break the connection before the answer is read."""
        with contextlib.suppress(OSError):
            self.connection.shutdown(socket.SHUT_WR)
            self.discard(None, LINGER)

    def discard(self, length: int | None, seconds: float) -> None:
        """Read and throw away `length` bytes of the body (None: all there is), for at most `seconds`."""
        end = time.monotonic() + seconds
        with contextlib.suppress(OSError):
            while length is None or length > 0:
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.connection.settimeout(left)
                piece = self.rfile.read1(65536 if length is None else min(length, 65536))
                if not piece:
                    break
                if length is not None:
                    length -= len(piece)
        with contextlib.suppress(OSError):
            self.connection.settimeout(self.timeout)

    # ---- GET -------------------------------------------------------------------------------------

    def get(self, target: str, path: str) -> None:
        query = routes.query_of(target.partition("?")[2])
        ctx = self.server.context()
        if path == "/health":
            self.reply_json(200, {"app": APP, "data": data_id(ctx.data)})
        elif path == "/api/live":
            self.reply_json(200, {"live": self.version(ctx), "theme": theme(ctx, ctx.clock())})
        elif path.startswith("/api/view/"):
            self.reply_json(200, self.draw(ctx, routes.Address(path.removeprefix("/api/view/"), query)))
        elif path.startswith("/static/"):
            self.static_file(path.removeprefix("/static/"))
        elif path.startswith("/manual/"):
            self.manual(ctx, path)
        elif path.split("/")[3:4] == ["file"]:
            self.attached(ctx, path)
        else:
            self.page(ctx, target, path, query)

    def page(self, ctx: Context, target: str, path: str, query: dict[str, str]) -> None:
        """The shell of a page, or the way on: an idea that moved, or one of v1's addresses."""
        at = routes.address(target)
        if at is not None and routes.there(ctx, at):
            go = routes.moved(ctx, at)
            if go is None:
                shell = SHELL.format(theme=theme(ctx, ctx.clock()), token=html.escape(self.server.token))
                self.reply(200, shell.encode("utf-8"), HTML)
                return
        else:
            go = routes.old(ctx, path, query) or (None if at is None else routes.moved(ctx, at))
        if go is None:
            self.not_found()
        else:
            self.redirect(go)

    def version(self, ctx: Context) -> str:
        return f"{self.server.started}-{self.server.site.live(ctx)}"

    def blank(self, page: str) -> Answer:
        return {"page": page, "view": None, "side": None, "live": f"{self.server.started}-0", "theme": "day",
                "token": self.server.token, "notice": None, "go": None}

    def draw(self, ctx: Context, at: routes.Address) -> Answer:
        """A page's data. Refused for a page or name that isn't there, or a page nobody has built."""
        site = self.server.site
        answer = self.blank(at.page)
        answer["live"], answer["theme"] = self.version(ctx), theme(ctx, ctx.clock())
        if at.page not in (*routes.PAGES.values(), *routes.NAMED):
            raise Refused(404, NOTHING, "missing")
        answer["go"] = routes.moved(ctx, at)
        if answer["go"] is not None:
            return answer
        if not routes.there(ctx, at):
            raise Refused(404, NOTHING, "missing")
        view = site.views.get(at.page)
        if view is None:
            raise Refused(404, UNBUILT, "missing")
        answer["view"] = view(ctx, at.query)
        answer["side"] = None if site.side is None else site.side(ctx, at.query)
        return answer

    def static_file(self, rel: str) -> None:
        """A script or style of the static folder, by exactly its name (found in the folder's own list); no link is
        followed, at any part of the way."""
        here = self.server.static
        for part in rel.split("/"):
            try:
                named = part in os.listdir(here)
            except OSError:
                named = False
            here = here / part
            if not named or here.is_symlink() or here.is_junction():
                self.not_found()
                return
        ctype = TYPES.get(here.suffix)
        if ctype is None or not here.is_file():
            self.not_found()
        else:
            self.reply(200, here.read_bytes(), ctype)

    def manual(self, ctx: Context, path: str) -> None:
        found = routes.manual_of(ctx, path)
        if found is None:
            self.not_found()
            return
        data = found.read_bytes()
        self.policy = MANUAL_CSP
        self.reply(200, data, HTML)

    def attached(self, ctx: Context, path: str) -> None:
        """A picture to show, or anything else to download (never run as a page)."""
        found = routes.file_of(ctx, path)
        if found is None:
            self.not_found()
            return
        ctype = PICTURES.get(found.suffix.lower())
        how = "inline" if ctype else "attachment"
        self.reply(200, found.read_bytes(), ctype or "application/octet-stream",
                   {"Content-Disposition": f"{how}; filename*=UTF-8''{quote(found.name)}"})

    # ---- POST ------------------------------------------------------------------------------------

    def post(self, path: str, hosts: tuple[str, str]) -> None:
        """The checks of the headers, in their order; only a post that passes them all is kept in memory."""
        lengths = self.headers.get_all("Content-Length", [])
        number = lengths[0].strip(" \t") if len(lengths) == 1 else ""
        if "Transfer-Encoding" in self.headers or not re.fullmatch(r"[0-9]{1,18}", number):
            self.problem(411, "The request doesn't say how long it is.", "bad")
            self.linger()
            return
        length = int(number)
        try:
            kind, target = self.post_address(path)
            self.check_sender(kind, length, hosts)
        except Refused as no:
            self.discard(length, DRAIN)
            self.problem(no.status, no.text, no.why)
            self.linger()
            return
        try:
            body = self.rfile.read(length)
        except OSError:
            body = b""
        if len(body) < length:
            raise Refused(400, "The request broke off before its end. Nothing was done.", "bad")
        if kind is None:
            self.act(body)
        else:
            self.upload(kind, target, body)

    def post_address(self, path: str) -> tuple[str | None, str]:
        """(None, "") for /api/act, (kind, target) for an upload; Refused (404) for anything else."""
        if path == "/api/act":
            return None, ""
        if path.startswith("/api/attach/"):
            names = [routes.segment(s) for s in path.removeprefix("/api/attach/").split("/")]
            clean = [n for n in names if n is not None]
            if len(clean) == len(names) and len(clean) > 1 and clean[0] in self.server.site.attach:
                return clean[0], "/".join(clean[1:])
        raise Refused(404, "Nothing here takes that.", "missing")

    def check_sender(self, kind: str | None, length: int, hosts: tuple[str, str]) -> None:
        """Origin, token, content type and size."""
        origins = self.headers.get_all("Origin", [])
        if len(origins) != 1 or origins[0] not in tuple(f"http://{h}" for h in hosts):
            raise Refused(403, "This request didn't come from the Idea thinkerer's page. Nothing was changed.",
                          "origin")
        tokens = self.headers.get_all("X-Token", [])
        if len(tokens) != 1 or not secrets.compare_digest(tokens[0].encode("latin-1", "replace"),
                                                          self.server.token.encode("utf-8")):
            raise Refused(403, "This page is older than the running app, so nothing was changed. "
                               "It loads again now: then press once more.", "token")
        wanted = "application/json" if kind is None else "multipart/form-data"
        if self.headers.get_content_type() != wanted:
            raise Refused(415, f"This takes {wanted} only.", "bad")
        if kind is None and length > MAX_FIELDS:
            raise Refused(413, "That is too much text at once.", "too_big")
        if kind is not None and length > MAX_BODY:
            raise Refused(413, f"That is too big: at most {round(MAX_BODY / 1048576)} MB in one go.", "too_big")

    def act(self, body: bytes) -> None:
        def finite(text: str) -> float:
            value = float(text)
            if not math.isfinite(value):
                raise ValueError("not a finite number")
            return value

        try:
            sent = json.loads(body.decode("utf-8"), parse_constant=finite, parse_float=finite)
        except (ValueError, RecursionError):
            raise Refused(400, "The request can't be read.", "bad") from None
        if not isinstance(sent, dict):
            raise Refused(400, "The request can't be read.", "bad")
        name, target, fields = sent.get("action"), sent.get("target", ""), sent.get("fields", {})
        if not isinstance(name, str) or not isinstance(target, str) or not isinstance(fields, dict):
            raise Refused(400, "The request can't be read.", "bad")
        action = self.server.site.actions.get(name)
        if action is None:
            raise Refused(404, "There is no such action.", "missing")
        self.after(action(self.server.context(), target, fields), sent.get("at", ""))

    def upload(self, kind: str, target: str, body: bytes) -> None:
        fields, found = parse_multipart(body, self.headers.get("Content-Type", ""))
        sent = Upload(fields, tuple(UploadedFile(*f) for f in found if f[0] != "at"))
        done = self.server.site.attach[kind](self.server.context(), target, sent)
        self.after(done, fields.get("at", ""))

    def after(self, done: Done, at: object) -> None:
        """The answer to what was done: its notice and the page it was pressed on, or where to go. It is done, so
        a page that then fails, is gone or isn't built doesn't turn the answer into an error."""
        here = routes.address(routes.back(at))
        assert here is not None                  # back() gives "/" or an address
        answer = self.blank(here.page)
        try:
            ctx = self.server.context()          # again: the action may have changed the settings
            answer["theme"], answer["live"] = theme(ctx, ctx.clock()), self.version(ctx)
            if done.go is not None:
                answer["go"] = routes.back(done.go)
            else:
                drawn = self.draw(ctx, here)
                json.dumps(drawn, allow_nan=False)   # a view that can't be sent is a page that failed
                answer = drawn
        except Refused:
            pass
        except Exception as err:                 # noqa: BLE001
            self.server.note_error(f"{self.command} {self.path.partition('?')[0]}", err)
        answer["notice"] = done.notice
        self.reply_json(200, answer)


def make_server(make: Callable[[], Context], *, port: int, site: Site | None = None, token: str | None = None,
                static: Path | None = None) -> Server:
    """A server bound to 127.0.0.1:`port` (0: a free one), not serving yet. OSError if the port is taken."""
    return Server(make, port, real_site() if site is None else site,
                  secrets.token_urlsafe(32) if token is None else token,
                  Path(__file__).resolve().parents[2] / "web" / "static" if static is None else static)


# ---- starting it --------------------------------------------------------------------------------

def say(text: str) -> None:
    if sys.stdout:
        print(text)


def tell(text: str) -> None:
    """A message the user sees even under pythonw.exe, which has no console."""
    if sys.stdout:
        print(text)
    elif sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, "Idea thinkerer", 0x10)


def already_running(port: int, data: Path) -> bool:
    """True when what answers on the port is this program on this data folder. Asked directly: no proxy."""
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", "/health")
        said = json.loads(connection.getresponse().read(4096))
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        connection.close()
    return bool(said == {"app": APP, "data": data_id(data)})


def _stop_when_idle(server: Server, idle: float, stopped: threading.Event) -> None:
    while not stopped.wait(max(0.05, min(30.0, idle / 4))):
        if time.monotonic() - server.last_request > idle:
            server.shutdown()
            return


def main(make: Callable[[], Context], *, port: int, browser: bool,
         open_browser: Callable[[str], object] = webbrowser.open, idle: float = IDLE_EXIT, site: Site | None = None,
         start: str = "") -> int:
    """Serve until `idle` seconds pass without a request, or Ctrl+C. 0 also when it runs already. `start`: the page the
    browser opens, from the first one on."""
    ctx = make()
    try:
        server = make_server(make, port=port, site=site)
    except (OSError, OverflowError):
        url = f"http://127.0.0.1:{port}/"
        if 0 <= port <= 65535 and already_running(port, ctx.data):
            if browser:
                open_browser(url + start)
            say(f"Already running at {url}")
            return 0
        tell(f"Port {port} is in use by another program. Start the UI with --port and another number.")
        return 1
    server.logs = ctx.logs
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    stopped = threading.Event()
    threading.Thread(target=_stop_when_idle, args=(server, idle, stopped), daemon=True).start()
    if browser:
        open_browser(url + start)
    say(f"Idea thinkerer at {url}. It stops after 3 hours without a page view; Ctrl+C stops it now.")
    try:
        server.serve_forever(poll_interval=0.2)
    except KeyboardInterrupt:
        pass
    finally:
        stopped.set()
        server.server_close()
    return 0
