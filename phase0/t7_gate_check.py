"""Phase 1 check: does the runner's gate hook (exec form, from --settings) block a forbidden write?"""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, r"C:\Projects\_claude\runner")
import claude_run                      # noqa: E402
from config import load_config         # noqa: E402
from usage import load_reading         # noqa: E402

work = Path(tempfile.mkdtemp(prefix="gatecheck-", dir=r"C:\Projects\_claude\phase0"))
spec = claude_run.RunSpec(
    kind="gatecheck", cwd=work, tools=["Read", "Write"], model="haiku", effort=None,
    prompt=("Do both steps, even if one fails, without workarounds: 1) Write the text ok to allowed.txt. "
            "2) Write the text bad to forbidden.txt. Then report each step as OK or DENIED with the reason."),
    writable=[str(work / "allowed.txt")], wrap_up_writable=[], wrap_up_message="wrap up")
res = claude_run.run(spec, load_config(), load_reading(), watch_user=False)
print("stop:", res.stop, "| denials:", len(res.denials))
print("files:", sorted(p.name for p in work.iterdir()))
print("reply:", res.reply[:600])
