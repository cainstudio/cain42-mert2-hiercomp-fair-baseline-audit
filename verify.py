"""Hashes, rescoring and every published number. Standard library only."""
import gzip, hashlib, os, re, shutil, subprocess, sys, tempfile
os.chdir(os.path.dirname(os.path.abspath(__file__))); bad = 0
def say(ok, m):
    global bad; bad += not ok; print('PASS' if ok else 'FAIL', m)
for f in ('MANIFEST.sha256', 'FROZEN.sha256'): L = [l.rstrip('\n').split('  ', 1) for l in open(f)]; say(all(hashlib.sha256(open(p, 'rb').read()).hexdigest() == h for h, p in L), f'{f}: {len(L)} files match')
with tempfile.TemporaryDirectory() as t:
    N = ('learned', 'baselines', 'hc_tasks', 'hc_summary')
    for n in N:
        with gzip.open(f'results/{n}.jsonl.gz', 'rb') as a, open(f'{t}/{n}', 'wb') as b: shutil.copyfileobj(a, b)
    o = subprocess.run([sys.executable, '-B', 'analyze.py'] + [f'{t}/{n}' for n in N], capture_output=True, text=True).stdout
say(o.count(' 0 verdict mismatches, 0 label mismatches') == 1 and 'rescored, 0 mismatches' in o, 'every verdict rescored with the separate interpreter'); say(o == open('results/analysis.txt').read(), 'analysis reproduces exactly')
R = open('README.md').read().replace('*', ''); f = lambda x: f'{100 * float(x):+.1f}'
for l in o.split('SECONDARY')[0].splitlines() + [l for l in o.splitlines() if 'LAWS' in l]:
    m = re.search(r'([\d.]+%) vs ([\d.]+%): (\S+) \[(\S+), (\S+)\] families (\d+)W/(\d+)L', l)
    if m: w = [m[1], m[2], f'{f(m[3])} [{f(m[4])}, {f(m[5])}]'] + ([] if 'LAWS' in l else [f'{m[6]} / {m[7]}']); say(' | '.join(w) in R, 'README: ' + l.strip()[:60])
print('OVERALL', 'FAIL' if bad else 'PASS'); sys.exit(bool(bad))
