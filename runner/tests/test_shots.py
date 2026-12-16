"""Pictures of a design mock (shots.py): the user's request of 2026-12-07 to see how an app will look
before it is built."""
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import shots  # noqa: E402


class ShotsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="shotstest-"))
        self.item = self.tmp / "item"
        (self.item / "design").mkdir(parents=True)
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_run(self, works=True):
        def run(cmd, **kw):
            self.calls.append(cmd)
            if works:
                out = next(a for a in cmd if a.startswith("--screenshot=")).split("=", 1)[1]
                Path(out).write_bytes(b"\x89PNG fake")
        return run

    def test_the_page_reaches_nothing(self):
        cmd = shots.command(Path("edge.exe"), self.item / "design" / "mock.html", self.tmp / "a.png", (390, 844),
                            self.tmp / "profile")
        for flag in ("--headless=new", "--proxy-server=http://127.0.0.1:9",
                     "--host-resolver-rules=MAP * ~NOTFOUND", f"--user-data-dir={self.tmp / 'profile'}",
                     "--window-size=390,844"):
            self.assertIn(flag, cmd)
        self.assertTrue(cmd[-1].startswith("file:///"))

    def test_every_screen_of_its_own_has_a_page(self):
        """The user's request of 2026-12-16: each look shows every screen with a UI of its own."""
        d = self.item / "design"
        (d / "looks.md").write_text("# Looks\n\n## Screens\n- map: The map\n- player: The player\n\n## Look 1: Ink\n",
                                    encoding="utf-8")
        for name in ("look-1.html", "look-1-player.html", "look-1-map.html", "look-1-zeta.html", "mock.html",
                     "look-2.html", "notes.html", "look-1-map-desktop.png"):
            (d / name).write_text("x", encoding="utf-8")
        self.assertEqual(shots.screens(d, "look-1"), [("look-1.html", ""), ("look-1-map.html", "map"),
                                                      ("look-1-player.html", "player"), ("look-1-zeta.html", "zeta")])
        self.assertEqual(shots.screens(d, "look-3"), [])
        self.assertEqual(shots.pages(d), ["look-1-map.html", "look-1-player.html", "look-1-zeta.html", "look-1.html",
                                          "look-2.html", "mock.html"])
        self.assertTrue(shots.is_picture("look-1-map-phone.png"))
        self.assertTrue(shots.is_picture("mock-desktop.png"))
        self.assertFalse(shots.is_picture("look-9-phone.png"))
        self.assertFalse(shots.is_picture("notes-phone.png"))
        self.assertEqual(shots.look_names(d), {1: "Ink"})
        note = shots.design_shots(self.item, Path("edge.exe"), self.fake_run())
        self.assertEqual(note, "pictures of the 6 screens of 3 looks were taken")
        self.assertTrue((d / "look-1-player-phone.png").exists())

    def test_pictures_at_laptop_and_phone_size(self):
        self.assertEqual(shots.design_shots(self.item, Path("edge.exe"), self.fake_run()), "")   # no mock: none
        (self.item / "design" / "mock.html").write_text("<p>Picks</p>", encoding="utf-8")
        note = shots.design_shots(self.item, Path("edge.exe"), self.fake_run())
        self.assertEqual(note, "pictures of the look were taken")
        self.assertIn("--window-size=1440,900", self.calls[0])
        self.assertIn("--window-size=780,1688", self.calls[1])                 # the phone, drawn twice as big
        self.assertTrue(self.calls[1][-1].endswith("/_frame.html"))            # in a frame of its own size
        for name in ("mock-desktop.png", "mock-phone.png"):
            self.assertTrue((self.item / "design" / name).exists())
        # unchanged since its pictures: not taken again
        self.assertEqual(shots.design_shots(self.item, Path("edge.exe"), self.fake_run()), "")
        self.assertEqual(len(self.calls), 2)
        # a failed retake never leaves an old picture of a design that has since changed
        self.changed("mock.html")
        note = shots.design_shots(self.item, Path("edge.exe"), self.fake_run(works=False))
        self.assertEqual(note, "the pictures of the look couldn't be taken")
        self.assertFalse((self.item / "design" / "mock-desktop.png").exists())

    def changed(self, page):
        path = self.item / "design" / page
        t = path.stat().st_mtime + 60
        os.utime(path, (t, t))

    def test_pictures_of_the_three_looks(self):
        for n in (1, 2, 3):
            (self.item / "design" / f"look-{n}.html").write_text(f"<p>Look {n}</p>", encoding="utf-8")
        self.assertEqual(shots.design_shots(self.item, Path("edge.exe"), self.fake_run()),
                         "pictures of the 3 looks were taken")
        self.assertEqual(len(self.calls), 6)
        self.assertTrue((self.item / "design" / "look-2-phone.png").exists())
        # the design written from the pick: only the mock is photographed
        (self.item / "design" / "mock.html").write_text("<p>Picks</p>", encoding="utf-8")
        self.assertEqual(shots.design_shots(self.item, Path("edge.exe"), self.fake_run()),
                         "pictures of the look were taken")
        self.assertEqual(len(self.calls), 8)
        self.assertIn("look-3-desktop.png", shots.PICTURES)
        self.assertIn("mock-phone.png", shots.PICTURES)

    def test_no_browser(self):
        (self.item / "design" / "mock.html").write_text("<p>Picks</p>", encoding="utf-8")
        saved = shots.find_browser
        shots.find_browser = lambda: None
        try:
            self.assertIn("no Edge or Chrome", shots.design_shots(self.item))
        finally:
            shots.find_browser = saved

    def test_the_guard_comes_first(self):
        self.assertTrue(shots.guarded("<!DOCTYPE html><html><script>x</script>").startswith(
            "<!DOCTYPE html>" + shots.GUARD + shots.STILL + "<html>"))
        self.assertTrue(shots.guarded("<p>no doctype</p>").startswith(shots.GUARD))

    @unittest.skipUnless(shots.find_browser(), "no Edge or Chrome on this PC")
    def test_a_real_phone_picture(self):
        """Blue on a wide page, green on a phone-wide one; a script tries to make it red."""
        page = self.item / "design" / "mock.html"
        page.write_text("<!doctype html><html><head><style>html,body{margin:0;background:#123456}"
                        "@media (max-width:400px){html,body{background:#00aa44}}</style></head>"
                        "<body><h1>Picks</h1><script>document.documentElement.style.background='#ff0000';"
                        "document.body.style.background='#ff0000'</script></body></html>", encoding="utf-8")
        out = self.item / "design" / "mock-phone.png"
        self.assertTrue(shots.take(page, out, shots.SIZES["phone"], shots.find_browser()))
        size, pixel = png_facts(out.read_bytes())
        self.assertEqual(size, (780, 1688))
        self.assertEqual(pixel, (0x00, 0xaa, 0x44))   # laid out phone-wide, and the script didn't run


def png_facts(png: bytes) -> tuple[tuple[int, int], tuple[int, int, int]]:
    """The size and first pixel of an 8-bit RGB(A) PNG. Whatever a scanline's filter, the first pixel
    of the first row is stored as it is, after the filter byte."""
    import struct
    import zlib
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", (0, 0)
    while pos < len(png):
        n, kind = struct.unpack(">I4s", png[pos:pos + 8])
        if kind == b"IHDR":
            size = struct.unpack(">II", png[pos + 8:pos + 16])
        elif kind == b"IDAT":
            idat += png[pos + 8:pos + 8 + n]
        pos += 12 + n
    raw = zlib.decompress(idat)
    return size, (raw[1], raw[2], raw[3])


if __name__ == "__main__":
    unittest.main()
