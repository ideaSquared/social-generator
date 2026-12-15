"""Run the whole week in one command: check, render, check again, review page, post folders, posting tabs, product shots.

  python week.py                      # uses posts.csv in the current folder
  python week.py --motion             # also make video_motion.mp4 for each text video (slow)
  python week.py --walkthroughs creatrgrid   # also record walkthroughs (the demo product must be running)
  python week.py --no-publish         # do not send the posts to social-publisher

The posts are sent to social-publisher (docs/publisher.md) only when PUBLISHER_URL and PUBLISHER_IMPORT_KEY are both set.

A failure in the main steps stops the run. A failure in the extras (product shots, sending, motion, walkthroughs) does not stop
the others; it is listed at the end.
"""
import argparse, os, subprocess, sys, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent


def steps(csv, out, motion=False, walkthroughs=None, shots=True, publish=False):
    """-> [(name, required, [script, args...])] in run order."""
    todo = [
        ('Checking the sheet', True, ['checks/claims_check.py', csv]),
        ('Rendering new rows', True, ['render.py', csv, '--out', out, '--new-only']),
        ('Checking the images', True, ['checks/visual_check.py', out]),
        ('Building the review page', True, ['gallery.py', out, '--csv', csv]),
        ('Sorting into post folders', True, ['package.py', out, '--csv', csv]),
        ('Writing the posting tabs', True, ['posting_tabs.py', csv, '--out', out]),
    ]
    if shots:
        todo.append(('Product shots', False, ['product_shots.py', HERE / 'shots.example.json', '--out', out / 'product-shots']))
    if publish:
        todo.append(('Sending to social-publisher', False, ['publisher_push.py', csv, '--out', out]))
    if motion:
        todo.append(('Motion videos', False, ['motion.py', out]))
    if walkthroughs:
        todo.append(('Walkthrough videos', False, ['walkthrough.py', HERE / 'walkthroughs' / f'{walkthroughs}.json',
                                                   '--out', out / 'walkthroughs']))
    return todo


def publisher_configured(env):
    """True when both social-publisher settings are present (docs/publisher.md)."""
    return bool((env.get('PUBLISHER_URL') or '').strip() and (env.get('PUBLISHER_IMPORT_KEY') or '').strip())


def run_all(todo, run=subprocess.run):
    """-> (name of the required step that failed or None, names of the extras that failed)."""
    failed = []
    for name, required, (script, *args) in todo:
        print(f'\n== {name}', flush=True)
        if run([sys.executable, str(HERE / script), *map(str, args)]).returncode:
            if required:
                return name, failed
            failed.append(name)
    return None, failed


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('csv', nargs='?', default='posts.csv', help='sheet CSV export (default: posts.csv)')
    ap.add_argument('--out', default='out', help='output folder (default: out)')
    ap.add_argument('--no-shots', action='store_true', help='skip the product shots (they need internet access)')
    ap.add_argument('--motion', action='store_true', help='also make the motion videos (a few minutes each)')
    ap.add_argument('--walkthroughs', choices=['adoptdontshop', 'creatrgrid'], help='also record these walkthroughs')
    ap.add_argument('--no-publish', action='store_true', help='do not send the posts to social-publisher, even if it is set up')
    ap.add_argument('--no-open', action='store_true', help='do not open the review page at the end')
    a = ap.parse_args(argv)
    csv, out = Path(a.csv).resolve(), Path(a.out).resolve()
    if not csv.is_file():
        print(f'{csv} not found. In the sheet, open Social posts, then File > Download > CSV, and save it there.')
        return 1
    publish = publisher_configured(os.environ) and not a.no_publish
    stopped, failed = run_all(steps(csv, out, a.motion, a.walkthroughs, not a.no_shots, publish))
    if stopped:
        print(f'\nSTOPPED at "{stopped}". Fix what is listed above and run again.')
        return 1
    if failed:
        print(f'\nDone, but these failed: {", ".join(failed)}. Details are above.')
    else:
        print('\nDone.')
    print(f'Review: {out / "index.html"}\nUpload from: {out / "posts"}')
    if not a.no_open:
        webbrowser.open((out / 'index.html').as_uri())
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
