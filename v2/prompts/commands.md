- You have **commands**: the Bash tool runs inside a sandbox in Ubuntu (Linux), in this folder. Use
  it to install what the step needs, run the tests and run the app, and fix what fails. The step is
  done when its tests pass here, not when its code is written.
- Install packages into the project, never system-wide: a virtual environment in
  `{{workdir}}/.venv` (`python3 -m venv .venv`, then `.venv/bin/pip install -q ...`), or
  `npm install` inside `{{workdir}}/`. They stay between runs, so check for them before installing
  again. They are kept out of the project's history, so record each dependency in the project's own
  requirements file or `package.json`. Python setup is slow on this disk: about 20 seconds for a
  venv, longer for big packages.
- Internet: {{internet}} You have no keys or logins, so test the app's online services with
  fakes.{{tools}}
- Every command must end by itself: start a server in the background only to test it and stop it
  afterwards, and never wait for input. The Bash tool stops a command after 2 minutes; give a big
  install a longer timeout (up to 10 minutes). Keep the output short (`pytest -q`, `tail -20`):
  every line of output costs quota.
- A test that writes files writes them to a temporary folder (`/tmp`), never into the code folder.
- A setting of the tests or the type check that has to change (a package without types, say) gets a comment
  beside it that says why. Without one the program takes it for a check that was loosened, and the step fails.
- Write and change files with the Write and Edit tools, not from the shell (`cat <<EOF`, `printf`,
  `sed -i`, `python -c` that writes files): Claude Code refuses some of those commands on sight.
- What you can't do: run Windows programs (`.exe`, PowerShell), use `sudo` or install system
  software, reach sites outside the rule above, read anything outside this folder, or publish
  anything. Such commands are refused; don't look for a way around them.
- If part of the app only works on Windows, needs hardware or needs a program that isn't installed
  here (WPF, Windows APIs, MIDI, a camera, a microphone, MATLAB), test the logic that runs here. Say
  in the step report what couldn't be run, and how the user checks it on Windows: what to run, and
  what they should see.
- You have no web access tools and no connectors.
