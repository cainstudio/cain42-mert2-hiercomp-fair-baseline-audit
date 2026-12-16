"""Reruns MERT-2's and V13's versions with MERT-2's own unchanged engine. usage: learned.py first last out.jsonl"""
import sys, json, gc; sys.path.insert(0, 'engine')
from domains import *; from mert2_engine import *
from domains import STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN
out = open(sys.argv[3], 'w'); B = 3000
def arm(d, n, s, T, alg, lib, binv, disc):
    for t in T:
        r = synthesize_task(d, t, op_budget=B, alg=alg, lib=lib, evaluator=None, use_oe=True, use_unary_inv=True, use_binary_inv=binv)
        out.write(json.dumps(dict(domain=d.name, arm=n, seed=s, task_id=t.task_id, family=t.family, status=r.status, expanded_ast=r.expanded_ast_str, search_ops=r.search_ops, disc=disc, budget=B), separators=(',', ':')) + '\n')
for s in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
    for d in (STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN):
        L, T = d.generate_procedural(seed=s, n_per_fam=2); T = T + d.hand_authored_tasks()
        a = discover_algebraic_laws(d, discover_binary_inverses=False); l, _ = mine_improved_library(d, L, B, a, use_binary_inv=False)
        arm(d, 'V13', s, T, a, l, False, a.discovery_ops + l.discovery_ops)
        a = discover_algebraic_laws(d, discover_binary_inverses=True); l, _ = mine_improved_library(d, L, B, a, use_binary_inv=True)
        arm(d, 'MERT2', s, T, a, l, True, a.discovery_ops + l.discovery_ops)
    out.flush(); gc.collect(); print(s, flush=True)
