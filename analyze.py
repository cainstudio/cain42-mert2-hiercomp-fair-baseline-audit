"""usage: analyze.py learned.jsonl baselines.jsonl hiercomp_tasks.jsonl hiercomp_summary.jsonl. Rescores everything, then runs the planned tests."""
import sys, json, random, math, collections
from interp import *
X = collections.defaultdict(dict); bad = lab = n = 0; OV = {}
for f in sys.argv[1:3]:
    for l in open(f):
        r = json.loads(l); pr, k, ov, w = tasks(r['domain'], r['seed'])[r['task_id']]; p = r['expanded_ast']; n += 1
        if not p: mine = 0
        else: y = [run(F[r['domain']], parse(p), e) == v for e, v in pr]; mine = 1 if all(y) else -1; bad += not all(y[:k])
        bad += mine != r['status']; lab += w; r['ov'] = ov; X[r['domain'], r['arm'], r['seed']][r['task_id']] = r
print(f'MERT-2: {n} rows rescored, {bad} verdict mismatches, {lab} label mismatches')
def total(R): return sum(r['search_ops'] for r in R.values()) + next(iter(R.values()))['disc']
def limit(R, t):  # largest common per-task limit whose total, with the arm's own discovery cost, stays within t
    t -= next(iter(R.values()))['disc']; lo, hi = 0, next(iter(R.values()))['budget']
    while lo < hi:
        m = (lo + hi + 1) // 2
        if sum(min(r['search_ops'], m) for r in R.values()) <= t: lo = m
        else: hi = m - 1
    return lo
def stat(f):
    k = list(f.values()); g = random.Random(7); o = sorted((lambda z: sum(map(sum, z)) / sum(map(len, z)))([g.choice(k) for _ in k]) for _ in range(5000)); v = [sum(q) / len(q) for q in k]
    w, l = sum(x > 1e-12 for x in v), sum(x < -1e-12 for x in v); p = min(1., 2 * sum(math.comb(w + l, i) for i in range(min(w, l) + 1)) / 2 ** (w + l)) if w + l else 1.
    return sum(map(sum, k)) / sum(map(len, k)), o[125], o[4874], w, l, p
def con(d, a, b, mode, new=False):
    f = collections.defaultdict(list); ra = rb = n = 0; lims = []; ta = tb = 0
    for s in sorted(k[2] for k in X if k[:2] == (d, a)):
        A, C = X[d, a, s], X[d, b, s]; c = limit(C, total(A) if mode == 'total' else total(A) - next(iter(A.values()))['disc']) if mode in ('total', 'free') else max(3000, round(total(A) / len(A))) if mode == 'rule' else 10 ** 9
        lims.append(c); ta += total(A); tb += sum(min(r['search_ops'], c) for r in C.values()) + next(iter(C.values()))['disc']
        for t, r in A.items():
            if new and r['ov']: continue
            x = r['status'] == 1; y = C[t]['status'] == 1 and C[t]['search_ops'] <= c; f[r['family']].append(x - y); ra += x; rb += y; n += 1
    return (*stat(f), ra / n, rb / n, n, ta / tb)
def show(c): return f'{c[6]:.1%} vs {c[7]:.1%}: {c[0]:+.3f} [{c[1]:+.3f}, {c[2]:+.3f}] families {c[3]}W/{c[4]}L p {c[5]:.3g} | operations {c[9]:.2f}x' + f' n={c[8]}'
H = collections.defaultdict(dict); S = {}; bad = n = 0
for l in open(sys.argv[3]):
    r = json.loads(l)
    if r['dom'] == 'BOOL4': v, f = boolscore(r); bad += (v, f) != (bool(r['found_vis']), bool(r['solved'])); n += 1
    H[r['dom'], r['arm']][r['seed'], r['task_idx']] = r
for l in open(sys.argv[4]): r = json.loads(l); S[r['dom'], r['arm'], r['seed']] = r['total_ops']
print(f'HIERCOMP-1: {n} Boolean rows rescored, {bad} mismatches')
def hcon(d, a, b):
    f = collections.defaultdict(list); A, B = H[d, a], H[d, b]
    for k, r in A.items(): f[r['fam']].append(r['solved'] - B[k]['solved'])
    q = lambda z: sum(v for k, v in S.items() if k[:2] == (d, z)); m = len(A)
    return (*stat(f), sum(r['solved'] for r in A.values()) / m, sum(r['solved'] for r in B.values()) / m, m, q(a) / q(b))
Z = [('M1 text', con('StrEditDSL', 'MERT2', 'DEDUP', 'total')), ('M2 grids', con('Grid2DDSL', 'MERT2', 'DEDUP', 'total')), ('M3 logic', con('LogicCircDSL', 'MERT2', 'DEDUP', 'total')),
     ('M4 arithmetic', con('ModArithDSL', 'MERT2', 'DEDUP', 'total')), ('M5 logic, MERT-2 vs V13', con('LogicCircDSL', 'MERT2', 'V13', 'asis')), ('M6 arithmetic, MERT-2 vs V13', con('ModArithDSL', 'MERT2', 'V13', 'asis')),
     ('C1 HIERCOMP G4 vs equal-ledger', hcon('BOOL4', 'G4_META_EVAL', 'OE_EQ_LEDGER_G4')), ('C2 HIERCOMP one round vs equal-ledger', hcon('BOOL4', 'G2_R1', 'OE_EQ_LEDGER_G4'))]
o = sorted(range(8), key=lambda i: Z[i][1][5]); hp = {}; mx = 0
for k, i in enumerate(o): mx = max(mx, min(1, Z[i][1][5] * (8 - k))); hp[i] = mx
print('\nPLANNED')
for i, (z, c) in enumerate(Z): print(f"  {z}: {show(c)} | Holm p {hp[i]:.4g} => {'SUPPORTED' if c[0] >= .05 and c[1] > 0 and hp[i] < .05 else 'REVERSED' if c[2] < 0 else 'NOT SUPPORTED'}")
print('\nSECONDARY, no verdicts')
for d in ('StrEditDSL', 'Grid2DDSL', 'LogicCircDSL', 'ModArithDSL'):
    print(f"  {d}: MERT2 vs DEDUP, per-task limit rule of MERT-2: {show(con(d, 'MERT2', 'DEDUP', 'rule'))}")
    print(f"  {d}: MERT2 vs DEDUP, learning not charged:        {show(con(d, 'MERT2', 'DEDUP', 'free'))}")
    print(f"  {d}: MERT2 vs DEDUP, equal total, new formulas:    {show(con(d, 'MERT2', 'DEDUP', 'total', True))}")
    print(f"  {d}: MERT2 vs LAWS (no library), equal total:      {show(con(d, 'MERT2', 'LAWS', 'total'))}")
    print(f"  {d}: MERT2 vs V13, new formulas:                   {show(con(d, 'MERT2', 'V13', 'asis', True))}")
for d, a, b in [('BOOL4', 'G4_META_EVAL', 'G2_R1'), ('BOOL4', 'G2_R1', 'G1_ALG'), ('BOOL4', 'G2_R1', 'HAND_BASELINE'), ('BOOL4', 'G2_R1', 'RANDOM_LIB'), ('REG8', 'G6_ZERO_SHOT', 'OE_EQ_LEDGER_G6'), ('SEQ1D', 'G6_ZERO_SHOT', 'OE_EQ_LEDGER_G6')]: print(f'  {d} {a} vs {b}: {show(hcon(d, a, b))}')
