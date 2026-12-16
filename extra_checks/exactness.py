import sys; sys.path.insert(0,'mert2/uncapped')
from mert2_engine import *; from domains import STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN
n=bad=0
for d in (STR_EDIT_DOMAIN, GRID_2D_DOMAIN, LOGIC_CIRC_DOMAIN, MOD_ARITH_DOMAIN):
    _,T=d.generate_procedural(seed=0,n_per_fam=2); a=discover_algebraic_laws(d,discover_binary_inverses=True)
    for alg,i in((None,False),(a,True)):
        for t in T[:10]:
            k=dict(alg=alg,lib=None,evaluator=None,use_oe=True,use_unary_inv=i,use_binary_inv=i,max_cost=12); h=synthesize_task(d,t,op_budget=20000,**k)
            for lim in(800,3000,9000):
                l=synthesize_task(d,t,op_budget=lim,**k); n+=1; w=(h.status,h.expanded_ast_str) if h.search_ops<=lim else (0,None); bad+=(l.status,l.expanded_ast_str)!=w
                if (l.status,l.expanded_ast_str)!=w: print(d.name,i,lim,l.search_ops,h.search_ops,l.status,h.status)
print('exactness checks',n,'differences',bad)
