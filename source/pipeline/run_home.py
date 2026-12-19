"""Run the free steps for one home, in order: extract, shell, design check, and plain renders if asked.

usage: .venv/bin/python pipeline/run_home.py homes/<home> [--shots id,id | --all-shots] [--scratch <folder>] [--survey <plan.dxf>]

  --survey <plan.dxf>   only print what the drawing holds (layers, room labels, extent), for the hand trace. Needs no home folder.
  --shots id,id         after the check, plain-render these cameras from shots.json
  --all-shots           after the check, plain-render every camera in shots.json
  --scratch <folder>    dry run: copy the home's hand-filled files into <folder>/<home> and run there, so nothing in the home's
                        own folder is written. Use it to try a script change against a finished home.

Nothing here costs credits, calls an AI or publishes. It stops at the first step that fails and says which.
Blender: /Applications/Blender.app, or the path in the BLENDER environment variable.
"""
import os, shutil, subprocess, sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PY = sys.executable
BLENDER = os.environ.get('BLENDER', '/Applications/Blender.app/Contents/MacOS/Blender')
HAND_FILES = ('trace.json', 'heights.json', 'shots.json', 'furniture.json', 'sections.json')


def step(n, title, cmd, log=None):
    print(f"\n== {n}. {title}\n   {' '.join(str(c) for c in cmd)}", flush=True)
    if log:                                       # Blender prints thousands of lines: keep them in a file, show the end
        with open(log, 'w') as f: r = subprocess.run(cmd, cwd=REPO, stdout=f, stderr=subprocess.STDOUT)
        print(''.join(open(log).readlines()[-12:]), end='')
        print(f"   full log: {log}")
    else: r = subprocess.run(cmd, cwd=REPO)
    if r.returncode: raise SystemExit(f"\nSTOPPED at step {n} ({title}).")


def main(argv):
    if '--survey' in argv:
        return step(0, 'what the drawing holds', [PY, 'pipeline/extract_shell.py', '--survey', argv[argv.index('--survey') + 1]])
    if not argv or argv[0].startswith('--'): raise SystemExit(__doc__)
    home = (REPO / argv[0]).resolve() if not Path(argv[0]).is_absolute() else Path(argv[0])
    if not home.is_dir(): raise SystemExit(f"STOPPED: no folder {home}. Make the home's folder and copy kit/templates/home-blank/ into it.")
    if '--scratch' in argv:
        dst = Path(argv[argv.index('--scratch') + 1]).expanduser().resolve() / home.name; dst.mkdir(parents=True, exist_ok=True)
        if home.resolve() in (dst, *dst.parents): raise SystemExit('STOPPED: the scratch folder is inside the home folder.')
        for f in HAND_FILES:
            if (home / f).exists(): shutil.copy2(home / f, dst / f)
        print(f"dry run: {home} -> {dst} (the home's own folder is not written)"); home = dst
    step(1, 'extract the shell from the drawing and the trace', [PY, 'pipeline/extract_shell.py', home])
    step(2, 'build the shell and its check renders', [BLENDER, '-b', '--python', 'pipeline/build_shell.py', '--', home], home / 'build_shell.log')
    step(3, 'design check against the drawing', [PY, 'pipeline/design_check.py', home])
    if '--shots' in argv or '--all-shots' in argv:
        cmd = [BLENDER, '-b', '--python', 'pipeline/build_shell.py', '--', home, '--shots']
        if '--shots' in argv: cmd += ['--only', argv[argv.index('--shots') + 1]]
        step(4, 'plain renders', cmd, home / 'build_shell_shots.log')
    print(f"\nFree steps done for {home.name}. Next are by hand: look at check/plan_overlay.png and check/design_check.json, then the plain renders go to Prashanth for framing (sitting 1).")


if __name__ == '__main__':
    main(sys.argv[1:])
