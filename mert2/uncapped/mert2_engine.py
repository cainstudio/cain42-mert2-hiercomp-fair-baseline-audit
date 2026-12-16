#!/usr/bin/env python3
"""CAIN-42 MERT-2 — Domain-Agnostic G0->G6+ RSI Engine.

Directly targets the four diagnosed bottlenecks of frozen Superorganism V13 (eee366c):
  1. V13 H9 (LogicCircDSL depth wall): Autonomous discovery of BINARY CANCELLATIVE
     INVERSES (e.g. XOR<->XOR, xor_nz<->xor_nz, add<->sub) enabling O(1) Bidirectional
     Binary Meet-in-the-Middle synthesis (zero domain-specific code!).
  2. V13 H10 (Meta-Evaluator transfer null): True Target-Pool Diversity Harvesting
     (never OE-collapsing target hits + 2-representative shallow OE under low-cardinality
     outputs) + multi-level self-calibrating 8-feature Meta-Evaluator (testing BOTH
     frozen w* transfer AND zero-shot transferred evaluator-evolution machinery!).
  3. V13 H6 (Round-2 G5>G4 compounding plateau): G5 Progressive Two-Tier Meta-Search
     Scheduler — uses G4's clean generalizing solutions to contract the grammar into a
     High-Yield Core Tier (reaching Cost 5-6 at zero per-node overhead) with fail-closed
     Tier-2 Full-Grammar fallback and CV-optimized split alpha*.
  4. V13 H1 (Full-ledger CPU parity): Fast pre-bound search loops + lean discovery
     accounting for 100% of ops and process CPU time across every phase.

Zero domain-specific branches exist anywhere in this module.
"""
from __future__ import annotations

import collections
import random
import time
from dataclasses import dataclass, field
from typing import Any

from domains import (
    DomainSpec,
    Task,
    ast_branch_count,
    ast_depth,
    ast_ops,
    ast_size,
    ast_terminals,
    ast_to_str,
    expand_macros,
)


# =============================================================================
# Artifacts Discovered / Inherited Across Generations
# =============================================================================

@dataclass
class AlgebraicKnowledge:
    pruned_unary_pairs: set[tuple[str, str]] = field(default_factory=set)
    commutative_ops: set[str] = field(default_factory=set)
    idempotent_binary_ops: set[str] = field(default_factory=set)
    annihilating_binary_ops: set[str] = field(default_factory=set)
    exact_inverses: dict[str, str] = field(default_factory=dict)  # unary fwd -> inv
    # NEW IN MERT-2: exact binary cancellative inverses:
    # fwd_bop -> (inv_bop, mode) where:
    #   mode="y_a": inv_bop(y, a) == b  such that fwd_bop(a, b) == y
    #   mode="a_y": inv_bop(a, y) == b  such that fwd_bop(a, b) == y
    binary_inverses: dict[str, tuple[str, str]] = field(default_factory=dict)
    provenance: list[dict[str, Any]] = field(default_factory=list)
    discovery_ops: int = 0
    discovery_cpu_s: float = 0.0


@dataclass
class SearchSchedule:
    """G5 Meta-Discovered Progressive Two-Tier Search Schedule (0 runtime overhead!)."""
    core_unary_ops: list[str] = field(default_factory=list)
    core_binary_ops: list[str] = field(default_factory=list)
    tier1_alpha: float = 0.0  # Fraction of per-task budget spent in Tier-1 Core Search
    discovery_ops: int = 0
    discovery_cpu_s: float = 0.0
    provenance: dict[str, Any] = field(default_factory=dict)


@dataclass
class MacroLibrary:
    unary_macros: dict[str, Any] = field(default_factory=dict)
    binary_macros: dict[str, Any] = field(default_factory=dict)
    unary_order: list[str] | None = None
    binary_order: list[str] | None = None
    schedule: SearchSchedule | None = None
    provenance: list[dict[str, Any]] = field(default_factory=list)
    discovery_ops: int = 0
    discovery_cpu_s: float = 0.0

    def all_defs(self) -> dict[str, Any]:
        d = dict(self.unary_macros)
        d.update(self.binary_macros)
        return d


@dataclass
class MetaEvaluator:
    mode: str = "first_fit"  # "first_fit", "hand_mdl", "evolved", "random"
    weights: list[float] = field(default_factory=lambda: [0.0] * 8)
    pool_limit: int = 1
    adaptive_pool: bool = True
    calibration_ops: int = 0
    calibration_cpu_s: float = 0.0
    provenance: dict[str, Any] = field(default_factory=dict)


@dataclass
class TaskResult:
    task_id: str
    family: str
    source: str
    program_str: str | None
    expanded_ast_str: str | None
    train_ok: bool
    hidden_ok: bool
    status: int  # 1 = solved, -1 = wrong/overfit, 0 = unanswered
    search_ops: int
    search_cpu_s: float
    pool_size: int
    used_unary_inv: bool = False
    used_binary_inv: bool = False
    used_macro: bool = False


# =============================================================================
# 1. Autonomous Unary + Binary Algebraic Law & Exact-Inverse Discoverer
# =============================================================================

