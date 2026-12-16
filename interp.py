"""Separately written interpreter for the languages (first used in the V13 audit; arithmetic and Boolean circuits added here).
Task inputs come from V13's frozen generator; every expected output is recomputed here from the reference program."""
import sys, json, re
sys.path.insert(0, 'mert2/engine')
import domains as D
def tk(s): return [t for t in re.split(r'[\s,;:_\-/|@]+', s) if t]
def ws(s, r): return re.sub(r'\s+', r, s.strip())
def keep(f): return lambda s: ''.join(filter(f, s))
def nth(i): return lambda s: (tk(s) or [''])[i]
J = lambda m: lambda a, b: (a + m + b)[:80] if len(a) + len(b) > 80 else a + m + b
S = dict(trim=str.strip, lower=str.lower, upper=str.upper, rev=lambda s: ''.join(reversed(s)), swapcase=str.swapcase, cap=str.capitalize,
  collapse_ws=lambda s: ws(s, ' '), digits=keep(str.isdigit), alpha=keep(str.isalpha), alnum=keep(str.isalnum),
  strip_punct=lambda s: re.sub(r'[^A-Za-z0-9\s]', ' ', s), first_tok=nth(0), last_tok=nth(-1), drop_first_tok=lambda s: ' '.join(tk(s)[1:]),
  to_dash=lambda s: ws(s, '-'), to_under=lambda s: ws(s, '_'), init_char=lambda s: s.strip()[:1], tail_char=lambda s: s[1:],
  join_u=J('_'), join_d=J('-'), join_s=J(' '), cat=J(''))
T = lambda g: tuple(zip(*g)); H = lambda g: tuple(r[::-1] for r in g); V = lambda g: g[::-1]
def cells(g): return [(r, c) for r, R in enumerate(g) for c, v in enumerate(R) if v]
def box(g): p = cells(g); R = [r for r, _ in p]; C = [c for _, c in p]; return min(R), max(R), min(C), max(C)
def mode(g): v = [x for R in g for x in R if x]; return max(set(v), key=v.count) if v else 1
def mp(g, f): return tuple(tuple(f(r, c, v) for c, v in enumerate(R)) for r, R in enumerate(g))
def crop(g):
    if not cells(g): return g
    a, b, c, d = box(g); return tuple(R[c:d + 1] for R in g[a:b + 1])
def left(g): return tuple(tuple([v for v in R if v] + [0] * R.count(0)) for R in g)
def fill(g):
    if not cells(g): return g
    a, b, c, d = box(g); m = mode(g); return mp(g, lambda r, k, v: v or (m if a <= r <= b and c <= k <= d else 0))
def outline(g):
    P = set(cells(g)); return mp(g, lambda r, c, v: 0 if {(r-1, c), (r+1, c), (r, c-1), (r, c+1)} <= P else v)
def big(g):
    todo, best = cells(g), set(); seen = set()
    for p in todo:
        if p in seen: continue
        comp, fr = {p}, [p]
        while fr:
            r, c = fr.pop()
            for q in ((r-1, c), (r+1, c), (r, c-1), (r, c+1)):
                if q in set(todo) and q not in comp: comp.add(q); fr.append(q)
        seen |= comp
        if len(comp) > len(best): best = comp
    return mp(g, lambda r, c, v: v if (r, c) in best else 0)
def two(f): return lambda a, b: a if (len(a), len(a[0])) != (len(b), len(b[0])) else tuple(tuple(map(f, x, y)) for x, y in zip(a, b))
G = dict(rot90=lambda g: T(V(g)), rot180=lambda g: H(V(g)), rot270=lambda g: V(T(g)), flip_h=H, flip_v=V, transpose=T, anti_tr=lambda g: T(H(V(g))),
  crop_nz=crop, invert_nz=lambda g: (lambda m: mp(g, lambda r, c, v: 0 if v else m))(mode(g)), grav_left=left,
  grav_down=lambda g: T(tuple(tuple([0] * R.count(0) + [v for v in R if v]) for R in T(g))),
  fill_bbox=fill, outline_nz=outline, recolor1=lambda g: mp(g, lambda r, c, v: int(v != 0)), largest_cc=big, shift_r=lambda g: tuple(R[-1:] + R[:-1] for R in g),
  overlay=two(lambda x, y: x or y), xor_nz=two(lambda x, y: 0 if x and y else x or y), mask_nz=two(lambda x, y: x if y else 0))
