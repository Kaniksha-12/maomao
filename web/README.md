# Pramaan web UI

Static front end for the offline document authenticity checker. No build step, no
dependencies, no network calls: three files, all plain HTML, CSS and JS.

```
web/
  index.html    markup for every section
  styles.css    design tokens, layout, responsive rules
  verdict.js    sample verdict data + the render helpers the demo uses
  app.js        nav, tabs, demo runner, counters, accordion
```

## Run it on Windows

Option 1, double-click: open `index.html` in Edge or Chrome. Everything works from
the file system, including the demo check.

Option 2, local server (use this if anything looks off in a browser that blocks
local file scripts):

1. Open PowerShell or Command Prompt in the repo folder.
2. `cd web`
3. `python -m http.server 5500`
4. Open `http://localhost:5500` in your browser.
5. Press `Ctrl+C` in the terminal to stop the server.

## Notes

- The demo on the hero console is illustrative. The verdict data lives in
  `verdict.js` as `SAMPLE`; swap it for real checker output and the panels render
  the same way.
- Layout is built for 1440 wide and 390 wide. It works as a marketing page and as
  a reference for the app screen.
- Copy uses no em dashes on purpose.
