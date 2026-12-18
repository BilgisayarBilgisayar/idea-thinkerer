import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import banana  # noqa: E402

PAGE = "<!doctype html><html><body><div><main>Home</main></div></body></html>"
EMOJI = "\U0001F34C"


class BananaTest(unittest.TestCase):
    def setUp(self):
        banana._here.clear()

    tearDown = setUp

    def test_most_seconds_bring_no_banana(self):
        self.assertFalse(banana.roll(lambda: 0.5))
        self.assertEqual(banana.wear(PAGE), PAGE)

    def test_one_in_a_million(self):
        self.assertFalse(banana.roll(lambda: banana.CHANCE))         # right on the line: not yet
        self.assertTrue(banana.roll(lambda: banana.CHANCE / 2))

    def test_it_stays_until_restart(self):
        banana.roll(lambda: 0.0)
        self.assertTrue(banana.roll(lambda: 0.99))                  # a later unlucky second changes nothing
        self.assertTrue(banana.here())

    def test_one_banana_inside_the_body(self):
        banana.roll(lambda: 0.0)
        page = banana.wear(PAGE)
        self.assertEqual(page.count(EMOJI), 1)
        self.assertTrue(page.endswith(EMOJI + "</div></body></html>"))
        self.assertTrue(banana.wear("no body at all").endswith(banana.BANANA))

    def test_large_and_out_of_the_way(self):
        """Issue #2 asks for a *large* banana; the app under it must keep working."""
        for part in ("font-size:70vmin", "position:fixed", "pointer-events:none", 'aria-hidden="true"'):
            self.assertIn(part, banana.BANANA)

    def test_no_script_for_the_csp_to_block(self):
        self.assertNotIn("<script", banana.BANANA.lower())

    def test_watch_stops_once_it_comes(self):
        rolls = iter([0.5, 0.5, 0.0])
        banana.watch(rng=lambda: next(rolls), tick=0)               # a fourth roll would raise StopIteration
        self.assertTrue(banana.here())

    def test_watch_stops_when_asked(self):
        stop = threading.Event()
        stop.set()
        banana.watch(stop, rng=lambda: 0.5, tick=0)
        self.assertFalse(banana.here())


if __name__ == "__main__":
    unittest.main()