def discover_algebraic_laws(
    dom: DomainSpec,
    max_probes: int = 8,
    discover_binary_inverses: bool = True,
) -> AlgebraicKnowledge:
    """Probe unlabeled domain inputs to autonomously discover:
    - Unary involutions, exact inverses, idempotence, absorption, fusion, constant-collapse
    - Binary commutativity, idempotence, self-annihilation
    - Binary cancellative inverses: inv_bop(fwd_bop(a, b), a) == b or inv_bop(a, fwd_bop(a, b)) == b
    """
    t0 = time.process_time()
    ops_count = 0
    all_p = dom.probe_inputs
    if len(all_p) <= max_probes:
        probes = list(all_p)
    else:
        # Evenly strided sampling across probe_inputs so every input variable varies!
        step = len(all_p) / max_probes
        probes = [all_p[int(i * step)] for i in range(max_probes)]
    if "x" in dom.terminals:
        base_vals = [env["x"] for env in probes]
    else:
        non_const = [t for t in dom.terminals if t not in dom.constant_terminals]
        base_vals = [env[non_const[0]] for env in probes]

    n_p = len(base_vals)
    base_tuple = tuple(base_vals)

    unary_vecs: dict[str, tuple[Any, ...]] = {}
    vec_to_op: dict[tuple[Any, ...], str] = {base_tuple: "ID"}
    for uname, ufn in dom.unary_ops.items():
        vec = tuple(ufn(v) for v in base_vals)
        ops_count += n_p
        unary_vecs[uname] = vec
        if vec not in vec_to_op:
            vec_to_op[vec] = uname

    pruned: set[tuple[str, str]] = set()
    inverses: dict[str, str] = {}
    prov: list[dict[str, Any]] = []

    for fname, fvec in unary_vecs.items():
        for gname, gfn in dom.unary_ops.items():
            gf_vec = tuple(gfn(v) for v in fvec)
            ops_count += n_p
            if gf_vec == base_tuple:
                pruned.add((gname, fname))
                fg_vec = tuple(dom.unary_ops[fname](v) for v in unary_vecs[gname])
                ops_count += n_p
                if fg_vec == base_tuple:
                    inverses[fname] = gname
                    prov.append({"kind": "exact_unary_inverse", "outer": gname, "inner": fname})
                else:
                    prov.append({"kind": "left_unary_inverse", "outer": gname, "inner": fname})
            elif gf_vec == fvec:
                pruned.add((gname, fname))
                prov.append({"kind": "unary_left_absorb_idemp", "outer": gname, "inner": fname})
            elif gf_vec == unary_vecs[gname]:
                pruned.add((gname, fname))
                prov.append({"kind": "unary_right_absorb", "outer": gname, "inner": fname})
            elif gf_vec in vec_to_op:
                pruned.add((gname, fname))
                prov.append({"kind": "unary_fusion", "outer": gname, "inner": fname, "to": vec_to_op[gf_vec]})
            elif len(set(gf_vec)) == 1:
                pruned.add((gname, fname))
                prov.append({"kind": "unary_collapse_const", "outer": gname, "inner": fname})

    comm: set[str] = set()
    idemp_bin: set[str] = set()
    annih_bin: set[str] = set()
    bin_invs: dict[str, tuple[str, str]] = {}

    # Diverse NON-CONSTANT probe operand vectors for binary tests
    sample_vecs: list[tuple[Any, ...]] = []
    if len(set(base_tuple)) >= 2:
        sample_vecs.append(base_tuple)
    for t in dom.terminals:
        if t not in dom.constant_terminals:
            v = tuple(env[t] for env in probes)
            if len(set(v)) >= 2 and v not in sample_vecs:
                sample_vecs.append(v)
    for _, uvec in list(unary_vecs.items())[:4]:
        if len(set(uvec)) >= 2 and uvec not in sample_vecs:
            sample_vecs.append(uvec)
    sample_vecs = sample_vecs[:5]

    for bname, bfn in dom.binary_ops.items():
        is_idemp = True
        is_const_self = True
        for sv in sample_vecs:
            res = tuple(bfn(a, a) for a in sv)
            ops_count += n_p
            if res != sv:
                is_idemp = False
            if len(set(res)) != 1:
                is_const_self = False
        if is_idemp:
            idemp_bin.add(bname)
            prov.append({"kind": "binary_idempotent", "op": bname})
        elif is_const_self:
            annih_bin.add(bname)
            prov.append({"kind": "binary_self_annihilate", "op": bname})

        is_comm = True
        checked = 0
        for i in range(len(sample_vecs)):
            for j in range(i + 1, len(sample_vecs)):
                v1, v2 = sample_vecs[i], sample_vecs[j]
                r12 = tuple(bfn(a, b) for a, b in zip(v1, v2))
                r21 = tuple(bfn(b, a) for a, b in zip(v1, v2))
                ops_count += 2 * n_p
                checked += 1
                if r12 != r21:
                    is_comm = False
                    break
            if not is_comm:
                break
        if is_comm and checked > 0:
            comm.add(bname)
            prov.append({"kind": "binary_commutative", "op": bname})

    # NEW IN MERT-2: Probe binary cancellative inverses (e.g. XOR<->XOR, xor_nz<->xor_nz, add<->sub, sub<->sub)
    if discover_binary_inverses and len(sample_vecs) >= 2:
        pair_samples = [
            (sample_vecs[i], sample_vecs[j])
            for i in range(len(sample_vecs))
            for j in range(len(sample_vecs))
            if i != j
        ][:6]
        for fwd_name, fwd_fn in dom.binary_ops.items():
            # Compute y = fwd(a, b) on probe pairs
            fwd_ys = []
            valid_fwd = True
            for va, vb in pair_samples:
                vy = tuple(fwd_fn(a, b) for a, b in zip(va, vb))
                ops_count += n_p
                # Require non-trivial dependency on b (reject trivial projections)
                if vy == va:
                    valid_fwd = False
                    break
                fwd_ys.append(vy)
            if not valid_fwd:
                continue

            for inv_name, inv_fn in dom.binary_ops.items():
                # Check mode "y_a": inv(y, a) == b for all pairs (e.g. sub(add(a,b), a) == b, XOR(XOR(a,b), a) == b)
                ok_ya = True
                for (va, vb), vy in zip(pair_samples, fwd_ys):
                    rec_b = tuple(inv_fn(y, a) for y, a in zip(vy, va))
                    ops_count += n_p
                    if rec_b != vb:
                        ok_ya = False
                        break
                if ok_ya:
                    bin_invs[fwd_name] = (inv_name, "y_a")
                    prov.append({"kind": "exact_binary_inverse", "fwd": fwd_name, "inv": inv_name, "mode": "y_a"})
                    break
                # Check mode "a_y": inv(a, y) == b for all pairs (e.g. sub(a, sub(a,b)) == b)
                ok_ay = True
                for (va, vb), vy in zip(pair_samples, fwd_ys):
                    rec_b = tuple(inv_fn(a, y) for a, y in zip(va, vy))
                    ops_count += n_p
                    if rec_b != vb:
                        ok_ay = False
                        break
                if ok_ay:
                    bin_invs[fwd_name] = (inv_name, "a_y")
                    prov.append({"kind": "exact_binary_inverse", "fwd": fwd_name, "inv": inv_name, "mode": "a_y"})
                    break

    return AlgebraicKnowledge(
        pruned_unary_pairs=pruned,
        commutative_ops=comm,
        idempotent_binary_ops=idemp_bin,
        annihilating_binary_ops=annih_bin,
        exact_inverses=inverses,
        binary_inverses=bin_invs,
        provenance=prov,
        discovery_ops=ops_count,
        discovery_cpu_s=time.process_time() - t0,
    )


def hand_algebraic_knowledge(dom: DomainSpec) -> AlgebraicKnowledge:
    return AlgebraicKnowledge(
        pruned_unary_pairs=set(dom.hand_unary_rewrites.keys()),
        commutative_ops=set(dom.hand_commutative_ops),
        idempotent_binary_ops=set(dom.hand_idempotent_binary_ops),
        annihilating_binary_ops=set(),
        exact_inverses=dict(dom.hand_inverses),
        binary_inverses={},
        provenance=[{"kind": "human_baseline"}],
    )


