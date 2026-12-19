# GoodEarth home pages

One finished page per home. Static HTML, CSS and JS: no server code, no database, no build step to host.

## G-304, Malhar Cadence
- `g-304/` is the finished page, exactly what is live. Open `g-304/index.html`, or host the folder as it is.
- Live reference: https://40two.in/p/cadence/home-g-304/ (temporary host). Final host: the GoodEarth website / sales dashboard.
- About 25 MB. One video (`img/hero.mp4`). Fonts (Gambetta, Switzer) load from api.fontshare.com; the page falls back to system fonts without it.

## Fixing a bug
1. Small fixes (text, layout, CSS, script): edit the files in `g-304/` directly, commit, push. The host pulls the folder.
2. Picture changes: the original masters (about 2 GB) are in the GoodEarth Google Drive, project-cadence folder, not here. Replace the picture, then rebuild.

## Rebuilding from source (needs the masters from Drive)
`source/` holds the build code (`pipeline/build_page.py`), the page template (`web/template/`), the page's content (`homes/g-304/page.json`) and the wall figure. Run `python pipeline/build_page.py homes/g-304` from a checkout that also has the masters in place. Rules for all homes: `source/RULES.md`.

## Not in this repo
Masters and renders (Google Drive), any keys or tokens.
