"""Fair baselines, each searched once to a high limit with storage caps raised (UNCAPPED.diff). First-fit search makes the result at any lower
limit exactly readable from that run. DEDUP: duplicate removal only. LAWS: plus the laws and inverses MERT-2 discovers, but no learned library.
usage: baselines.py first last out.jsonl"""
import sys, json, gc; sys.path.insert(0, 'uncapped')
from mert2_engine import *
from domains import STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN
out = open(sys.argv[3], 'w'); MAX = 60000
for s in range(int(sys.argv[1]), int(sys.argv[2]) + 1):
    for d in (STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN):
        _, T = d.generate_procedural(seed=s, n_per_fam=2); T = T + d.hand_authored_tasks(); a = discover_algebraic_laws(d, discover_binary_inverses=True)
        for n, alg, inv, disc in (('DEDUP', None, False, 0), ('LAWS', a, True, a.discovery_ops)):
            for t in T:
                r = synthesize_task(d, t, op_budget=MAX, alg=alg, lib=None, evaluator=None, use_oe=True, use_unary_inv=inv, use_binary_inv=inv, max_cost=12)
                out.write(json.dumps(dict(domain=d.name, arm=n, seed=s, task_id=t.task_id, family=t.family, status=r.status, expanded_ast=r.expanded_ast_str, search_ops=r.search_ops, disc=disc, budget=MAX), separators=(',', ':')) + '\n')
    out.flush(); gc.collect(); print(s, flush=True)