L = dict(NOT=lambda x: int(not x), AND=lambda x, y: int(x and y), OR=lambda x, y: int(x or y), XOR=lambda x, y: int(x != y), NAND=lambda x, y: int(not (x and y)),
  NOR=lambda x, y: int(not (x or y)), IMP=lambda x, y: int(y or not x))
P = dict(has_digit=lambda x: any(map(str.isdigit, x)), has_at=lambda x: '@' in x, has_dash=lambda x: '-' in x, has_slash=lambda x: '/' in x,
  starts_upper=lambda x: x.strip()[:1].isupper(), len_gt_8=lambda x: len(x.strip()) > 8, is_square=lambda g: len(g) == len(g[0]),
  has_c2=lambda g: 2 in sum(g, ()), has_c3=lambda g: 3 in sum(g, ()), dense_half=lambda g: 2 * len(cells(g)) >= len(g) * len(g[0]), wide=lambda g: len(g[0]) > len(g))
q_ = lambda v: max(-10000, min(10000, v))
M = dict(neg=lambda a: -a, abs=abs, sq=lambda a: q_(a ** 2), dbl=lambda a: q_(a + a), inc=lambda a: q_(a + 1), dec=lambda a: q_(a - 1), mod5=lambda a: a - 5 * (a // 5),
  add=lambda a, b: q_(a + b), sub=lambda a, b: q_(a - b), mul=lambda a, b: q_(a * b), max=lambda a, b: max(a, b), min=lambda a, b: min(a, b), absd=lambda a, b: max(a - b, b - a))
F = {'ModArithDSL': M, 'StrEditDSL': S, 'Grid2DDSL': G, 'LogicCircDSL': L}
def parse(s):
    st = [[]]
    for t in re.findall(r'[()]|[^\s()]+', s):
        if t == '(': st.append([])
        elif t == ')': x = st.pop(); st[-1].append(x)
        else: st[-1].append(t)
    return st[0][0]
def run(f, n, e):
    if isinstance(n, str): return e[n]
    if n[0] == 'if': return run(f, n[2] if P[n[1]](e['x']) else n[3], e)
    return f[n[0]](*[run(f, c, e) for c in n[1:]])
SYM = {'add', 'mul', 'max', 'min', 'absd', 'AND', 'OR', 'XOR', 'NAND', 'NOR'}
def canon(n):
    if isinstance(n, str): return n
    c = [canon(x) for x in n[1:]]
    return '(' + ' '.join([n[0]] + (sorted(c) if n[0] in SYM else c)) + ')'
def tasks(d, s, C={}, doms={'StrEditDSL': D.STR_EDIT_DOMAIN, 'Grid2DDSL': D.GRID_2D_DOMAIN, 'LogicCircDSL': D.LOGIC_CIRC_DOMAIN, 'ModArithDSL': D.MOD_ARITH_DOMAIN}):
    """task id -> (inputs with my own expected outputs, number shown, formula also practised, labels that differ from the generator's)"""
    if (d, s) not in C:
        X, Y = doms[d].generate_procedural(seed=s, n_per_fam=2); known = {canon(parse(t.ref_program)) for t in X}; m = {}
        for t in Y + doms[d].hand_authored_tasks():
            q = parse(t.ref_program); a = t.train + t.hidden; pr = [(e, run(F[d], q, e)) for e, _ in a]
            m[t.task_id] = (pr, len(t.train), canon(q) in known, sum(x[1] != y[1] for x, y in zip(pr, a)))
        C[d, s] = m
    return C[d, s]
def boolrow(i): return {'x0': i & 1, 'x1': i >> 1 & 1, 'x2': i >> 2 & 1, 'x3': i >> 3 & 1, '0': 0, '1': 1}
B4 = {'not': lambda a: 1 - a, 'and': lambda a, b: a & b, 'or': lambda a, b: a | b}
def boolscore(r):
    """recomputes (fits the visible rows, right on all 16 rows) for a Boolean-circuit row"""
    if not r['expr']: return False, False
    p = parse(r['expr']); t = int(r['tgt'], 16); ok = [run(B4, p, boolrow(i)) == (t >> i & 1) for i in range(16)]
    return all(ok[i] for i in range(16) if r['vis_mask'] >> i & 1), all(ok)