def random_algebraic_knowledge(dom: DomainSpec, like: AlgebraicKnowledge, seed: int) -> AlgebraicKnowledge:
    rng = random.Random(seed)
    uops = sorted(dom.unary_ops.keys())
    all_pairs = [(a, b) for a in uops for b in uops]
    rng.shuffle(all_pairs)
    n_p = min(len(like.pruned_unary_pairs), len(all_pairs) // 3)
    return AlgebraicKnowledge(
        pruned_unary_pairs=set(all_pairs[:n_p]),
        provenance=[{"kind": "random_placebo", "n_pruned": n_p}],
    )


# =============================================================================
# 2. Domain-Agnostic 8-Feature Candidate Scorer & Self-Calibrating Meta-Evaluator
# =============================================================================

FEATURE_NAMES = (
    "neg_size",
    "neg_depth",
    "neg_branches",
    "neg_const_ratio",
    "op_diversity",
    "input_sensitivity",
    "probe_consensus",
    "var_coverage",
)


def extract_candidate_features(
    dom: DomainSpec,
    candidates: list[Any],
    macro_defs: dict[str, Any],
    max_probes: int = 12,
) -> tuple[list[list[float]], int]:
    """8 domain-agnostic structural + UNSUPERVISED probe features. Zero hidden labels."""
    probes = dom.probe_inputs[:max_probes]
    n_c = len(candidates)
    ops_used = 0
    probe_vecs: list[tuple[Any, ...]] = []
    expanded_asts: list[Any] = []
    for c in candidates:
        exp = expand_macros(c, macro_defs) if macro_defs else c
        expanded_asts.append(exp)
        vec, o = dom.eval_batch(exp, probes, None)
        ops_used += o
        probe_vecs.append(vec)

    feats: list[list[float]] = []
    const_set = set(dom.constant_terminals)
    var_set = set(dom.terminals) - const_set
    n_vars = max(1, len(var_set))

    for i, (exp, pvec) in enumerate(zip(expanded_asts, probe_vecs)):
        sz = float(ast_size(exp))
        dp = float(ast_depth(exp))
        br = float(ast_branch_count(exp))
        terms = ast_terminals(exp)
        n_const = sum(1 for t in terms if t in const_set)
        const_ratio = n_const / max(1, len(terms))
        ops_list = ast_ops(exp)
        op_div = (len(set(ops_list)) / len(ops_list)) if ops_list else 1.0
        uniq_outs = len(set(pvec))
        denom = max(2, min(len(probes), 6))
        input_sens = min(1.0, (uniq_outs - 1) / max(1, denom - 1)) if uniq_outs > 1 else 0.0
        if n_c > 1:
            agree = 0.0
            for j in range(n_c):
                if i == j:
                    continue
                same = sum(1 for a, b in zip(pvec, probe_vecs[j]) if a == b)
                agree += same / len(probes)
            consensus = agree / (n_c - 1)
        else:
            consensus = 0.5
        used_vars = len(set(terms) & var_set)
        var_cov = used_vars / n_vars
        feats.append([
            -sz / 10.0,
            -dp / 5.0,
            -br,
            -const_ratio,
            op_div,
            input_sens,
            consensus,
            var_cov,
        ])
    return feats, ops_used


def score_and_select_candidate(
    dom: DomainSpec,
    candidates: list[Any],
    evaluator: MetaEvaluator,
    macro_defs: dict[str, Any],
) -> tuple[Any, int]:
    if len(candidates) == 1 or evaluator.mode == "first_fit":
        return candidates[0], 0
    if evaluator.mode == "hand_mdl":
        best = min(
            candidates,
            key=lambda c: (
                ast_branch_count(expand_macros(c, macro_defs) if macro_defs else c),
                ast_size(expand_macros(c, macro_defs) if macro_defs else c),
                ast_depth(expand_macros(c, macro_defs) if macro_defs else c),
                ast_to_str(c),
            ),
        )
        return best, 0
    feats, f_ops = extract_candidate_features(dom, candidates, macro_defs)
    w = evaluator.weights
    best_idx = max(
        range(len(feats)),
        key=lambda i: (
            round(sum(wi * fi for wi, fi in zip(w, feats[i])), 9),
            feats[i][2],  # tie-break: fewer branches
            feats[i][0],  # tie-break: smaller AST
            feats[i][6],  # tie-break: higher probe consensus
        ),
    )
    return candidates[best_idx], f_ops


# =============================================================================
# 3. Core Cost-Ordered Synthesizer (Unary+Binary Meet-in-the-Middle + Target Pooling)
# =============================================================================

def _run_search_pass(
    dom: DomainSpec,
    task: Task,
    op_budget: int,
    alg: AlgebraicKnowledge | None,
    lib: MacroLibrary | None,
    allowed_unary: set[str] | None,
    allowed_binary: set[str] | None,
    pool_limit: int,
    adaptive_pool: bool,
    use_oe: bool,
    use_unary_inv: bool,
    use_binary_inv: bool,
    max_cost: int,
) -> tuple[list[Any], int, float, bool, bool]:
    """Single cost-ordered search pass with optional core-grammar restriction,
    O(1) unary + binary bidirectional meet-in-the-middle, and target-pool diversity.
    """
    t0 = time.process_time()
    train_envs = [env for env, _ in task.train]
    train_ys = tuple(y for _, y in task.train)
    n_train = len(train_envs)
    # Domain-agnostic low-cardinality output regime (e.g. Boolean/binary classification over >=5 rows)
    low_card = (n_train >= 5 and len(set(train_ys)) <= 2)

    pruned_pairs = alg.pruned_unary_pairs if alg else set()
    comm_ops = alg.commutative_ops if alg else set()
    idemp_bin = alg.idempotent_binary_ops if alg else set()
    annih_bin = alg.annihilating_binary_ops if alg else set()
    u_inverses = alg.exact_inverses if (alg and use_unary_inv) else {}
    b_inverses = alg.binary_inverses if (alg and use_binary_inv) else {}

    u_macros = lib.unary_macros if lib else {}
    b_macros = lib.binary_macros if lib else {}
    macro_defs = lib.all_defs() if lib else {}

    if lib and lib.unary_order:
        u_names = [u for u in lib.unary_order if u in dom.unary_ops] + [u for u in dom.unary_ops if u not in lib.unary_order]
    else:
        u_names = list(dom.unary_ops.keys())
    if allowed_unary is not None:
        u_names = [u for u in u_names if u in allowed_unary]
    u_ops_items = [(u, dom.unary_ops[u]) for u in u_names]

    if lib and lib.binary_order:
        b_names = [b for b in lib.binary_order if b in dom.binary_ops] + [b for b in dom.binary_ops if b not in lib.binary_order]
    else:
        b_names = list(dom.binary_ops.keys())
    if allowed_binary is not None:
        b_names = [b for b in b_names if b in allowed_binary]
    b_ops_items = [(b, dom.binary_ops[b]) for b in b_names]

    # Pre-bind binary inverse callables for O(1) meet-in-the-middle lookup
    b_inv_items = [
        (fwd_op, dom.binary_ops[fwd_op], dom.binary_ops[inv_op], mode)
        for fwd_op, (inv_op, mode) in b_inverses.items()
        if (allowed_binary is None or fwd_op in allowed_binary)
    ]

    u_macro_fns = [(m, tmpl, max(1, len(ast_ops(tmpl)))) for m, tmpl in u_macros.items()]
    b_macro_fns = [(m, tmpl, max(1, len(ast_ops(tmpl)))) for m, tmpl in b_macros.items()]

    ops = 0
    # Under low-cardinality partial supervision, allow generous diversity harvest within budget
    pool_extra_ops = max(600, int(op_budget * (0.45 if low_card else 0.25))) if pool_limit > 1 else 0
    first_hit_ops: int | None = None

    # Precompute unary inverse targets ONCE per task
    inv_targets: dict[tuple[Any, ...], str] = {}
    if u_inverses:
        for fwd_op, inv_op in u_inverses.items():
            if allowed_unary is not None and fwd_op not in allowed_unary:
                continue
            try:
                inv_vec = tuple(dom.unary_ops[inv_op](y) for y in train_ys)
                ops += n_train
                chk = tuple(dom.unary_ops[fwd_op](v) for v in inv_vec)
                ops += n_train
                if chk == train_ys and inv_vec != train_ys:
                    inv_targets[inv_vec] = fwd_op
            except Exception:
                continue

    consistent_pool: list[Any] = []
    consistent_strs: set[str] = set()
    used_u_inv = False
    used_b_inv = False
    b_inv_hits_count = 0
    fwd_hits_count = 0
    max_b_inv_in_pool = max(1, pool_limit // 2) if pool_limit > 1 else 1

    def register_hit(ast_node: Any, via_u_inv: bool = False, via_b_inv: bool = False) -> bool:
        nonlocal used_u_inv, used_b_inv, first_hit_ops, b_inv_hits_count, fwd_hits_count
        if via_b_inv and pool_limit > 1 and b_inv_hits_count >= max_b_inv_in_pool:
            return False
        s = ast_to_str(ast_node)
        if s not in consistent_strs:
            consistent_strs.add(s)
            consistent_pool.append(ast_node)
            if via_u_inv:
                used_u_inv = True
            if via_b_inv:
                used_b_inv = True
                b_inv_hits_count += 1
            else:
                fwd_hits_count += 1
            if first_hit_ops is None:
                first_hit_ops = ops
        if pool_limit <= 1:
            return True
        if adaptive_pool and len(consistent_pool) == 1:
            exp = expand_macros(ast_node, macro_defs) if macro_defs else ast_node
            is_suspicious = (
                ast_branch_count(exp) > 0
                or low_card
                or via_b_inv
            )
            if not is_suspicious:
                return True
        # Don't let binary-inverse hits alone terminate pool collection before forward hits get a chance
        if via_b_inv and fwd_hits_count == 0:
            return False
        return len(consistent_pool) >= pool_limit

    def budget_exceeded() -> bool:
        if ops >= op_budget:
            return True
        if adaptive_pool and consistent_pool and first_hit_ops is not None:
            if (ops - first_hit_ops) >= pool_extra_ops:
                return True
        return False

    pred_splits = []
    for pname, pfn in dom.predicates.items():
        t_idx = tuple(i for i, e in enumerate(train_envs) if pfn(e))
        f_idx = tuple(i for i, e in enumerate(train_envs) if not pfn(e))
        ops += n_train
        if t_idx and f_idx:
            pred_splits.append((pname, t_idx, f_idx, tuple(train_ys[i] for i in t_idx), tuple(train_ys[i] for i in f_idx)))
    pt_hits: dict[str, list[Any]] = {p[0]: [] for p in pred_splits}
    pf_hits: dict[str, list[Any]] = {p[0]: [] for p in pred_splits}

    # NEW IN MERT-2: Target-Pool Diversity!
    # Map vec -> list of representative ASTs (cap 2 under low-card pooling so distinct circuits survive!)
    oe_cap = 2 if (pool_limit > 1 and low_card) else 1
    vec_reps: dict[tuple[Any, ...], list[Any]] = {}
    levels: list[list[tuple[Any, tuple[Any, ...], str | None]]] = []

    def record_expr(ast_node: Any, vec: tuple[Any, ...], top_op: str | None, lvl_list: list) -> bool:
        nonlocal ops
        # 1. Exact target hit (NEVER OE-collapsed!)
        if vec == train_ys:
            if register_hit(ast_node):
                return True

        # 2. O(1) Unary bidirectional inverse meet-in-the-middle
        if inv_targets and vec in inv_targets:
            fwd_op = inv_targets[vec]
            if not (top_op is not None and (fwd_op, top_op) in pruned_pairs):
                if register_hit((fwd_op, ast_node), via_u_inv=True):
                    return True

        # 3. NEW IN MERT-2: O(1) Binary cancellative inverse meet-in-the-middle!
        if b_inv_items and vec_reps:
            for fwd_op, fwd_fn, inv_fn, mode in b_inv_items:
                if mode == "y_a":
                    needed = tuple(inv_fn(y, a) for y, a in zip(train_ys, vec))
                else:
                    needed = tuple(inv_fn(a, y) for a, y in zip(vec, train_ys))
                ops += n_train
                if needed in vec_reps:
                    for partner in vec_reps[needed]:
                        # Verify exactness (guards against clamping/edge effects!)
                        cand_ast = (fwd_op, ast_node, partner)
                        if register_hit(cand_ast, via_b_inv=True):
                            return True

        # 4. Conditional half-matches
        if pred_splits:
            for pname, t_idx, f_idx, t_ys, f_ys in pred_splits:
                if len(pt_hits[pname]) < 3 and tuple(vec[i] for i in t_idx) == t_ys:
                    pt_hits[pname].append(ast_node)
                    for f_ast in pf_hits[pname]:
                        if register_hit(("if", pname, ast_node, f_ast)):
                            return True
                if len(pf_hits[pname]) < 3 and tuple(vec[i] for i in f_idx) == f_ys:
                    pf_hits[pname].append(ast_node)
                    for t_ast in pt_hits[pname]:
                        if register_hit(("if", pname, t_ast, ast_node)):
                            return True

        # 5. Store expression (OE-deduped up to oe_cap, keeping target-pool diversity intact!)
        if use_oe:
            reps = vec_reps.get(vec)
            if reps is None:
                vec_reps[vec] = [ast_node]
                lvl_list.append((ast_node, vec, top_op))
            elif len(reps) < oe_cap:
                reps.append(ast_node)
                lvl_list.append((ast_node, vec, top_op))
        else:
            vec_reps.setdefault(vec, []).append(ast_node)
            lvl_list.append((ast_node, vec, top_op))
        return False

    lvl0: list[tuple[Any, tuple[Any, ...], str | None]] = []
    done = False
    for term in dom.terminals:
        vec = tuple(env[term] for env in train_envs)
        if record_expr(term, vec, None, lvl0):
            done = True
            break
    levels.append(lvl0)

    multi_term = len(dom.terminals) > 1

    for cost in range(1, max_cost + 1):
        if done or budget_exceeded():
            break
        cur_lvl: list[tuple[Any, tuple[Any, ...], str | None]] = []
        prev_lvl = levels[cost - 1]

        if u_macro_fns and not done:
            for mname, mtmpl, m_cost in u_macro_fns:
                if done or budget_exceeded():
                    break
                for ast_a, vec_a, _ in prev_lvl:
                    if budget_exceeded():
                        break
                    vec_new = tuple(dom.eval_ast(mtmpl, {"$0": v})[0] for v in vec_a)
                    ops += n_train * m_cost
                    if record_expr((mname, ast_a), vec_new, mname, cur_lvl):
                        done = True
                        break

        if u_ops_items and not done:
            for ast_a, vec_a, top_a in prev_lvl:
                if done or budget_exceeded():
                    break
                for uname, ufn in u_ops_items:
                    if top_a is not None and (uname, top_a) in pruned_pairs:
                        continue
                    if budget_exceeded():
                        break
                    vec_new = tuple(ufn(v) for v in vec_a)
                    ops += n_train
                    if record_expr((uname, ast_a), vec_new, uname, cur_lvl):
                        done = True
                        break

        if (b_macro_fns or b_ops_items) and not done and not budget_exceeded():
            pair_sum = cost - 1
            if pair_sum >= (0 if multi_term else 1):
                if b_macro_fns:
                    for mname, mtmpl, m_cost in b_macro_fns:
                        if done or budget_exceeded():
                            break
                        for c1 in range(0, pair_sum + 1):
                            c2 = pair_sum - c1
                            if c1 >= len(levels) or c2 >= len(levels):
                                continue
                            la = levels[c1][:28]
                            lb = levels[c2][:28]
                            for ast_a, vec_a, _ in la:
                                if done or budget_exceeded():
                                    break
                                for ast_b, vec_b, _ in lb:
                                    if budget_exceeded():
                                        break
                                    vec_new = tuple(dom.eval_ast(mtmpl, {"$0": va, "$1": vb})[0] for va, vb in zip(vec_a, vec_b))
                                    ops += n_train * m_cost
                                    if record_expr((mname, ast_a, ast_b), vec_new, mname, cur_lvl):
                                        done = True
                                        break

                if b_ops_items and not done:
                    for bname, bfn in b_ops_items:
                        if done or budget_exceeded():
                            break
                        is_comm = bname in comm_ops
                        skip_self = (bname in idemp_bin) or (bname in annih_bin)
                        for c1 in range(0, pair_sum + 1):
                            c2 = pair_sum - c1
                            if c1 >= len(levels) or c2 >= len(levels):
                                continue
                            if is_comm and c1 > c2:
                                continue
                            la = levels[c1][:20000]
                            lb = levels[c2][:20000]
                            for i, (ast_a, vec_a, _) in enumerate(la):
                                if done or budget_exceeded():
                                    break
                                j_start = i if (is_comm and c1 == c2) else 0
                                for j in range(j_start, len(lb)):
                                    if skip_self and c1 == c2 and i == j:
                                        continue
                                    if budget_exceeded():
                                        break
                                    ast_b, vec_b, _ = lb[j]
                                    vec_new = tuple(bfn(va, vb) for va, vb in zip(vec_a, vec_b))
                                    ops += n_train
                                    if record_expr((bname, ast_a, ast_b), vec_new, bname, cur_lvl):
                                        done = True
                                        break

        if len(cur_lvl) > 20000:
            cur_lvl = cur_lvl[:20000]
        levels.append(cur_lvl)

    return consistent_pool, ops, (time.process_time() - t0), used_u_inv, used_b_inv


def synthesize_task(
    dom: DomainSpec,
    task: Task,
    op_budget: int,
    alg: AlgebraicKnowledge | None = None,
    lib: MacroLibrary | None = None,
    evaluator: MetaEvaluator | None = None,
    use_oe: bool = True,
    use_unary_inv: bool = True,
    use_binary_inv: bool = True,
    max_cost: int = 5,
) -> TaskResult:
    """Synthesize on `task.train` (with optional G5 Progressive Two-Tier Meta-Schedule),
    select with `evaluator`, and grade on `task.hidden` strictly AFTER synthesis.
    """
    ev = evaluator if evaluator else MetaEvaluator(mode="first_fit", pool_limit=1)
    macro_defs = lib.all_defs() if lib else {}
    t0 = time.process_time()
    sched = lib.schedule if lib else None

    total_ops = 0
    used_u_inv = False
    used_b_inv = False
    pool: list[Any] = []

    if sched and sched.tier1_alpha > 0.0 and (sched.core_unary_ops or sched.core_binary_ops):
        # Tier-1 Core-Grammar Deep Search (reaches deeper cost at smaller branching factor!)
        b1 = max(200, int(op_budget * sched.tier1_alpha))
        p1, o1, _, uu1, ub1 = _run_search_pass(
            dom, task, op_budget=b1, alg=alg, lib=lib,
            allowed_unary=set(sched.core_unary_ops) if dom.unary_ops else None,
            allowed_binary=set(sched.core_binary_ops) if dom.binary_ops else None,
            pool_limit=ev.pool_limit, adaptive_pool=ev.adaptive_pool,
            use_oe=use_oe, use_unary_inv=use_unary_inv, use_binary_inv=use_binary_inv,
            max_cost=max_cost + 1,  # Smaller core grammar safely reaches +1 deeper cost!
        )
        total_ops += o1
        used_u_inv = used_u_inv or uu1
        used_b_inv = used_b_inv or ub1
        pool.extend(p1)

        # Tier-2 Full-Grammar Fallback ONLY if Tier-1 did not find a hit!
        rem = op_budget - total_ops
        if not pool and rem >= 150:
            p2, o2, _, uu2, ub2 = _run_search_pass(
                dom, task, op_budget=rem, alg=alg, lib=lib,
                allowed_unary=None, allowed_binary=None,
                pool_limit=ev.pool_limit, adaptive_pool=ev.adaptive_pool,
                use_oe=use_oe, use_unary_inv=use_unary_inv, use_binary_inv=use_binary_inv,
                max_cost=max_cost,
            )
            total_ops += o2
            used_u_inv = used_u_inv or uu2
            used_b_inv = used_b_inv or ub2
            pool.extend(p2)
    else:
        p, o, _, uu, ub = _run_search_pass(
            dom, task, op_budget=op_budget, alg=alg, lib=lib,
            allowed_unary=None, allowed_binary=None,
            pool_limit=ev.pool_limit, adaptive_pool=ev.adaptive_pool,
            use_oe=use_oe, use_unary_inv=use_unary_inv, use_binary_inv=use_binary_inv,
            max_cost=max_cost,
        )
        total_ops += o
        used_u_inv, used_b_inv = uu, ub
        pool = p

    # Filter out any candidate that somehow fails exact train_ys (safety check for clamped binary inv)
    t_envs = [e for e, _ in task.train]
    t_ys = tuple(y for _, y in task.train)
    valid_pool: list[Any] = []
    for c in pool:
        exp = expand_macros(c, macro_defs) if macro_defs else c
        pred, _ = dom.eval_batch(exp, t_envs, None)
        if pred == t_ys:
            valid_pool.append(c)

    chosen_ast: Any = None
    if valid_pool:
        chosen_ast, eval_ops = score_and_select_candidate(dom, valid_pool, ev, macro_defs)
        total_ops += eval_ops

    search_cpu_s = time.process_time() - t0

    if chosen_ast is None:
        return TaskResult(
            task_id=task.task_id, family=task.family, source=task.source,
            program_str=None, expanded_ast_str=None,
            train_ok=False, hidden_ok=False, status=0,
            search_ops=total_ops, search_cpu_s=search_cpu_s, pool_size=0,
        )

    expanded = expand_macros(chosen_ast, macro_defs) if macro_defs else chosen_ast
    t_pred, _ = dom.eval_batch(expanded, t_envs, None)
    train_ok = (t_pred == t_ys)

    h_envs = [e for e, _ in task.hidden]
    h_ys = tuple(y for _, y in task.hidden)
    h_pred, _ = dom.eval_batch(expanded, h_envs, None)
    hidden_ok = (h_pred == h_ys)
    status = 1 if (train_ok and hidden_ok) else -1
    used_mac = any(op.startswith("m_") or op.startswith("r2_") or op.startswith("hand_") for op in ast_ops(chosen_ast))

    return TaskResult(
        task_id=task.task_id, family=task.family, source=task.source,
        program_str=ast_to_str(chosen_ast), expanded_ast_str=ast_to_str(expanded),
        train_ok=train_ok, hidden_ok=hidden_ok, status=status,
        search_ops=total_ops, search_cpu_s=search_cpu_s, pool_size=len(valid_pool),
        used_unary_inv=used_u_inv, used_binary_inv=used_b_inv, used_macro=used_mac,
    )


# =============================================================================
# 4. Discovery Machinery (G2 Flat vs G3 Anti-Unif vs G5 Meta-Search Scheduler)
# =============================================================================

def parse_ast_str(s: str) -> Any:
    toks = s.replace("(", " ( ").replace(")", " ) ").split()
    pos = 0

    def parse_one() -> Any:
        nonlocal pos
        tok = toks[pos]
        pos += 1
        if tok == "(":
            lst = []
            while toks[pos] != ")":
                lst.append(parse_one())
            pos += 1
            return tuple(lst)
        return tok

    return parse_one()


def _extract_unary_chains(node: Any) -> list[Any]:
    out: list[Any] = []
    if isinstance(node, str):
        return out
    if node[0] == "if":
        return _extract_unary_chains(node[2]) + _extract_unary_chains(node[3])
    if len(node) == 2 and isinstance(node[1], tuple) and len(node[1]) == 2 and node[1][0] != "if":
        out.append((node[0], (node[1][0], "$0")))
    for c in node[1:]:
        out.extend(_extract_unary_chains(c))
    return out


def _extract_anti_unified_templates(node: Any) -> tuple[list[Any], list[Any]]:
    u_tmpls: list[Any] = []
    b_tmpls: list[Any] = []
    if isinstance(node, str):
        return u_tmpls, b_tmpls
    if node[0] == "if":
        u1, b1 = _extract_anti_unified_templates(node[2])
        u2, b2 = _extract_anti_unified_templates(node[3])
        return u1 + u2, b1 + b2

    if len(node) == 2:
        ch = node[1]
        if isinstance(ch, tuple) and ch[0] != "if":
            if len(ch) == 2:
                u_tmpls.append((node[0], (ch[0], "$0")))
                if isinstance(ch[1], tuple) and len(ch[1]) == 2 and ch[1][0] != "if":
                    u_tmpls.append((node[0], (ch[0], (ch[1][0], "$0"))))
            elif len(ch) == 3:
                b_tmpls.append((node[0], (ch[0], "$0", "$1")))
    elif len(node) == 3:
        c1, c2 = node[1], node[2]
        if isinstance(c2, tuple) and len(c2) == 2 and c2[0] != "if" and c2[1] == c1:
            u_tmpls.append((node[0], "$0", (c2[0], "$0")))
        if isinstance(c1, tuple) and len(c1) == 2 and c1[0] != "if" and c1[1] == c2:
            u_tmpls.append((node[0], (c1[0], "$0"), "$0"))
        if isinstance(c2, tuple) and len(c2) == 2 and c2[0] != "if":
            b_tmpls.append((node[0], "$0", (c2[0], "$1")))
        if isinstance(c1, tuple) and len(c1) == 2 and c1[0] != "if":
            b_tmpls.append((node[0], (c1[0], "$0"), "$1"))
        if (
            isinstance(c1, tuple) and len(c1) == 2 and c1[0] != "if"
            and isinstance(c2, tuple) and len(c2) == 2 and c2[0] != "if"
            and c1[1] == c2[1]
        ):
            u_tmpls.append((node[0], (c1[0], "$0"), (c2[0], "$0")))

    for c in node[1:]:
        uc, bc = _extract_anti_unified_templates(c)
        u_tmpls.extend(uc)
        b_tmpls.extend(bc)
    return u_tmpls, b_tmpls


def mine_flat_library(dom: DomainSpec, learn_tasks: list[Task], op_budget: int, alg: AlgebraicKnowledge, max_k: int = 8) -> MacroLibrary:
    t0 = time.process_time()
    disc_ops = 0
    counts: collections.Counter[Any] = collections.Counter()
    mine_b = max(600, int(op_budget * 0.45))
    for task in learn_tasks:
        res = synthesize_task(dom, task, op_budget=mine_b, alg=alg, lib=None, use_oe=True, use_unary_inv=False, use_binary_inv=False)
        disc_ops += res.search_ops
        if res.expanded_ast_str:
            ast = parse_ast_str(res.expanded_ast_str)
            for tmpl in set(_extract_unary_chains(ast)):
                counts[tmpl] += 1
    u_macros = {f"m_flat_{i}": t for i, (t, c) in enumerate(counts.most_common(max_k)) if c >= 2}
    return MacroLibrary(unary_macros=u_macros, discovery_ops=disc_ops, discovery_cpu_s=time.process_time() - t0)


def mine_improved_library(
    dom: DomainSpec,
    learn_tasks: list[Task],
    op_budget: int,
    alg: AlgebraicKnowledge,
    evaluator: MetaEvaluator | None = None,
    use_binary_inv: bool = True,
    max_unary: int = 3,
    max_binary: int = 2,
) -> tuple[MacroLibrary, list[TaskResult]]:
    """G3 Self-Improved Discoverer:
    Learns zero-overhead operator priority + Pareto-gated anti-unified unary & binary macros.
    """
    t0 = time.process_time()
    disc_ops = 0
    solved_results: list[TaskResult] = []
    u_counts: collections.Counter[Any] = collections.Counter()
    b_counts: collections.Counter[Any] = collections.Counter()
    op_freq: collections.Counter[str] = collections.Counter()

    mine_budget = max(600, int(op_budget * 0.40))
    for task in learn_tasks:
        res = synthesize_task(
            dom, task, op_budget=mine_budget, alg=alg, lib=None,
            evaluator=evaluator, use_oe=True, use_unary_inv=True, use_binary_inv=use_binary_inv,
        )
        disc_ops += res.search_ops
        solved_results.append(res)
        if res.expanded_ast_str:
            ast = parse_ast_str(res.expanded_ast_str)
            for op in ast_ops(ast):
                op_freq[op] += 1
            ut, bt = _extract_anti_unified_templates(ast)
            for t in set(ut):
                if len(t) == 2 and isinstance(t[1], tuple) and len(t[1]) == 2 and (t[0], t[1][0]) in alg.pruned_unary_pairs:
                    continue
                u_counts[t] += 1
            for t in set(bt):
                b_counts[t] += 1

    u_order = sorted(dom.unary_ops.keys(), key=lambda o: (-op_freq[o], o))
    b_order = sorted(dom.binary_ops.keys(), key=lambda o: (-op_freq[o], o))

    u_cands = sorted([(t, c, c * max(1, ast_size(t) - 2)) for t, c in u_counts.items() if c >= 2], key=lambda x: (-x[2], -x[1], ast_to_str(x[0])))[:3]
    b_cands = sorted([(t, c, c * max(1, ast_size(t) - 2)) for t, c in b_counts.items() if c >= 2], key=lambda x: (-x[2], -x[1], ast_to_str(x[0])))[:2]

    cur_u: dict[str, Any] = {}
    cur_b: dict[str, Any] = {}
    prov: list[dict[str, Any]] = []

    hard_first = sorted(zip(learn_tasks, solved_results), key=lambda p: (1 if p[1].train_ok else 0, -p[1].search_ops))
    gate_tasks = [t for t, _ in hard_first[:4]]
    gate_budget = max(450, int(op_budget * 0.35))

    def eval_gate(u_d: dict[str, Any], b_d: dict[str, Any]) -> tuple[int, int, float]:
        nonlocal disc_ops
        tmp = MacroLibrary(unary_macros=u_d, binary_macros=b_d, unary_order=u_order, binary_order=b_order)
        hits, tot_o, tot_c = 0, 0, 0.0
        for gt in gate_tasks:
            r = synthesize_task(dom, gt, op_budget=gate_budget, alg=alg, lib=tmp, use_oe=True, use_unary_inv=True, use_binary_inv=use_binary_inv)
            disc_ops += r.search_ops
            tot_o += r.search_ops
            tot_c += r.search_cpu_s
            if r.train_ok:
                hits += 1
        return hits, tot_o, tot_c

    if u_cands or b_cands:
        base_h, base_o, base_c = eval_gate(cur_u, cur_b)
    else:
        base_h, base_o, base_c = 0, 1, 1.0

    for idx, (tmpl, cnt, comp) in enumerate(u_cands):
        if len(cur_u) >= max_unary:
            break
        name = f"m_au_u{idx}"
        trial = dict(cur_u, **{name: tmpl})
        h, o, c_s = eval_gate(trial, cur_b)
        admit = (h > base_h and c_s <= base_c * 1.15) or (h >= base_h and o <= base_o * 0.94 and c_s <= base_c * 1.05)
        prov.append({"name": name, "kind": "unary", "template": ast_to_str(tmpl), "count": cnt, "admitted": admit})
        if admit:
            cur_u = trial
            base_h, base_o, base_c = h, o, c_s

    for idx, (tmpl, cnt, comp) in enumerate(b_cands):
        if len(cur_b) >= max_binary:
            break
        name = f"m_au_b{idx}"
        trial = dict(cur_b, **{name: tmpl})
        h, o, c_s = eval_gate(cur_u, trial)
        admit = (h > base_h and c_s <= base_c * 1.15) or (h >= base_h and o <= base_o * 0.94 and c_s <= base_c * 1.05)
        prov.append({"name": name, "kind": "binary", "template": ast_to_str(tmpl), "count": cnt, "admitted": admit})
        if admit:
            cur_b = trial
            base_h, base_o, base_c = h, o, c_s

    lib = MacroLibrary(
        unary_macros=cur_u, binary_macros=cur_b,
        unary_order=u_order, binary_order=b_order,
        provenance=prov,
        discovery_ops=disc_ops,
        discovery_cpu_s=time.process_time() - t0,
    )
    return lib, solved_results


def evolve_meta_evaluator(
    dom: DomainSpec,
    learn_tasks: list[Task],
    op_budget: int,
    alg: AlgebraicKnowledge,
    lib: MacroLibrary,
    pool_limit: int = 10,
    seed: int = 0,
    use_binary_inv: bool = True,
) -> MetaEvaluator:
    """Autonomously evolve the 8-feature domain-agnostic Meta-Evaluator strictly on `learn_tasks`.
    Uses multi-level partial-supervision sub-views strictly inside `learn_tasks` (1-ex & 2-ex
    for string/grid/arith, 5-row & 6-row for 8-row truth tables — computed generically from
    `len(t.train)`!) so informative overfitting vs generalization pools are ALWAYS harvested!
    """
    t0 = time.process_time()
    cal_ops = 0
    macro_defs = lib.all_defs()
    cal_budget = max(700, int(op_budget * 0.35))

    task_records: list[tuple[list[list[float]], list[bool]]] = []
    cal_tasks: list[Task] = []
    for t in learn_tasks[:14]:
        n_tr = len(t.train)
        if n_tr >= 6:
            # High-row partial-supervision domain (e.g. 8-row truth table -> 5-row & 6-row sub-views)
            k1 = max(2, n_tr - 3)
            cal_tasks.append(Task(t.task_id + "_sub", t.domain, t.family, t.train[:k1], t.train[k1:] + t.hidden, "learn_cv"))
            cal_tasks.append(t)
        elif n_tr >= 2:
            # Low-example domain (3-4 examples -> 1-ex & 2-ex sub-views strictly inside learn!)
            cal_tasks.append(Task(t.task_id + "_sub1", t.domain, t.family, t.train[:1], t.train[1:] + t.hidden, "learn_cv"))
            if n_tr >= 3:
                cal_tasks.append(Task(t.task_id + "_sub2", t.domain, t.family, t.train[:2], t.train[2:] + t.hidden, "learn_cv"))

    for task in cal_tasks:
        cands, s_ops, _, _, _ = _run_search_pass(
            dom, task, op_budget=cal_budget, alg=alg, lib=lib,
            allowed_unary=None, allowed_binary=None,
            pool_limit=pool_limit, adaptive_pool=False,
            use_oe=True, use_unary_inv=True, use_binary_inv=use_binary_inv,
            max_cost=4,
        )
        cal_ops += s_ops
        # Filter to exact train-matching candidates
        t_envs = [e for e, _ in task.train]
        t_ys = tuple(y for _, y in task.train)
        valid = []
        for c in cands:
            exp = expand_macros(c, macro_defs) if macro_defs else c
            if dom.eval_batch(exp, t_envs, None)[0] == t_ys:
                valid.append(c)
        if len(valid) < 2:
            continue
        feats, f_ops = extract_candidate_features(dom, valid, macro_defs)
        cal_ops += f_ops
        val_envs = [e for e, _ in task.hidden]
        val_ys = tuple(y for _, y in task.hidden)
        oks = [dom.eval_batch(expand_macros(c, macro_defs) if macro_defs else c, val_envs, None)[0] == val_ys for c in valid]
        if any(oks) and not all(oks):
            task_records.append((feats, oks))

    rng = random.Random(seed + 4242)

    def eval_w(wv: list[float], recs: list[tuple[list[list[float]], list[bool]]]) -> float:
        if not recs:
            return 0.0
        hits = 0.0
        margin_sum = 0.0
        for feats, oks in recs:
            scores = [sum(wi * fi for wi, fi in zip(wv, fv)) for fv in feats]
            best_i = max(range(len(scores)), key=lambda i: scores[i])
            if oks[best_i]:
                hits += 1.0
            good_max = max(s for s, ok in zip(scores, oks) if ok)
            bad_max = max(s for s, ok in zip(scores, oks) if not ok)
            margin_sum += max(-1.0, min(1.0, good_max - bad_max))
        l2 = sum(x * x for x in wv)
        return (hits / len(recs)) + 0.25 * (margin_sum / len(recs)) - 0.01 * l2

    # Non-negative monotonic generalization features (higher = simpler / fewer branches / higher consensus)
    grid = [0.0, 0.25, 0.5, 1.0, 1.5, 2.0, 3.0]
    # Mild parsimony + consensus baseline prior evaluated against evolved candidates
    prior_w = [1.0, 0.5, 1.0, 0.25, 0.25, 0.25, 1.0, 0.25]
    best_w = list(prior_w)
    best_obj = eval_w(best_w, task_records) if task_records else 0.0

    if len(task_records) >= 2:
        starts = [
            list(prior_w),
            [1.5, 0.5, 1.0, 0.0, 0.0, 0.0, 0.5, 0.0],
            [0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 2.0, 0.5],
        ]
        for _ in range(10):
            starts.append([rng.choice([0.0, 0.25, 0.5, 1.0, 1.5, 2.0]) for _ in FEATURE_NAMES])
        for init_w in starts:
            cur_w = list(init_w)
            cur_obj = eval_w(cur_w, task_records)
            for _ in range(3):
                improved = False
                for d in range(len(FEATURE_NAMES)):
                    orig = cur_w[d]
                    best_v = orig
                    for g in grid:
                        cur_w[d] = g
                        obj = eval_w(cur_w, task_records)
                        if obj > cur_obj + 1e-9:
                            cur_obj = obj
                            best_v = g
                            improved = True
                    cur_w[d] = best_v
                if not improved:
                    break
            if cur_obj > best_obj + 1e-9:
                best_obj = cur_obj
                best_w = list(cur_w)

    ff_hits = sum(1 for _, oks in task_records if oks[0])
    ev_hits = sum(1 for feats, oks in task_records if oks[max(range(len(feats)), key=lambda i: sum(wi * fi for wi, fi in zip(best_w, feats[i])))])

    return MetaEvaluator(
        mode="evolved",
        weights=best_w,
        pool_limit=pool_limit,
        adaptive_pool=True,
        calibration_ops=cal_ops,
        calibration_cpu_s=time.process_time() - t0,
        provenance={
            "feature_names": list(FEATURE_NAMES),
            "weights": dict(zip(FEATURE_NAMES, [round(x, 4) for x in best_w])),
            "informative_learn_pools": len(task_records),
            "internal_first_fit_hits": ff_hits,
            "internal_evolved_hits": ev_hits,
            "objective": round(best_obj, 4),
        },
    )


def evolve_g5_meta_schedule(
    dom: DomainSpec,
    learn_tasks: list[Task],
    op_budget: int,
    alg: AlgebraicKnowledge,
    base_lib: MacroLibrary,
    r1_results: list[TaskResult],
    evaluator: MetaEvaluator,
    use_binary_inv: bool = True,
) -> MacroLibrary:
    """NEW IN MERT-2: G5 Second-Order Meta-Search Scheduler!
    Uses G4's Meta-Evaluator-filtered clean generalizing solutions to contract the
    grammar into a High-Yield Core Tier (dramatically cutting branching factor at
    ZERO per-node runtime overhead!) and autonomously optimizes the Tier-1/Tier-2
    budget split `alpha*` strictly on `learn_tasks` (fail-closed: picks alpha=0.0
    if contraction doesn't strictly improve generalization or efficiency!).
    """
    t0 = time.process_time()
    disc_ops = 0

    # Collect operator productivity strictly from CLEAN (generalizing on learn.hidden!) solutions
    u_freq: collections.Counter[str] = collections.Counter()
    b_freq: collections.Counter[str] = collections.Counter()
    for task, res in zip(learn_tasks, r1_results):
        # Strictly inside learn_tasks: keep ONLY clean generalizing programs (status == 1)
        if res.status == 1 and res.expanded_ast_str:
            ast = parse_ast_str(res.expanded_ast_str)
            if evaluator.mode == "evolved" and ast_branch_count(ast) >= 2:
                continue
            for op in ast_ops(ast):
                if op in dom.unary_ops:
                    u_freq[op] += 1
                elif op in dom.binary_ops:
                    b_freq[op] += 1

    # Always include discovered exact inverse ops in the core set (high leverage!)
    inv_u = set(alg.exact_inverses.keys()) | set(alg.exact_inverses.values())
    inv_b = set(alg.binary_inverses.keys())

    # Candidate core contractions: top-K% unary ops (keep >= 50% if domain has >= 8 unary ops)
    n_u = len(dom.unary_ops)
    n_b = len(dom.binary_ops)
    if n_u >= 8:
        ranked_u = sorted(dom.unary_ops.keys(), key=lambda o: (-u_freq[o], -(1 if o in inv_u else 0), o))
        k_u = max(6, min(n_u - 3, int(round(n_u * 0.55))))
        core_u = list(dict.fromkeys(ranked_u[:k_u] + [o for o in inv_u if o in dom.unary_ops]))
    else:
        core_u = list(dom.unary_ops.keys())

    if n_b >= 5:
        ranked_b = sorted(dom.binary_ops.keys(), key=lambda o: (-b_freq[o], -(1 if o in inv_b else 0), o))
        k_b = max(3, min(n_b - 1, int(round(n_b * 0.65))))
        core_b = list(dict.fromkeys(ranked_b[:k_b] + [o for o in inv_b if o in dom.binary_ops]))
    else:
        core_b = list(dom.binary_ops.keys())

    # Only worth running a 2-tier schedule if core actually contracts the grammar!
    contracted = (len(core_u) < n_u) or (len(core_b) < n_b)
    if not contracted:
        sched = SearchSchedule(
            core_unary_ops=core_u, core_binary_ops=core_b, tier1_alpha=0.0,
            discovery_ops=0, discovery_cpu_s=time.process_time() - t0,
            provenance={"contracted": False, "selected_alpha": 0.0},
        )
        return MacroLibrary(
            unary_macros=dict(base_lib.unary_macros),
            binary_macros=dict(base_lib.binary_macros),
            unary_order=list(base_lib.unary_order) if base_lib.unary_order else None,
            binary_order=list(base_lib.binary_order) if base_lib.binary_order else None,
            schedule=sched,
            provenance=list(base_lib.provenance),
            discovery_ops=base_lib.discovery_ops,
            discovery_cpu_s=base_lib.discovery_cpu_s + sched.discovery_cpu_s,
        )

    # Meta-optimize tier1_alpha on a stratified validation slice (4 unsolved + 4 slower solved learn tasks)
    unsolved_l = [t for t, r in zip(learn_tasks, r1_results) if r.status != 1]
    solved_l = sorted([(t, r) for t, r in zip(learn_tasks, r1_results) if r.status == 1], key=lambda p: -p[1].search_ops)
    val_slice = unsolved_l[:5] + [t for t, _ in solved_l[:3]]
    if not val_slice:
        val_slice = learn_tasks[:6]
    val_budget = op_budget

    best_alpha = 0.0
    best_score = (-1, -1e18)
    alpha_trials = []

    for alpha in (0.0, 0.55, 0.72):
        trial_sched = SearchSchedule(core_unary_ops=core_u, core_binary_ops=core_b, tier1_alpha=alpha)
        trial_lib = MacroLibrary(
            unary_macros=base_lib.unary_macros, binary_macros=base_lib.binary_macros,
            unary_order=base_lib.unary_order, binary_order=base_lib.binary_order,
            schedule=trial_sched,
        )
        solved_c = 0
        ops_c = 0
        for vt in val_slice:
            r = synthesize_task(
                dom, vt, op_budget=val_budget, alg=alg, lib=trial_lib,
                evaluator=evaluator, use_oe=True, use_unary_inv=True, use_binary_inv=use_binary_inv,
            )
            disc_ops += r.search_ops
            ops_c += r.search_ops
            if r.status == 1:
                solved_c += 1
        alpha_trials.append({"alpha": alpha, "val_solved": solved_c, "val_ops": ops_c})
        # Prefer strictly more solved; tie-break by fewer ops
        sc = (solved_c, -ops_c)
        if sc > best_score:
            best_score = sc
            best_alpha = alpha

    cpu_s = time.process_time() - t0
    final_sched = SearchSchedule(
        core_unary_ops=core_u,
        core_binary_ops=core_b,
        tier1_alpha=best_alpha,
        discovery_ops=disc_ops,
        discovery_cpu_s=cpu_s,
        provenance={
            "contracted": True,
            "core_u_size": len(core_u),
            "full_u_size": n_u,
            "core_b_size": len(core_b),
            "full_b_size": n_b,
            "selected_alpha": best_alpha,
            "trials": alpha_trials,
        },
    )
    return MacroLibrary(
        unary_macros=dict(base_lib.unary_macros),
        binary_macros=dict(base_lib.binary_macros),
        unary_order=list(base_lib.unary_order) if base_lib.unary_order else None,
        binary_order=list(base_lib.binary_order) if base_lib.binary_order else None,
        schedule=final_sched,
        provenance=list(base_lib.provenance) + [{"kind": "g5_meta_schedule", **final_sched.provenance}],
        discovery_ops=base_lib.discovery_ops + disc_ops,
        discovery_cpu_s=base_lib.discovery_cpu_s + cpu_s,
    )


def hand_macro_library(dom: DomainSpec) -> MacroLibrary:
    u_m, b_m = {}, {}
    for k, tmpl in dom.hand_macros.items():
        if "$1" in ast_to_str(tmpl):
            b_m[k] = tmpl
        else:
            u_m[k] = tmpl
    return MacroLibrary(unary_macros=u_m, binary_macros=b_m, provenance=[{"kind": "human_baseline"}])


def random_macro_library(dom: DomainSpec, like: MacroLibrary, seed: int) -> MacroLibrary:
    rng = random.Random(seed + 777)
    uops = sorted(dom.unary_ops.keys())
    bops = sorted(dom.binary_ops.keys())
    u_m = {f"m_rand_u{i}": (rng.choice(uops), (rng.choice(uops), "$0")) for i in range(max(1, len(like.unary_macros)))} if len(uops) >= 2 else {}
    b_m = {f"m_rand_b{i}": (rng.choice(uops), (rng.choice(bops), "$0", "$1")) for i in range(len(like.binary_macros))} if (uops and bops) else {}
    u_ord = list(uops)
    rng.shuffle(u_ord)
    b_ord = list(bops)
    rng.shuffle(b_ord)
    return MacroLibrary(unary_macros=u_m, binary_macros=b_m, unary_order=u_ord, binary_order=b_ord, provenance=[{"kind": "random_placebo"}])


def random_meta_evaluator(seed: int, pool_limit: int = 10) -> MetaEvaluator:
    rng = random.Random(seed + 8888)
    w = [rng.uniform(-2.0, 2.0) for _ in FEATURE_NAMES]
    return MetaEvaluator(mode="random", weights=w, pool_limit=pool_limit, adaptive_pool=True, provenance={"kind": "random_placebo"})
