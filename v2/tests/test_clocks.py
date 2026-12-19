"""A gate (RECIPE 11): a file's time is compared only with the real clock.

The catch log holds this mistake three times (step 02's lock, the G2 check's M8 and S13): an injected clock, which
tests fix at one moment, compared with a file's modification time, which the OS sets from the real one. Every line
of v2\\thinkerer\\ that reads `st_mtime` must compare it with `time.time()` on that line, or say on that line, in a
`# real time:` comment, why the other side is a real time.
"""
import support  # noqa: F401

import re
import unittest

CODE = support.CODE / "thinkerer"
READS = re.compile(r"\.st_mtime\b(?!_ns)")
OK = ("time.time()", "# real time:")


def problems(text: str, name: str) -> list[str]:
    return [f"{name}:{n}: {line.strip()}" for n, line in enumerate(text.splitlines(), 1)
            if READS.search(line) and not any(mark in line for mark in OK)]


class FileTimesUseTheRealClock(unittest.TestCase):
    def test_every_file_time_is_compared_with_the_real_clock(self):
        found: list[str] = []
        for path in sorted(CODE.rglob("*.py")):
            found += problems(path.read_text(encoding="utf-8"), str(path.relative_to(CODE)))
        self.assertEqual(found, [], "compare a file's st_mtime with time.time(), or say why with '# real time:'")

    def test_the_scan_sees_a_comparison_with_an_injected_clock(self):
        self.assertEqual(len(problems("old = now - p.stat().st_mtime > 60\n", "t")), 1)
        self.assertEqual(len(problems("old = ctx.clock() - info.st_mtime\n", "t")), 1)
        self.assertEqual(problems("old = time.time() - p.stat().st_mtime\n", "t"), [])
        self.assertEqual(problems("x = r - p.stat().st_mtime  # real time: r is time.time()\n", "t"), [])
        self.assertEqual(problems("os.utime(dst, ns=(st.st_atime_ns, st.st_mtime_ns))\n", "t"), [])


if __name__ == "__main__":
    unittest.main()
