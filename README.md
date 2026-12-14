# Idea thinkerer

Turns Claude quota you would otherwise lose into finished work.

A Claude subscription's usage resets every 5 hours, and whatever is left before a reset is gone.
Idea thinkerer spends that leftover on work you approved:

1. You drop ideas into a local web page.
2. Claude writes a proposal for each one, and you approve, reject or comment.
3. Approved work is planned, then built step by step while you're away. Opus writes the plan and
   each step's brief, and Sonnet writes the code.
4. You take the finished result. It stops to ask you only where your answer matters.

It can also work on projects you already have. It keeps per-module audits and a map of each
project's parts, and you can file requests on the project's page. It works on its own copy of each
project and changes your folder only when you press *Update my folder*.

## How it stays out of your way

- Runs start in the last hour before a 5-hour reset, and only once you've been away from Claude for
  20 minutes. (A whole-project build you start yourself may also run earlier, up to 30% of a
  window.)
- A run wraps up at 85% of the window and is stopped at 88%.
- A weekly pace line keeps the whole week under 98%.
- Build steps run inside Claude Code's sandbox in WSL2 Ubuntu.

All of these limits are settings in `config.toml`.

## Requirements

- Windows 11, Python 3.11 or newer (standard library only; tested on 3.13), and git
- [Claude Code](https://claude.com/claude-code), signed in with a Claude subscription
- For build steps: WSL2 with Ubuntu 24.04 and Claude Code installed inside it (or set
  `build_steps = false` under `[ubuntu]` in `config.toml`)
- Optional: a Gemini review of each plan (`runner\council.py`, opt-in per item)

## Running it

```powershell
python runner\webui.py                 # the app, at http://127.0.0.1:8710
python runner\idle_runner.py --dry-run # what a run would do now, without calling Claude
python runner\schedule.py install      # the Windows scheduled task that starts runs every 15 minutes
```

To let it work on your own projects, copy `projects.example.toml` to `projects.toml` and list them.

Tests: `python -m unittest discover -s tests`, from `runner\`.

Home's two looks, The loop and Tonight, are written in TypeScript (`runner\web\src\home`); after
changing them, run `npm install` once and then `npm run build` in `runner\web` (any Node, Ubuntu's
included). The compiled `.js` in `runner\static\home` is committed, so running the app needs no Node.

## Documents

- [PRODUCT.md](PRODUCT.md): what the app is and how its interface works
- [SPEC.md](SPEC.md): the agreed design, in detail
- [DESIGN-NOTES.md](DESIGN-NOTES.md) and [design/](design/): the looks and how they were chosen

This is a personal project, built with Claude Code and shaped around one person's Windows PC, so
some paths and defaults (such as `C:\Projects`) will need changing elsewhere.

## License

[PolyForm Noncommercial 1.0.0](LICENSE.md): free for personal, hobby, research and educational
use; commercial use is not allowed without the author's permission.
