# Task: say what this app should become

Today is {{date}}. You are in the folder of this approved proposal. Nothing is
built yet: the app will be made in `{{workdir}}\`.
{{attachments}}
The user approved the proposal: you and they agree on what the app is for and what it does. Before
the plan is written, they want your opinion on what it should become. It can end as one or more of:

- **page**: a page on this PC. Either one `.html` file that opens by a double click, with nothing to
  install (for an app that needs nothing from the PC but a browser), or a small local server and a page
  in the browser, at http://127.0.0.1:<port> (how the idea thinkerer itself works), which the phone can't
  reach unless the PC and the phone share a network and the user opens it up.
- **windows**: a Windows program (.exe): built in Ubuntu with .NET (one self-contained file;
  Avalonia for windows) or Go for small tools; not Python. The user starts it by double-clicking
  it. It can't be run while it is built, so its screens are tried by the user by hand.
- **android**: an Android app (.apk) for the user's phone: Kotlin with Jetpack Compose, or a web app
  wrapped with Capacitor when it should also be a page. The build tries it in an Android emulator.
  The user installs it by hand (debug-signed, "install unknown apps" allowed). No Play Store.

The user's profile, with their phone and how they work:

{{about_me}}

1. Read `PROPOSAL.md` (the user's lines under "Your notes" override the rest).
2. Think about where and when the user will actually use this: at the desk, on the go, once a day,
   in short bursts, with files on the PC, with the camera or notifications, offline, shared with
   other people. Pick what serves that best, not what is easiest to build. More than one only when
   each one earns its place (for example a phone app plus a page on the PC for long edits), and
   say what the second one adds.
3. Write `FORM.md`, about 30 to 60 lines, in plain words for the user:

```markdown
# What you get: <the app's name>

Pick: <one or more of: page, windows, android>

<Two or three sentences: what you would make and the main reason, from how the user will use it.>

## The three ways, for this app
### A page on this PC
<What using it would be like for this app; what it could and couldn't do; what it would take.>
### A Windows program
<The same.>
### An Android app for your phone
<The same. Name what the phone adds (camera, notifications, always with you) or costs.>

## What would change my mind
<One to three things the user might say that would make another choice better.>
```

4. Write nothing else: no plan, no code, no other file.
