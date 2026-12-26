"""Look at the pages before their data exists (S2 brief, step 72, rule 13).

    python v2\\tests\\webpreview.py [--port N] [--theme day|night]

Serves the fixtures through the real server, on a free port, until Ctrl+C. `/<page>` shows the view of
`answer-<page>.json`, and `/app/<name>` shows `map-<name>.json` (made-up apps: one for each such file, and
"Demo"). It reads and writes no data folder but a temporary one, which it removes when it ends.
"""
from __future__ import annotations

import support  # noqa: F401

import argparse
import contextlib
import json
from collections.abc import Iterator, Mapping
from pathlib import Path

from thinkerer.context import Context
from thinkerer.web import server, site

FIXTURES = support.CODE / "web" / "fixtures"


def _read(path: Path) -> dict[str, object]:
    value: dict[str, object] = json.loads(path.read_text(encoding="utf-8"))
    return value


def views(fixtures: Path = FIXTURES) -> dict[str, site.View]:
    """The made-up views: by page from `answer-<page>.json`, and the app's from its `map-<name>.json`."""
    out: dict[str, site.View] = {}
    for path in fixtures.glob("answer-*.json"):
        view = _read(path).get("view")
        if isinstance(view, dict):
            out[path.stem.partition("-")[2]] = lambda ctx, query, view=view: view

    def app(ctx: Context, query: Mapping[str, str]) -> dict[str, object]:
        path = fixtures / f"map-{query.get('name', '')}.json"
        return {"map": _read(path)} if path.is_file() else {}

    out["app"] = app
    return out


@contextlib.contextmanager
def preview(port: int = 0, theme: str | None = None, fixtures: Path = FIXTURES) -> Iterator[server.Server]:
    """A server on the fixtures with a data folder of its own, not serving yet."""
    with support.temp_root() as data:
        for folder in ("ideas", "projects", "state"):
            (data / folder).mkdir()
        for name in ["Demo", *(p.stem.partition("-")[2] for p in fixtures.glob("map-*.json"))]:
            (data / "projects" / name).mkdir()
            (data / "projects" / name / "app.json").write_text(
                json.dumps({"name": name, "title": name, "kind": "built_here"}), encoding="utf-8")
        if theme:
            (data / "state" / "settings.json").write_text(json.dumps({"appearance": theme}), encoding="utf-8")
        made = site.Site(views=views(fixtures), actions={}, attach={}, live=lambda ctx: "1")
        running = server.make_server(lambda: Context.load(str(data), env={}), port=port, site=made)
        try:
            yield running
        finally:
            running.server_close()


def main() -> None:
    ap = argparse.ArgumentParser(description="Serve the made-up pages on this PC.")
    ap.add_argument("--port", type=int, default=0, help="0 (the default) takes a free one")
    ap.add_argument("--theme", choices=("day", "night"))
    args = ap.parse_args()
    with preview(args.port, args.theme) as running:
        print(f"http://127.0.0.1:{running.server_address[1]}/  (Ctrl+C stops it)", flush=True)
        with contextlib.suppress(KeyboardInterrupt):
            running.serve_forever(poll_interval=0.2)


if __name__ == "__main__":
    main()
