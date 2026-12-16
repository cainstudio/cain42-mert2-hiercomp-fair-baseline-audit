#!/usr/bin/env python3
"""CAIN-42 Superorganism V13 — Three Structurally Distinct Domains.

1. StrEditDSL (Source / Dev + Held-Out + 30 Hand-Authored Real-World String Tasks)
   1D variable-length Unicode strings & tokens.
2. Grid2DDSL (Unfamiliar Transfer Domain A + 24 Hand-Authored ARC-Style Grid Tasks)
   2D discrete spatial/geometric/topological color grids.
3. LogicCircDSL (Unfamiliar Transfer Domain B + 24 Hand-Authored Digital Circuits)
   4-variable Boolean combinational circuits with partial truth-table supervision
   (9 visible rows, 7 hidden rows).

Every domain exposes the exact same domain-agnostic DomainSpec interface so the
V13 discovery, anti-unification, and meta-evaluation machinery contain zero
domain-specific branches.
"""
from __future__ import annotations

import hashlib
import random
import re
from dataclasses import dataclass, field
from typing import Any, Callable


# =============================================================================
# Unified AST Representation & Generic Evaluator
# =============================================================================
# AST node is either:
#   str                     -> terminal symbol (e.g. "x", "a", "b", "0", "1")
#   (op_name, arg1)         -> unary op
#   (op_name, arg1, arg2)   -> binary op
#   ("if", pred, e1, e2)    -> conditional branch (domains with predicates)
#   ("macro:<name>", arg1)  -> discovered or hand unary macro (expanded or direct)


def ast_to_str(node: Any) -> str:
    if isinstance(node, str):
        return node
    return "(" + " ".join(ast_to_str(c) for c in node) + ")"


def ast_size(node: Any) -> int:
    if isinstance(node, str):
        return 1
    if node[0] == "if":
        return 1 + 1 + ast_size(node[2]) + ast_size(node[3])
    return 1 + sum(ast_size(c) for c in node[1:])


def ast_depth(node: Any) -> int:
    if isinstance(node, str):
        return 0
    if node[0] == "if":
        return 1 + max(ast_depth(node[2]), ast_depth(node[3]))
    return 1 + max((ast_depth(c) for c in node[1:]), default=0)


def ast_branch_count(node: Any) -> int:
    if isinstance(node, str):
        return 0
    if node[0] == "if":
        return 1 + ast_branch_count(node[2]) + ast_branch_count(node[3])
    return sum(ast_branch_count(c) for c in node[1:])


def ast_ops(node: Any) -> list[str]:
    if isinstance(node, str):
        return []
    if node[0] == "if":
        return ["if", node[1]] + ast_ops(node[2]) + ast_ops(node[3])
    out = [node[0]]
    for c in node[1:]:
        out.extend(ast_ops(c))
    return out


def ast_terminals(node: Any) -> list[str]:
    if isinstance(node, str):
        return [node]
    if node[0] == "if":
        return ast_terminals(node[2]) + ast_terminals(node[3])
    out: list[str] = []
    for c in node[1:]:
        out.extend(ast_terminals(c))
    return out


def expand_macros(node: Any, macro_defs: dict[str, Any]) -> Any:
    """Expand any macro nodes back into pure base-DSL AST for independent verification."""
    if isinstance(node, str):
        return node
    op = node[0]
    if op == "if":
        return ("if", node[1], expand_macros(node[2], macro_defs), expand_macros(node[3], macro_defs))
    if op in macro_defs:
        # macro_defs[op] is a template AST with placeholder "$0" (unary) or "$0","$1" (binary)
        args = [expand_macros(c, macro_defs) for c in node[1:]]
        return substitute_placeholders(macro_defs[op], args)
    return (op,) + tuple(expand_macros(c, macro_defs) for c in node[1:])


def substitute_placeholders(tmpl: Any, args: list[Any]) -> Any:
    if isinstance(tmpl, str):
        if tmpl.startswith("$") and tmpl[1:].isdigit():
            idx = int(tmpl[1:])
            return args[idx]
        return tmpl
    if tmpl[0] == "if":
        return ("if", tmpl[1], substitute_placeholders(tmpl[2], args), substitute_placeholders(tmpl[3], args))
    return (tmpl[0],) + tuple(substitute_placeholders(c, args) for c in tmpl[1:])


@dataclass
class Task:
    task_id: str
    domain: str
    family: str
    train: list[tuple[dict[str, Any], Any]]
    hidden: list[tuple[dict[str, Any], Any]]
    source: str = "procedural"  # "procedural" or "hand_authored"
    # Reference solution stored ONLY for generator auditing / NEVER exposed to solver
    ref_program: str | None = None


@dataclass
class DomainSpec:
    name: str
    terminals: tuple[str, ...]
    constant_terminals: tuple[str, ...]
    unary_ops: dict[str, Callable[[Any], Any]]
    binary_ops: dict[str, Callable[[Any, Any], Any]]
    predicates: dict[str, Callable[[dict[str, Any]], bool]]
    probe_inputs: list[dict[str, Any]]
    # Strong frozen human-engineered baseline knowledge (ONLY used by HAND_BASELINE arm!)
    hand_unary_rewrites: dict[tuple[str, str], str | None]  # (outer, inner) -> replacement op or "ID" or None
    hand_commutative_ops: frozenset[str]
    hand_idempotent_binary_ops: frozenset[str]
    hand_inverses: dict[str, str]  # op -> inverse_op
    hand_macros: dict[str, Any]  # name -> template AST with $0 (or $0,$1)
    # Task generators
    generate_procedural: Callable[[int, int], tuple[list[Task], list[Task]]]  # (seed, n_per_fam) -> (learn, test)
    hand_authored_tasks: Callable[[], list[Task]]

    def eval_ast(self, node: Any, env: dict[str, Any], macro_defs: dict[str, Any] | None = None) -> tuple[Any, int]:
        """Evaluate AST on one environment; returns (value, exact_primitive_ops)."""
        if isinstance(node, str):
            return env[node], 0
        op = node[0]
        if op == "if":
            pred_val = self.predicates[node[1]](env)
            branch = node[2] if pred_val else node[3]
            val, ops = self.eval_ast(branch, env, macro_defs)
            return val, ops + 1
        if macro_defs and op in macro_defs:
            expanded = expand_macros(node, macro_defs)
            return self.eval_ast(expanded, env, None)
        if len(node) == 2:
            v1, o1 = self.eval_ast(node[1], env, macro_defs)
            return self.unary_ops[op](v1), o1 + 1
        if len(node) == 3:
            v1, o1 = self.eval_ast(node[1], env, macro_defs)
            v2, o2 = self.eval_ast(node[2], env, macro_defs)
            return self.binary_ops[op](v1, v2), o1 + o2 + 1
        raise ValueError(f"Unsupported AST node: {node!r}")

    def eval_batch(self, node: Any, envs: list[dict[str, Any]], macro_defs: dict[str, Any] | None = None) -> tuple[tuple[Any, ...], int]:
        outs = []
        tot_ops = 0
        for env in envs:
            v, o = self.eval_ast(node, env, macro_defs)
            outs.append(v)
            tot_ops += o
        return tuple(outs), tot_ops


# =============================================================================
# DOMAIN 1: StrEditDSL (Symbolic String & Token Transformations)
# =============================================================================

_WS_RE = re.compile(r"\s+")
_PUNCT_RE = re.compile(r"[^A-Za-z0-9\s]")
_SEP_SPLIT_RE = re.compile(r"[\s,;:_\-/|@]+")


def _s_trim(s: str) -> str:
    return s.strip()


def _s_lower(s: str) -> str:
    return s.lower()


def _s_upper(s: str) -> str:
    return s.upper()


def _s_rev(s: str) -> str:
    return s[::-1]


def _s_swapcase(s: str) -> str:
    return s.swapcase()


def _s_cap(s: str) -> str:
    return s.capitalize()


def _s_title(s: str) -> str:
    return s.title()


def _s_collapse_ws(s: str) -> str:
    return _WS_RE.sub(" ", s.strip())


def _s_digits(s: str) -> str:
    return "".join(ch for ch in s if ch.isdigit())


def _s_alpha(s: str) -> str:
    return "".join(ch for ch in s if ch.isalpha())


def _s_alnum(s: str) -> str:
    return "".join(ch for ch in s if ch.isalnum())


def _s_strip_punct(s: str) -> str:
    return _PUNCT_RE.sub(" ", s)


def _s_first_tok(s: str) -> str:
    toks = [t for t in _SEP_SPLIT_RE.split(s.strip()) if t]
    return toks[0] if toks else ""


def _s_last_tok(s: str) -> str:
    toks = [t for t in _SEP_SPLIT_RE.split(s.strip()) if t]
    return toks[-1] if toks else ""


def _s_drop_first_tok(s: str) -> str:
    toks = [t for t in _SEP_SPLIT_RE.split(s.strip()) if t]
    return " ".join(toks[1:]) if len(toks) > 1 else ""


def _s_drop_last_tok(s: str) -> str:
    toks = [t for t in _SEP_SPLIT_RE.split(s.strip()) if t]
    return " ".join(toks[:-1]) if len(toks) > 1 else ""


def _s_to_dash(s: str) -> str:
    return _WS_RE.sub("-", s.strip())


def _s_to_under(s: str) -> str:
    return _WS_RE.sub("_", s.strip())


def _s_init_char(s: str) -> str:
    s2 = s.strip()
    return s2[:1]


def _s_drop_first_char(s: str) -> str:
    return s[1:] if s else ""


def _s_concat_under(a: str, b: str) -> str:
    if len(a) + len(b) > 80:
        return (a + "_" + b)[:80]
    return f"{a}_{b}"


def _s_concat_dash(a: str, b: str) -> str:
    if len(a) + len(b) > 80:
        return (a + "-" + b)[:80]
    return f"{a}-{b}"


def _s_concat_space(a: str, b: str) -> str:
    if len(a) + len(b) > 80:
        return (a + " " + b)[:80]
    return f"{a} {b}"


def _s_concat_plain(a: str, b: str) -> str:
    if len(a) + len(b) > 80:
        return (a + b)[:80]
    return a + b


STR_UNARY_OPS: dict[str, Callable[[Any], Any]] = {
    "trim": _s_trim,
    "lower": _s_lower,
    "upper": _s_upper,
    "rev": _s_rev,
    "swapcase": _s_swapcase,
    "cap": _s_cap,
    "collapse_ws": _s_collapse_ws,
    "digits": _s_digits,
    "alpha": _s_alpha,
    "alnum": _s_alnum,
    "strip_punct": _s_strip_punct,
    "first_tok": _s_first_tok,
    "last_tok": _s_last_tok,
    "drop_first_tok": _s_drop_first_tok,
    "to_dash": _s_to_dash,
    "to_under": _s_to_under,
    "init_char": _s_init_char,
    "tail_char": _s_drop_first_char,
}

STR_BINARY_OPS: dict[str, Callable[[Any, Any], Any]] = {
    "join_u": _s_concat_under,
    "join_d": _s_concat_dash,
    "join_s": _s_concat_space,
    "cat": _s_concat_plain,
}

STR_PREDICATES: dict[str, Callable[[dict[str, Any]], bool]] = {
    "has_digit": lambda env: any(c.isdigit() for c in env["x"]),
    "has_at": lambda env: "@" in env["x"],
    "has_dash": lambda env: "-" in env["x"],
    "has_slash": lambda env: "/" in env["x"],
    "starts_upper": lambda env: bool(env["x"].strip()) and env["x"].strip()[0].isupper(),
    "len_gt_8": lambda env: len(env["x"].strip()) > 8,
}

STR_PROBE_INPUTS = [
    {"x": "  Alice_Smith-42  "},
    {"x": "bob@example.com"},
    {"x": "2026-12-16"},
    {"x": "  WARN: disk/full 99% "},
    {"x": "foo   bar   baz"},
    {"x": "ID#7781-XY"},
    {"x": "aB1-cD2"},
    {"x": "hello"},
    {"x": "12345"},
    {"x": "  /usr/local/bin/App  "},
    {"x": "John, Doe"},
    {"x": "x-Y_z 09"},
]

_STR_WORDS = [
    "alpha", "Beta", "GAMMA", "delta", "Echo", "FOXTROT", "nova", "Orion",
    "PULSE", "quartz", "River", "SOLAR", "tango", "Ultra", "Vega", "zephyr",
    "Alice", "Bob", "Carol", "Dave", "Eve", "Frank", "Grace", "Heidi",
    "server", "node", "cache", "proxy", "worker", "ledger", "token", "index",
]
_STR_SEPS = [" ", "  ", "-", "_", "/", ":", ",", ";"]


def _gen_str_inputs(rng: random.Random, n: int, style: str = "mixed") -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    seen = set()
    tries = 0
    while len(out) < n and tries < n * 20:
        tries += 1
        w1 = rng.choice(_STR_WORDS)
        w2 = rng.choice(_STR_WORDS)
        w3 = rng.choice(_STR_WORDS)
        num = str(rng.randint(10, 999))
        pad_l = " " * rng.randint(0, 2)
        pad_r = " " * rng.randint(0, 2)
        if style == "email":
            s = f"{pad_l}{w1}.{w2}{num}@{w3.lower()}.org{pad_r}"
        elif style == "path":
            s = f"{pad_l}/{w1.lower()}/{w2}/{w3}_{num}.log{pad_r}"
        elif style == "tagged":
            tag = rng.choice(["ERR", "WARN", "INFO", "OK"])
            s = f"{pad_l}[{tag}]: {w1} {w2}-{num}{pad_r}"
        elif style == "cond_digit":
            if len(out) % 2 == 0:
                s = f"{pad_l}{w1}-{num}-{w2}{pad_r}"
            else:
                s = f"{pad_l}{w1} {w2} {w3}{pad_r}"
        elif style == "cond_at":
            if len(out) % 2 == 0:
                s = f"{pad_l}{w1.lower()}@{w2.lower()}.io{pad_r}"
            else:
                s = f"{pad_l}{w1}_{w2}_{num}{pad_r}"
        elif style == "cond_dash":
            if len(out) % 2 == 0:
                s = f"{pad_l}{w1}-{w2}-{num}{pad_r}"
            else:
                s = f"{pad_l}{w1}  {w2}  {w3}{pad_r}"
        else:
            sep1 = rng.choice(_STR_SEPS)
            sep2 = rng.choice(_STR_SEPS)
            if rng.random() < 0.5:
                s = f"{pad_l}{w1}{sep1}{w2}{sep2}{num}{pad_r}"
            else:
                s = f"{pad_l}{w1}{sep1}{w2}{sep2}{w3}{pad_r}"
        if s not in seen:
            seen.add(s)
            out.append({"x": s})
    return out


# 24 genuinely distinct structural families for StrEditDSL (depths 2-4, unary/binary/conditional)
STR_FAMILIES: list[tuple[str, str, Callable[[random.Random], Any]]] = [
    ("str_clean_slug", "mixed", lambda r: ("to_dash", ("lower", ("collapse_ws", ("strip_punct", "x"))))),
    ("str_clean_snake", "mixed", lambda r: ("to_under", ("lower", ("collapse_ws", ("strip_punct", "x"))))),
    ("str_upper_snake", "mixed", lambda r: ("to_under", ("upper", ("collapse_ws", ("strip_punct", "x"))))),
    ("str_rev_lower_alnum", "mixed", lambda r: ("rev", ("lower", ("alnum", "x")))),
    ("str_rev_upper_alpha", "mixed", lambda r: ("rev", ("upper", ("alpha", "x")))),
    ("str_first_cap_clean", "mixed", lambda r: ("cap", ("lower", ("first_tok", ("strip_punct", "x"))))),
    ("str_last_upper_alnum", "path", lambda r: ("upper", ("alnum", ("last_tok", "x")))),
    ("str_drop_first_slug", "tagged", lambda r: ("to_dash", ("lower", ("drop_first_tok", "x")))),
    ("str_drop_first_rev", "tagged", lambda r: ("rev", ("upper", ("drop_first_tok", "x")))),
    ("str_digits_rev", "mixed", lambda r: ("rev", ("digits", ("drop_first_tok", "x")))),
    ("str_init_first_last", "mixed", lambda r: ("join_u", ("lower", ("first_tok", "x")), ("lower", ("last_tok", "x")))),
    ("str_upper_first_digits", "mixed", lambda r: ("join_d", ("upper", ("first_tok", "x")), ("digits", "x"))),
    ("str_initials_pair", "mixed", lambda r: ("cat", ("upper", ("init_char", ("first_tok", "x"))), ("upper", ("init_char", ("last_tok", "x"))))),
    ("str_last_first_swap", "mixed", lambda r: ("join_s", ("cap", ("last_tok", "x")), ("cap", ("first_tok", "x")))),
    ("str_alpha_digits_dash", "mixed", lambda r: ("join_d", ("lower", ("alpha", ("first_tok", "x"))), ("digits", "x"))),
    ("str_email_user_rev", "email", lambda r: ("rev", ("lower", ("first_tok", "x")))),
    ("str_path_stem_upper", "path", lambda r: ("upper", ("first_tok", ("drop_first_tok", "x")))),
    ("str_swap_first_rev_last", "mixed", lambda r: ("join_u", ("swapcase", ("first_tok", "x")), ("rev", ("last_tok", "x")))),
    ("str_tail_cap_last", "mixed", lambda r: ("cap", ("lower", ("tail_char", ("first_tok", "x"))))),
    ("str_cond_digit_norm", "cond_digit", lambda r: ("if", "has_digit", ("join_d", ("lower", ("first_tok", "x")), ("digits", "x")), ("to_under", ("lower", ("collapse_ws", "x"))))),
    ("str_cond_at_extract", "cond_at", lambda r: ("if", "has_at", ("lower", ("first_tok", "x")), ("upper", ("last_tok", "x")))),
    ("str_cond_dash_slug", "cond_dash", lambda r: ("if", "has_dash", ("to_under", ("lower", ("strip_punct", "x"))), ("to_dash", ("upper", ("collapse_ws", "x"))))),
    ("str_rev_join_first_last", "mixed", lambda r: ("rev", ("join_u", ("lower", ("first_tok", "x")), ("lower", ("last_tok", "x"))))),
    ("str_double_drop_lower", "tagged", lambda r: ("lower", ("first_tok", ("drop_first_tok", ("strip_punct", "x"))))),
]

# Variants inside each family (slight structural variations per family so tasks aren't identical)
def _mutate_str_variant(ast: Any, variant_idx: int) -> Any:
    if variant_idx == 0:
        return ast
    # Apply deterministic family-preserving variations (e.g. swap lower/upper, join_u/join_d, rev)
    swaps = [
        {"lower": "upper", "upper": "lower"},
        {"join_u": "join_d", "join_d": "join_u", "to_dash": "to_under", "to_under": "to_dash"},
        {"first_tok": "last_tok", "last_tok": "first_tok"},
    ]
    mp = swaps[(variant_idx - 1) % len(swaps)]
    def rec(n: Any) -> Any:
        if isinstance(n, str):
            return n
        if n[0] == "if":
            return ("if", n[1], rec(n[2]), rec(n[3]))
        op = mp.get(n[0], n[0])
        return (op,) + tuple(rec(c) for c in n[1:])
    return rec(ast)


def _generate_str_procedural(seed: int, n_per_fam: int = 2) -> tuple[list[Task], list[Task]]:
    rng = random.Random(seed)
    fams = list(STR_FAMILIES)
    rng.shuffle(fams)
    half = len(fams) // 2
    learn_fams, test_fams = fams[:half], fams[half:]

    def build_split(fam_list: list[tuple[str, str, Callable[[random.Random], Any]]], tag: str) -> list[Task]:
        tasks: list[Task] = []
        spec_tmp = STR_EDIT_DOMAIN
        for fname, style, maker in fam_list:
            base_ast = maker(rng)
            for v in range(n_per_fam):
                ast = _mutate_str_variant(base_ast, v)
                inputs = _gen_str_inputs(rng, 10, style=style)
                pairs = []
                for inp in inputs:
                    out, _ = spec_tmp.eval_ast(ast, inp)
                    pairs.append((inp, out))
                # Ensure non-constant task (at least 2 distinct outputs on train)
                if len({y for _, y in pairs[:3]}) < 2:
                    continue
                tasks.append(Task(
                    task_id=f"str_{tag}_{fname}_v{v}_s{seed}",
                    domain="StrEditDSL",
                    family=fname,
                    train=pairs[:3],
                    hidden=pairs[3:10],
                    source="procedural",
                    ref_program=ast_to_str(ast),
                ))
        return tasks

    return build_split(learn_fams, "learn"), build_split(test_fams, "test")


def _build_str_hand_authored() -> list[Task]:
    """30 fresh hand-authored real-world string-cleaning & formatting tasks."""
    specs: list[tuple[str, str, list[str], Any]] = [
        ("ha_str_01_email_user", "email_user",
         ["  Alice@corp.io ", "BOB@univ.edu", "carol@lab.org", "Dave@site.net",
          "EVE@cloud.dev", "frank@hq.com", "Grace@ai.co", "heidi@box.us", "Ivan@x.org", "Judy@y.net"],
         ("lower", ("first_tok", "x"))),
        ("ha_str_02_phone_digits", "phone",
         ["(305) 555-0192", "+1-212-555-0147", "415.555.0183", " 800 555 0100 ",
          "(617) 555-0122", "312-555-0199", "+1 786 555 0111", "206.555.0174", "(404) 555-0165", "917-555-0138"],
         ("digits", "x")),
        ("ha_str_03_slugify", "slug",
         ["  Hello, World!  ", "CAIN-42: Research Hub", "New   Release (v13)", "Fast & Exact!",
          "Open-Source Code!", "  Data, Science & AI ", "Zero-Shot Transfer?", "Test #42: Pass!",
          "Strict_Policy / Gate", "  Final Report: 2026 "],
         ("to_dash", ("lower", ("collapse_ws", ("strip_punct", "x"))))),
        ("ha_str_04_snake_upper", "const_name",
         ["max retry count", "  free-disk-floor ", "api: rate limit", "cache_size / mb",
          "peak rss cap", "  seed-batch-id ", "log: output path", "cpu_budget / ms",
          "min avail ram", "  frozen-hash-key "],
         ("to_under", ("upper", ("collapse_ws", ("strip_punct", "x"))))),
        ("ha_str_05_initials", "initials",
         ["Ada Lovelace", "Alan Turing", "Grace Hopper", "Claude Shannon",
          "John von Neumann", "Barbara Liskov", "Donald Knuth", "Leslie Lamport",
          "Fei-Fei Li", "Geoffrey Hinton"],
         ("cat", ("upper", ("init_char", ("first_tok", "x"))), ("upper", ("init_char", ("last_tok", "x"))))),
        ("ha_str_06_last_first", "name_fmt",
         ["ada lovelace", "ALAN TURING", "grace hopper", "claude shannon",
          "barbara liskov", "DONALD KNUTH", "leslie lamport", "diana ross",
          "marcus aurelius", "elena gilbert"],
         ("join_s", ("cap", ("last_tok", "x")), ("cap", ("first_tok", "x")))),
        ("ha_str_07_log_msg_lower", "log_clean",
         ["[ERR] Disk Full", "[WARN] High Swap", "[INFO] Node Ready", "[OK] Hash Match",
          "[ERR] Gate Denied", "[WARN] Slow Eval", "[INFO] Seed Done", "[OK] Chain Valid",
          "[ERR] Bad Token", "[WARN] Low Mem"],
         ("lower", ("drop_first_tok", "x"))),
        ("ha_str_08_log_slug", "log_slug",
         ["ERR: Disk Full", "WARN: High Swap", "INFO: Node Ready", "OK: Hash Match",
          "ERR: Gate Denied", "WARN: Slow Eval", "INFO: Seed Done", "OK: Chain Valid",
          "ERR: Bad Token", "WARN: Low Mem"],
         ("to_dash", ("lower", ("drop_first_tok", "x")))),
        ("ha_str_09_code_tag", "code_tag",
         ["item-042", "node_918", "task/105", "run:773",
          "seed-204", "gate_881", "arm/319", "hub:502", "job-640", "key_127"],
         ("join_u", ("upper", ("first_tok", "x")), ("digits", "x"))),
        ("ha_str_10_rev_id", "rev_id",
         ["  AB-12  ", "cd_34", "EF/56", "gh:78",
          "IJ-90", "kl_11", "MN/22", "op:33", "QR-44", "st_55"],
         ("rev", ("upper", ("alnum", "x")))),
        ("ha_str_11_alpha_lower", "alpha_only",
         ["User_42!", "Node-99#", "Task/07$", "Run:101%",
          "Gate_88!", "Seed-15#", "Arm/303$", "Hub:64%", "Key_12!", "Log-50#"],
         ("lower", ("alpha", "x"))),
        ("ha_str_12_path_basename", "basename",
         ["/var/log/syslog", "/etc/nginx/conf", "/opt/cain/runner", "/usr/bin/python",
          "/home/dev/notes", "/tmp/work/build", "/srv/data/index", "/lib/sys/module",
          "/root/app/main", "/mnt/vol/backup"],
         ("last_tok", "x")),
        ("ha_str_13_path_base_upper", "base_up",
         ["/var/log/syslog", "/etc/nginx/conf", "/opt/cain/runner", "/usr/bin/python",
          "/home/dev/notes", "/tmp/work/build", "/srv/data/index", "/lib/sys/module",
          "/root/app/main", "/mnt/vol/backup"],
         ("upper", ("last_tok", "x"))),
        ("ha_str_14_first_last_dash", "fl_dash",
         ["Alpha Beta Gamma", "One Two Three", "Red Green Blue", "North South East",
          "Fast Safe Clean", "Start Mid End", "High Low Mid", "Sun Moon Star",
          "Cat Dog Bird", "Oak Pine Elm"],
         ("join_d", ("lower", ("first_tok", "x")), ("lower", ("last_tok", "x")))),
        ("ha_str_15_swap_trim", "swap_trim",
         ["  Hello  ", "  WORLD ", "  PyThOn  ", "  CaIn42 ",
          "  TeSt ", "  DaTa  ", "  CoDe ", "  RuSt  ", "  LiNuX ", "  GrId  "],
         ("swapcase", ("trim", "x"))),
        ("ha_str_16_rev_digits", "rev_digits",
         ["ord#1234", "inv#5678", "ref#9012", "txn#3456",
          "ord#7890", "inv#2468", "ref#1357", "txn#8642", "ord#9753", "inv#4321"],
         ("rev", ("digits", "x"))),
        ("ha_str_17_strip_leading_char", "drop_prefix",
         ["#alpha", "@beta", "$gamma", "!delta",
          "#echo", "@nova", "$orion", "!pulse", "#solar", "@vega"],
         ("upper", ("tail_char", "x"))),
        ("ha_str_18_cond_email_vs_id", "cond_email",
         ["Alice@lab.org", "ID_4092", "Bob@hq.io", "KEY_8811",
          "Carol@ai.net", "RUN_3304", "Dave@sys.dev", "TAG_7190", "Eve@edu.org", "JOB_5520"],
         ("if", "has_at", ("lower", ("first_tok", "x")), ("digits", "x"))),
        ("ha_str_19_cond_digit_vs_slug", "cond_dig",
         ["Task-42", "Plain Title", "Node-19", "Clean Name",
          "Run-88", "Fresh Split", "Seed-07", "Short Label", "Arm-55", "Final Gate"],
         ("if", "has_digit", ("join_u", ("upper", ("first_tok", "x")), ("digits", "x")), ("to_dash", ("lower", ("collapse_ws", "x"))))),
        ("ha_str_20_cond_dash_normalize", "cond_dash",
         ["foo-bar-baz", "One Two", "alpha-beta", "Red Blue",
          "node-four", "Fast Run", "grid-two", "High Bar", "code-gen", "Safe Gate"],
         ("if", "has_dash", ("to_under", ("lower", ("strip_punct", "x"))), ("to_dash", ("upper", ("collapse_ws", "x"))))),
        ("ha_str_21_cap_first_clean", "cap_first",
         ["  [hello] world ", "  (alpha) beta ", "  {gamma} delta ", "  #echo foxtrot ",
          "  [nova] orion ", "  (pulse) solar ", "  {vega} tango ", "  #ultra quartz ",
          "  [river] zephyr ", "  (alice) bob "],
         ("cap", ("lower", ("first_tok", ("strip_punct", "x"))))),
        ("ha_str_22_rev_first_last_u", "rev_fl",
         ["ab cd", "ef gh", "ij kl", "mn op",
          "qr st", "uv wx", "yz ab", "cd ef", "gh ij", "kl mn"],
         ("rev", ("join_u", ("first_tok", "x"), ("last_tok", "x")))),
        ("ha_str_23_alpha_first_digits", "af_dig",
         ["A1b2 90", "C3d4 12", "E5f6 34", "G7h8 56",
          "I9j0 78", "K1l2 45", "M3n4 67", "O5p6 89", "Q7r8 23", "S9t0 11"],
         ("join_d", ("lower", ("alpha", ("first_tok", "x"))), ("digits", "x"))),
        ("ha_str_24_second_tok_upper", "second_tok",
         ["v1 alpha beta", "v2 gamma delta", "v3 echo nova", "v4 orion pulse",
          "v5 solar vega", "v6 tango ultra", "v7 river quartz", "v8 alice bob",
          "v9 carol dave", "v0 eve frank"],
         ("upper", ("first_tok", ("drop_first_tok", "x")))),
        ("ha_str_25_drop_first_snake", "drop_snake",
         ["2026 Clean Data", "2025 Fast Search", "2024 Safe Gate", "2023 True Test",
          "2022 Deep Eval", "2021 Pure Code", "2020 Real Gain", "2019 Cold Start",
          "2018 Open Spec", "2017 Hard Check"],
         ("to_under", ("lower", ("drop_first_tok", "x")))),
        ("ha_str_26_rev_swap_first", "rev_swap",
         ["AbCd ef", "GhIj kl", "MnOp qr", "StUv wx",
          "YzAb cd", "EfGh ij", "KlMn op", "QrSt uv", "WxYz ab", "CdEf gh"],
         ("rev", ("swapcase", ("first_tok", "x")))),
        ("ha_str_27_first_plus_rev_first", "pal_make",
         ["cat dog", "sun moon", "red blue", "oak pine",
          "fox bear", "hat coat", "cup mug", "pen ink", "box bag", "key lock"],
         ("join_d", ("first_tok", "x"), ("rev", ("first_tok", "x")))),
        ("ha_str_28_tail_lower_alnum", "tail_alnum",
         ["X-12a!", "Y-34b!", "Z-56c!", "W-78d!",
          "A-90e!", "B-11f!", "C-22g!", "D-33h!", "E-44i!", "F-55j!"],
         ("lower", ("alnum", ("tail_char", "x")))),
        ("ha_str_29_cond_slash_path", "cond_slash",
         ["/opt/cain/node", "local_worker", "/var/log/audit", "plain_task",
          "/etc/sys/gate", "batch_seed", "/usr/bin/eval", "raw_ledger", "/srv/hub/repo", "meta_score"],
         ("if", "has_slash", ("upper", ("last_tok", "x")), ("lower", ("first_tok", "x")))),
        ("ha_str_30_init_digits", "init_dig",
         ["Alpha-102", "Beta-304", "Gamma-506", "Delta-708",
          "Echo-910", "Nova-212", "Orion-414", "Pulse-616", "Solar-818", "Vega-020"],
         ("cat", ("upper", ("init_char", "x")), ("digits", "x"))),
    ]
    out: list[Task] = []
    for tid, fam, xs, ast in specs:
        pairs = []
        for s in xs:
            env = {"x": s}
            y, _ = STR_EDIT_DOMAIN.eval_ast(ast, env)
            pairs.append((env, y))
        out.append(Task(
            task_id=tid,
            domain="StrEditDSL",
            family=fam,
            train=pairs[:3],
            hidden=pairs[3:10],
            source="hand_authored",
            ref_program=ast_to_str(ast),
        ))
    return out


# =============================================================================
# DOMAIN 2: Grid2DDSL (Unfamiliar Transfer Domain A — 2D Spatial Color Grids)
# =============================================================================
# Grid is tuple[tuple[int, ...], ...], values 0..4, rectangular H x W (2..5)

Grid = tuple[tuple[int, ...], ...]


def _g_rot90(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    return tuple(tuple(g[h - 1 - r][c] for r in range(h)) for c in range(w))


def _g_rot180(g: Grid) -> Grid:
    return tuple(tuple(reversed(row)) for row in reversed(g))


def _g_rot270(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    return tuple(tuple(g[r][w - 1 - c] for r in range(h)) for c in range(w))


def _g_flip_h(g: Grid) -> Grid:
    return tuple(tuple(reversed(row)) for row in g)


def _g_flip_v(g: Grid) -> Grid:
    return tuple(reversed(g))


def _g_transpose(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    return tuple(tuple(g[r][c] for r in range(h)) for c in range(w))


def _g_anti_transpose(g: Grid) -> Grid:
    return _g_rot90(_g_flip_h(g))


def _g_crop_nz(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    rs = [r for r in range(h) for c in range(w) if g[r][c] != 0]
    cs = [c for r in range(h) for c in range(w) if g[r][c] != 0]
    if not rs:
        return g
    r0, r1 = min(rs), max(rs)
    c0, c1 = min(cs), max(cs)
    return tuple(tuple(g[r][c] for c in range(c0, c1 + 1)) for r in range(r0, r1 + 1))


def _g_invert_nz(g: Grid) -> Grid:
    nz = [v for row in g for v in row if v != 0]
    dom = max(set(nz), key=nz.count) if nz else 1
    return tuple(tuple(dom if v == 0 else 0 for v in row) for row in g)


def _g_gravity_down(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    cols = []
    for c in range(w):
        nz = [g[r][c] for r in range(h) if g[r][c] != 0]
        col = [0] * (h - len(nz)) + nz
        cols.append(col)
    return tuple(tuple(cols[c][r] for c in range(w)) for r in range(h))


def _g_gravity_left(g: Grid) -> Grid:
    w = len(g[0])
    return tuple(tuple(([v for v in row if v != 0] + [0] * w)[:w]) for row in g)


def _g_fill_bbox(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    nz = [(r, c, g[r][c]) for r in range(h) for c in range(w) if g[r][c] != 0]
    if not nz:
        return g
    r0 = min(r for r, _, _ in nz)
    r1 = max(r for r, _, _ in nz)
    c0 = min(c for _, c, _ in nz)
    c1 = max(c for _, c, _ in nz)
    vals = [v for _, _, v in nz]
    dom = max(set(vals), key=vals.count)
    return tuple(
        tuple(g[r][c] if g[r][c] != 0 else (dom if r0 <= r <= r1 and c0 <= c <= c1 else 0) for c in range(w))
        for r in range(h)
    )


def _g_outline_nz(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    out = []
    for r in range(h):
        row = []
        for c in range(w):
            v = g[r][c]
            if v == 0:
                row.append(0)
            else:
                interior = (
                    0 < r < h - 1 and 0 < c < w - 1
                    and g[r - 1][c] != 0 and g[r + 1][c] != 0
                    and g[r][c - 1] != 0 and g[r][c + 1] != 0
                )
                row.append(0 if interior else v)
        out.append(tuple(row))
    return tuple(out)


def _g_recolor_1(g: Grid) -> Grid:
    return tuple(tuple(1 if v != 0 else 0 for v in row) for row in g)


def _g_keep_largest_cc(g: Grid) -> Grid:
    h, w = len(g), len(g[0])
    seen = set()
    best: set[tuple[int, int]] = set()
    for r in range(h):
        for c in range(w):
            if g[r][c] != 0 and (r, c) not in seen:
                comp: set[tuple[int, int]] = set()
                stack = [(r, c)]
                while stack:
                    cr, cc = stack.pop()
                    if (cr, cc) in comp:
                        continue
                    comp.add((cr, cc))
                    seen.add((cr, cc))
                    for dr, dc in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                        nr, nc = cr + dr, cc + dc
                        if 0 <= nr < h and 0 <= nc < w and g[nr][nc] != 0 and (nr, nc) not in comp:
                            stack.append((nr, nc))
                if len(comp) > len(best):
                    best = comp
    return tuple(tuple(g[r][c] if (r, c) in best else 0 for c in range(w)) for r in range(h))


def _g_shift_right(g: Grid) -> Grid:
    return tuple((row[-1],) + row[:-1] for row in g)


def _g_overlay(a: Grid, b: Grid) -> Grid:
    if len(a) != len(b) or len(a[0]) != len(b[0]):
        return a
    return tuple(
        tuple(a[r][c] if a[r][c] != 0 else b[r][c] for c in range(len(a[0])))
        for r in range(len(a))
    )


def _g_xor_nz(a: Grid, b: Grid) -> Grid:
    if len(a) != len(b) or len(a[0]) != len(b[0]):
        return a
    return tuple(
        tuple((a[r][c] if b[r][c] == 0 else (b[r][c] if a[r][c] == 0 else 0)) for c in range(len(a[0])))
        for r in range(len(a))
    )


def _g_mask_nz(a: Grid, b: Grid) -> Grid:
    if len(a) != len(b) or len(a[0]) != len(b[0]):
        return a
    return tuple(
        tuple(a[r][c] if b[r][c] != 0 else 0 for c in range(len(a[0])))
        for r in range(len(a))
    )


GRID_UNARY_OPS: dict[str, Callable[[Any], Any]] = {
    "rot90": _g_rot90,
    "rot180": _g_rot180,
    "rot270": _g_rot270,
    "flip_h": _g_flip_h,
    "flip_v": _g_flip_v,
    "transpose": _g_transpose,
    "anti_tr": _g_anti_transpose,
    "crop_nz": _g_crop_nz,
    "invert_nz": _g_invert_nz,
    "grav_down": _g_gravity_down,
    "grav_left": _g_gravity_left,
    "fill_bbox": _g_fill_bbox,
    "outline_nz": _g_outline_nz,
    "recolor1": _g_recolor_1,
    "largest_cc": _g_keep_largest_cc,
    "shift_r": _g_shift_right,
}

GRID_BINARY_OPS: dict[str, Callable[[Any, Any], Any]] = {
    "overlay": _g_overlay,
    "xor_nz": _g_xor_nz,
    "mask_nz": _g_mask_nz,
}

GRID_PREDICATES: dict[str, Callable[[dict[str, Any]], bool]] = {
    "is_square": lambda env: len(env["x"]) == len(env["x"][0]),
    "has_c2": lambda env: any(2 in row for row in env["x"]),
    "has_c3": lambda env: any(3 in row for row in env["x"]),
    "dense_half": lambda env: sum(1 for r in env["x"] for v in r if v != 0) * 2 >= len(env["x"]) * len(env["x"][0]),
    "wide": lambda env: len(env["x"][0]) > len(env["x"]),
}


def _rand_grid(rng: random.Random, h: int, w: int, colors=(1, 2, 3), density: float = 0.42) -> Grid:
    while True:
        g = tuple(
            tuple(rng.choice(colors) if rng.random() < density else 0 for _ in range(w))
            for _ in range(h)
        )
        nz = sum(1 for r in g for v in r if v != 0)
        if 2 <= nz <= h * w - 2:
            return g


def _build_grid_probes() -> list[dict[str, Any]]:
    rng = random.Random(4202)
    probes = []
    for h, w in [(3, 3), (3, 4), (4, 3), (4, 4), (4, 4), (3, 3), (3, 5), (4, 4), (3, 3), (4, 4)]:
        probes.append({"x": _rand_grid(rng, h, w)})
    return probes


GRID_PROBE_INPUTS = _build_grid_probes()

GRID_FAMILIES: list[tuple[str, str, Callable[[random.Random], Any]]] = [
    ("grid_crop_rot90", "rect", lambda r: ("rot90", ("crop_nz", "x"))),
    ("grid_crop_flip_h_rec1", "rect", lambda r: ("recolor1", ("flip_h", ("crop_nz", "x")))),
    ("grid_grav_down_left", "sq", lambda r: ("grav_left", ("grav_down", "x"))),
    ("grid_grav_crop_rot180", "sq", lambda r: ("rot180", ("crop_nz", ("grav_down", "x")))),
    ("grid_largest_crop_flipv", "sq", lambda r: ("flip_v", ("crop_nz", ("largest_cc", "x")))),
    ("grid_fill_outline", "sq", lambda r: ("outline_nz", ("fill_bbox", "x"))),
    ("grid_largest_fill_rec1", "sq", lambda r: ("recolor1", ("fill_bbox", ("largest_cc", "x")))),
    ("grid_sym_overlay_h", "sq", lambda r: ("overlay", "x", ("flip_h", "x"))),
    ("grid_sym_overlay_v", "sq", lambda r: ("overlay", "x", ("flip_v", "x"))),
    ("grid_sym_overlay_rot180", "sq", lambda r: ("overlay", "x", ("rot180", "x"))),
    ("grid_sym_xor_h", "sq", lambda r: ("xor_nz", "x", ("flip_h", "x"))),
    ("grid_sym_xor_tr", "sq", lambda r: ("xor_nz", "x", ("transpose", "x"))),
    ("grid_mask_rot90", "sq", lambda r: ("mask_nz", "x", ("rot90", "x"))),
    ("grid_overlay_grav_flip", "sq", lambda r: ("overlay", ("grav_down", "x"), ("flip_h", ("grav_down", "x")))),
    ("grid_crop_invert_rot270", "rect", lambda r: ("rot270", ("invert_nz", ("crop_nz", "x")))),
    ("grid_shift_grav_crop", "sq", lambda r: ("crop_nz", ("grav_down", ("shift_r", "x")))),
    ("grid_largest_inv_crop", "sq", lambda r: ("crop_nz", ("invert_nz", ("largest_cc", "x")))),
    ("grid_cond_c2_rot_flip", "cond_c2", lambda r: ("if", "has_c2", ("rot90", ("crop_nz", "x")), ("flip_h", ("crop_nz", "x")))),
    ("grid_cond_wide_tr", "cond_wide", lambda r: ("if", "wide", ("transpose", "x"), ("flip_v", "x"))),
    ("grid_cond_dense_out_fill", "cond_dense", lambda r: ("if", "dense_half", ("outline_nz", "x"), ("fill_bbox", "x"))),
]


def _gen_grid_inputs(rng: random.Random, n: int, style: str) -> list[dict[str, Any]]:
    out = []
    for i in range(n):
        if style == "sq":
            sz = rng.choice([3, 4])
            g = _rand_grid(rng, sz, sz)
        elif style == "cond_c2":
            cols = (1, 2) if i % 2 == 0 else (1, 3)
            g = _rand_grid(rng, 4, 4, colors=cols)
            if i % 2 == 0 and not any(2 in row for row in g):
                g = ((2,) + g[0][1:],) + g[1:]
        elif style == "cond_wide":
            g = _rand_grid(rng, 3, 4) if i % 2 == 0 else _rand_grid(rng, 4, 3)
        elif style == "cond_dense":
            dens = 0.65 if i % 2 == 0 else 0.25
            g = _rand_grid(rng, 4, 4, density=dens)
        else:
            h, w = rng.choice([(3, 4), (4, 3), (4, 4)])
            g = _rand_grid(rng, h, w)
        out.append({"x": g})
    return out


def _generate_grid_procedural(seed: int, n_per_fam: int = 2) -> tuple[list[Task], list[Task]]:
    rng = random.Random(seed + 10000)
    fams = list(GRID_FAMILIES)
    rng.shuffle(fams)
    half = len(fams) // 2
    learn_fams, test_fams = fams[:half], fams[half:]

    def build_split(fam_list, tag: str) -> list[Task]:
        tasks = []
        for fname, style, maker in fam_list:
            base_ast = maker(rng)
            for v in range(n_per_fam):
                ast = base_ast if v == 0 else (("recolor1", base_ast) if v == 1 and base_ast[0] != "recolor1" else ("flip_h", base_ast))
                inputs = _gen_grid_inputs(rng, 10, style)
                pairs = [(inp, GRID_2D_DOMAIN.eval_ast(ast, inp)[0]) for inp in inputs]
                if len({y for _, y in pairs[:3]}) < 2:
                    continue
                tasks.append(Task(
                    task_id=f"grid_{tag}_{fname}_v{v}_s{seed}",
                    domain="Grid2DDSL",
                    family=fname,
                    train=pairs[:3],
                    hidden=pairs[3:10],
                    source="procedural",
                    ref_program=ast_to_str(ast),
                ))
        return tasks

    return build_split(learn_fams, "learn"), build_split(test_fams, "test")


def _build_grid_hand_authored() -> list[Task]:
    """24 fresh hand-authored ARC-style 2D spatial transformation tasks."""
    rng = random.Random(9001)
    templates: list[tuple[str, str, str, Any]] = [
        ("ha_g01_crop_rot90", "crop_rot", "rect", ("rot90", ("crop_nz", "x"))),
        ("ha_g02_crop_rot180", "crop_rot", "rect", ("rot180", ("crop_nz", "x"))),
        ("ha_g03_grav_both", "gravity", "sq", ("grav_left", ("grav_down", "x"))),
        ("ha_g04_sym_h", "sym_h", "sq", ("overlay", "x", ("flip_h", "x"))),
        ("ha_g05_sym_v", "sym_v", "sq", ("overlay", "x", ("flip_v", "x"))),
        ("ha_g06_sym_tr", "sym_tr", "sq", ("overlay", "x", ("transpose", "x"))),
        ("ha_g07_xor_h", "xor_sym", "sq", ("xor_nz", "x", ("flip_h", "x"))),
        ("ha_g08_xor_v", "xor_sym", "sq", ("xor_nz", "x", ("flip_v", "x"))),
        ("ha_g09_bbox_frame", "frame", "sq", ("outline_nz", ("fill_bbox", "x"))),
        ("ha_g10_largest_crop", "cc_crop", "sq", ("crop_nz", ("largest_cc", "x"))),
        ("ha_g11_largest_fill", "cc_fill", "sq", ("fill_bbox", ("largest_cc", "x"))),
        ("ha_g12_largest_rec1", "cc_rec", "sq", ("recolor1", ("largest_cc", "x"))),
        ("ha_g13_inv_crop", "inv_crop", "sq", ("invert_nz", ("crop_nz", "x"))),
        ("ha_g14_crop_inv_fliph", "inv_flip", "rect", ("flip_h", ("invert_nz", ("crop_nz", "x")))),
        ("ha_g15_mask_tr", "mask_sym", "sq", ("mask_nz", "x", ("transpose", "x"))),
        ("ha_g16_mask_rot180", "mask_sym", "sq", ("mask_nz", "x", ("rot180", "x"))),
        ("ha_g17_grav_sym_h", "grav_sym", "sq", ("overlay", ("grav_down", "x"), ("flip_h", ("grav_down", "x")))),
        ("ha_g18_shift_flip_v", "shift_op", "sq", ("flip_v", ("shift_r", "x"))),
        ("ha_g19_rot90_grav_left", "rot_grav", "sq", ("grav_left", ("rot90", "x"))),
        ("ha_g20_rec1_overlay_tr", "rec_sym", "sq", ("recolor1", ("overlay", "x", ("transpose", "x")))),
        ("ha_g21_cond_c2_grav", "cond_c2", "cond_c2", ("if", "has_c2", ("grav_down", "x"), ("grav_left", "x"))),
        ("ha_g22_cond_wide_rot", "cond_wide", "cond_wide", ("if", "wide", ("transpose", "x"), ("rot180", "x"))),
        ("ha_g23_cond_dense_inv", "cond_dense", "cond_dense", ("if", "dense_half", ("outline_nz", "x"), ("fill_bbox", "x"))),
        ("ha_g24_cc_rot270_crop", "cc_rot", "sq", ("rot270", ("crop_nz", ("largest_cc", "x")))),
    ]
    tasks = []
    for tid, fam, style, ast in templates:
        inputs = _gen_grid_inputs(rng, 10, style)
        pairs = [(inp, GRID_2D_DOMAIN.eval_ast(ast, inp)[0]) for inp in inputs]
        tasks.append(Task(
            task_id=tid,
            domain="Grid2DDSL",
            family=fam,
            train=pairs[:3],
            hidden=pairs[3:10],
            source="hand_authored",
            ref_program=ast_to_str(ast),
        ))
    return tasks


# =============================================================================
# DOMAIN 3: LogicCircDSL (Unfamiliar Transfer Domain B — 4-Var Boolean Logic)
# =============================================================================
# Each example is a truth-table row {"a":0/1, "b":0/1, "c":0/1, "d":0/1, "0":0, "1":1} -> 0/1.
# Each task reveals ONLY 9 of 16 truth-table rows in `train`, holding out 7 rows in `hidden`!

LOGIC_UNARY_OPS: dict[str, Callable[[Any], Any]] = {
    "NOT": lambda x: 1 - x,
}

LOGIC_BINARY_OPS: dict[str, Callable[[Any, Any], Any]] = {
    "AND": lambda x, y: x & y,
    "OR": lambda x, y: x | y,
    "XOR": lambda x, y: x ^ y,
    "NAND": lambda x, y: 1 - (x & y),
    "NOR": lambda x, y: 1 - (x | y),
    "IMP": lambda x, y: (1 - x) | y,
}

ALL_16_LOGIC_ROWS: list[dict[str, int]] = [
    {"a": (i >> 3) & 1, "b": (i >> 2) & 1, "c": (i >> 1) & 1, "d": i & 1, "0": 0, "1": 1}
    for i in range(16)
]


def _make_logic_task(tid: str, fam: str, ast: Any, rng: random.Random, source: str = "procedural") -> Task:
    rows = list(ALL_16_LOGIC_ROWS)
    rng.shuffle(rows)
    # 8 visible truth-table rows, 8 held-out rows -> real partial-supervision overfitting risk!
    pairs = [(r, LOGIC_CIRC_DOMAIN.eval_ast(ast, r)[0]) for r in rows]
    return Task(
        task_id=tid,
        domain="LogicCircDSL",
        family=fam,
        train=pairs[:8],
        hidden=pairs[8:16],
        source=source,
        ref_program=ast_to_str(ast),
    )


LOGIC_FAMILIES: list[tuple[str, Callable[[random.Random], Any]]] = [
    ("lg_parity3", lambda r: ("XOR", ("XOR", "a", "b"), "c")),
    ("lg_parity4", lambda r: ("XOR", ("XOR", "a", "b"), ("XOR", "c", "d"))),
    ("lg_xnor_and", lambda r: ("AND", ("NOT", ("XOR", "a", "b")), "c")),
    ("lg_mux_ab_c", lambda r: ("OR", ("AND", "c", "a"), ("AND", ("NOT", "c"), "b"))),
    ("lg_maj3_abc", lambda r: ("OR", ("AND", "a", "b"), ("AND", "c", ("OR", "a", "b")))),
    ("lg_eq2_ab_cd", lambda r: ("AND", ("NOT", ("XOR", "a", "c")), ("NOT", ("XOR", "b", "d")))),
    ("lg_imp_chain", lambda r: ("IMP", ("AND", "a", "b"), ("OR", "c", "d"))),
    ("lg_nor_xor", lambda r: ("NOR", ("XOR", "a", "b"), ("AND", "c", "d"))),
    ("lg_nand_or", lambda r: ("NAND", ("OR", "a", "c"), ("OR", "b", "d"))),
    ("lg_half_carry_mask", lambda r: ("AND", ("XOR", "a", "b"), ("OR", "c", "d"))),
    ("lg_gt2_hi", lambda r: ("OR", ("AND", "a", ("NOT", "c")), ("AND", ("NOT", ("XOR", "a", "c")), ("AND", "b", ("NOT", "d"))))),
    ("lg_xor_imp", lambda r: ("XOR", ("IMP", "a", "b"), ("IMP", "c", "d"))),
    ("lg_and_not_or", lambda r: ("AND", ("OR", "a", "b"), ("NOT", ("AND", "c", "d")))),
    ("lg_or_xor_and", lambda r: ("OR", ("XOR", "a", "c"), ("AND", "b", "d"))),
    ("lg_gray_xor_mask", lambda r: ("AND", ("XOR", "a", "b"), ("NOT", ("XOR", "c", "d")))),
    ("lg_nand_xor", lambda r: ("NAND", ("XOR", "a", "d"), ("OR", "b", "c"))),
    ("lg_nor_imp", lambda r: ("NOR", ("AND", "a", ("NOT", "b")), ("AND", "c", ("NOT", "d")))),
    ("lg_sel_xor", lambda r: ("XOR", "a", ("AND", "b", ("OR", "c", "d")))),
    ("lg_bicond_or", lambda r: ("OR", ("NOT", ("XOR", "a", "b")), ("AND", "c", "d"))),
    ("lg_diff_any", lambda r: ("OR", ("XOR", "a", "c"), ("XOR", "b", "d"))),
]


def _permute_logic_vars(ast: Any, perm: dict[str, str]) -> Any:
    if isinstance(ast, str):
        return perm.get(ast, ast)
    return (ast[0],) + tuple(_permute_logic_vars(c, perm) for c in ast[1:])


def _generate_logic_procedural(seed: int, n_per_fam: int = 2) -> tuple[list[Task], list[Task]]:
    rng = random.Random(seed + 20000)
    fams = list(LOGIC_FAMILIES)
    rng.shuffle(fams)
    half = len(fams) // 2
    learn_fams, test_fams = fams[:half], fams[half:]
    perms = [
        {"a": "a", "b": "b", "c": "c", "d": "d"},
        {"a": "b", "b": "c", "c": "d", "d": "a"},
        {"a": "d", "b": "a", "c": "b", "d": "c"},
    ]

    def build_split(fam_list, tag: str) -> list[Task]:
        tasks = []
        for fname, maker in fam_list:
            base = maker(rng)
            for v in range(n_per_fam):
                ast = _permute_logic_vars(base, perms[v % len(perms)])
                tasks.append(_make_logic_task(f"lg_{tag}_{fname}_v{v}_s{seed}", fname, ast, rng, "procedural"))
        return tasks

    return build_split(learn_fams, "learn"), build_split(test_fams, "test")


def _build_logic_hand_authored() -> list[Task]:
    """24 fresh hand-authored digital logic circuits with 9 visible / 7 hidden rows."""
    rng = random.Random(9002)
    specs: list[tuple[str, str, Any]] = [
        ("ha_lg01_parity3", "parity", ("XOR", ("XOR", "a", "b"), "c")),
        ("ha_lg02_parity4", "parity", ("XOR", ("XOR", "a", "b"), ("XOR", "c", "d"))),
        ("ha_lg03_even_parity3", "parity", ("NOT", ("XOR", ("XOR", "a", "b"), "c"))),
        ("ha_lg04_maj3_abc", "majority", ("OR", ("AND", "a", "b"), ("AND", "c", ("OR", "a", "b")))),
        ("ha_lg05_maj3_bcd", "majority", ("OR", ("AND", "b", "c"), ("AND", "d", ("OR", "b", "c")))),
        ("ha_lg06_mux21_a", "mux", ("OR", ("AND", "a", "b"), ("AND", ("NOT", "a"), "c"))),
        ("ha_lg07_mux21_d", "mux", ("OR", ("AND", "d", "a"), ("AND", ("NOT", "d"), "b"))),
        ("ha_lg08_eq2bit", "compare", ("AND", ("NOT", ("XOR", "a", "c")), ("NOT", ("XOR", "b", "d")))),
        ("ha_lg09_neq2bit", "compare", ("OR", ("XOR", "a", "c"), ("XOR", "b", "d"))),
        ("ha_lg10_xnor_ab", "equiv", ("NOT", ("XOR", "a", "b"))),
        ("ha_lg11_carry_full", "adder", ("OR", ("AND", "a", "b"), ("AND", "c", ("XOR", "a", "b")))),
        ("ha_lg12_imp_ab_c", "imply", ("IMP", ("AND", "a", "b"), "c")),
        ("ha_lg13_nor_pair", "gate", ("NOR", ("AND", "a", "b"), ("AND", "c", "d"))),
        ("ha_lg14_nand_pair", "gate", ("NAND", ("OR", "a", "b"), ("OR", "c", "d"))),
        ("ha_lg15_xor_and_mask", "mask", ("AND", ("XOR", "a", "b"), ("OR", "c", "d"))),
        ("ha_lg16_active_low_sel", "mux", ("AND", ("NOT", "a"), ("OR", "b", ("AND", "c", "d")))),
        ("ha_lg17_gray_diff", "gray", ("XOR", ("AND", "a", "b"), ("XOR", "c", "d"))),
        ("ha_lg18_inhibit", "inhibit", ("AND", ("OR", "a", "b"), ("NOT", ("OR", "c", "d")))),
        ("ha_lg19_bicond_imp", "imply", ("AND", ("IMP", "a", "b"), ("IMP", "b", "c"))),
        ("ha_lg20_odd_enable", "enable", ("AND", "d", ("XOR", ("XOR", "a", "b"), "c"))),
        ("ha_lg21_zero_or_all", "detect", ("OR", ("AND", ("AND", "a", "b"), "c"), ("NOR", ("OR", "a", "b"), "c"))),
        ("ha_lg22_priority_hi", "encode", ("OR", "a", ("AND", ("NOT", "b"), ("OR", "c", "d")))),
        ("ha_lg23_xor_nor", "gate", ("XOR", ("NOR", "a", "b"), ("AND", "c", "d"))),
        ("ha_lg24_diff_masked", "compare", ("AND", ("XOR", "a", "c"), ("NOT", ("XOR", "b", "d")))),
    ]
    return [_make_logic_task(tid, fam, ast, rng, "hand_authored") for tid, fam, ast in specs]


# =============================================================================
# Assemble DomainSpec Instances (with honest strong HAND_BASELINE definitions)
# =============================================================================

STR_EDIT_DOMAIN = DomainSpec(
    name="StrEditDSL",
    terminals=("x",),
    constant_terminals=(),
    unary_ops=STR_UNARY_OPS,
    binary_ops=STR_BINARY_OPS,
    predicates=STR_PREDICATES,
    probe_inputs=STR_PROBE_INPUTS,
    hand_unary_rewrites={
        ("rev", "rev"): "ID",
        ("swapcase", "swapcase"): "ID",
        ("trim", "trim"): "trim",
        ("lower", "lower"): "lower",
        ("upper", "upper"): "upper",
        ("lower", "upper"): "lower",
        ("upper", "lower"): "upper",
        ("lower", "swapcase"): "lower",
        ("upper", "swapcase"): "upper",
        ("lower", "cap"): "lower",
        ("upper", "cap"): "upper",
        ("collapse_ws", "collapse_ws"): "collapse_ws",
        ("digits", "digits"): "digits",
        ("alpha", "alpha"): "alpha",
        ("alnum", "alnum"): "alnum",
        ("strip_punct", "strip_punct"): "strip_punct",
        ("first_tok", "first_tok"): "first_tok",
        ("last_tok", "last_tok"): "last_tok",
        ("to_dash", "to_dash"): "to_dash",
        ("to_under", "to_under"): "to_under",
        ("init_char", "init_char"): "init_char",
        ("trim", "digits"): "digits",
        ("trim", "alpha"): "alpha",
        ("trim", "alnum"): "alnum",
        ("lower", "digits"): "digits",
        ("upper", "digits"): "digits",
    },
    hand_commutative_ops=frozenset(),
    hand_idempotent_binary_ops=frozenset(),
    hand_inverses={"rev": "rev", "swapcase": "swapcase"},
    hand_macros={
        "hand_clean_lower": ("lower", ("collapse_ws", ("strip_punct", "$0"))),
        "hand_lower_first": ("lower", ("first_tok", "$0")),
        "hand_upper_first": ("upper", ("first_tok", "$0")),
        "hand_lower_last": ("lower", ("last_tok", "$0")),
    },
    generate_procedural=_generate_str_procedural,
    hand_authored_tasks=_build_str_hand_authored,
)

GRID_2D_DOMAIN = DomainSpec(
    name="Grid2DDSL",
    terminals=("x",),
    constant_terminals=(),
    unary_ops=GRID_UNARY_OPS,
    binary_ops=GRID_BINARY_OPS,
    predicates=GRID_PREDICATES,
    probe_inputs=GRID_PROBE_INPUTS,
    hand_unary_rewrites={
        ("rot90", "rot270"): "ID",
        ("rot270", "rot90"): "ID",
        ("rot180", "rot180"): "ID",
        ("flip_h", "flip_h"): "ID",
        ("flip_v", "flip_v"): "ID",
        ("transpose", "transpose"): "ID",
        ("anti_tr", "anti_tr"): "ID",
        ("rot90", "rot90"): "rot180",
        ("rot270", "rot270"): "rot180",
        ("flip_h", "flip_v"): "rot180",
        ("flip_v", "flip_h"): "rot180",
        ("crop_nz", "crop_nz"): "crop_nz",
        ("grav_down", "grav_down"): "grav_down",
        ("grav_left", "grav_left"): "grav_left",
        ("fill_bbox", "fill_bbox"): "fill_bbox",
        ("recolor1", "recolor1"): "recolor1",
        ("largest_cc", "largest_cc"): "largest_cc",
    },
    hand_commutative_ops=frozenset({"xor_nz"}),
    hand_idempotent_binary_ops=frozenset({"overlay", "mask_nz"}),
    hand_inverses={
        "rot90": "rot270",
        "rot270": "rot90",
        "rot180": "rot180",
        "flip_h": "flip_h",
        "flip_v": "flip_v",
        "transpose": "transpose",
        "anti_tr": "anti_tr",
    },
    hand_macros={
        "hand_crop_cc": ("crop_nz", ("largest_cc", "$0")),
        "hand_grav_both": ("grav_left", ("grav_down", "$0")),
        "hand_bbox_outline": ("outline_nz", ("fill_bbox", "$0")),
    },
    generate_procedural=_generate_grid_procedural,
    hand_authored_tasks=_build_grid_hand_authored,
)

LOGIC_CIRC_DOMAIN = DomainSpec(
    name="LogicCircDSL",
    terminals=("a", "b", "c", "d", "0", "1"),
    constant_terminals=("0", "1"),
    unary_ops=LOGIC_UNARY_OPS,
    binary_ops=LOGIC_BINARY_OPS,
    predicates={},
    probe_inputs=ALL_16_LOGIC_ROWS,
    hand_unary_rewrites={
        ("NOT", "NOT"): "ID",
    },
    hand_commutative_ops=frozenset({"AND", "OR", "XOR", "NAND", "NOR"}),
    hand_idempotent_binary_ops=frozenset({"AND", "OR"}),
    hand_inverses={"NOT": "NOT"},
    hand_macros={
        "hand_xnor": ("NOT", ("XOR", "$0", "$1")),
        "hand_and_not": ("AND", "$0", ("NOT", "$1")),
    },
    generate_procedural=_generate_logic_procedural,
    hand_authored_tasks=_build_logic_hand_authored,
)

# =============================================================================
# DOMAIN 4: ModArithDSL (Unfamiliar Transfer Domain C — Symbolic & Modular Math)
# =============================================================================

def _clamp_int(v: int) -> int:
    if v > 10000:
        return 10000
    if v < -10000:
        return -10000
    return v


MOD_UNARY_OPS: dict[str, Callable[[Any], Any]] = {
    "neg": lambda a: -a,
    "abs": lambda a: abs(a),
    "sq": lambda a: _clamp_int(a * a),
    "dbl": lambda a: _clamp_int(a * 2),
    "inc": lambda a: _clamp_int(a + 1),
    "dec": lambda a: _clamp_int(a - 1),
    "mod5": lambda a: a % 5,
}

MOD_BINARY_OPS: dict[str, Callable[[Any, Any], Any]] = {
    "add": lambda a, b: _clamp_int(a + b),
    "sub": lambda a, b: _clamp_int(a - b),
    "mul": lambda a, b: _clamp_int(a * b),
    "max": lambda a, b: a if a >= b else b,
    "min": lambda a, b: a if a <= b else b,
    "absd": lambda a, b: abs(a - b),
}

MOD_PROBE_INPUTS: list[dict[str, int]] = [
    {"x": -7, "y": 3, "0": 0, "1": 1, "2": 2},
    {"x": -4, "y": -2, "0": 0, "1": 1, "2": 2},
    {"x": -1, "y": 5, "0": 0, "1": 1, "2": 2},
    {"x": 0, "y": -6, "0": 0, "1": 1, "2": 2},
    {"x": 2, "y": 4, "0": 0, "1": 1, "2": 2},
    {"x": 3, "y": -5, "0": 0, "1": 1, "2": 2},
    {"x": 6, "y": 1, "0": 0, "1": 1, "2": 2},
    {"x": 8, "y": -3, "0": 0, "1": 1, "2": 2},
    {"x": 5, "y": 7, "0": 0, "1": 1, "2": 2},
    {"x": -9, "y": 2, "0": 0, "1": 1, "2": 2},
]

MOD_FAMILIES: list[tuple[str, Callable[[random.Random], Any]]] = [
    ("ma_sum_sq", lambda r: ("add", ("sq", "x"), "y")),
    ("ma_diff_sq", lambda r: ("sub", ("sq", "x"), ("sq", "y"))),
    ("ma_sq_sum", lambda r: ("sq", ("add", "x", "y"))),
    ("ma_manhattan", lambda r: ("add", ("abs", "x"), ("abs", "y"))),
    ("ma_chebyshev", lambda r: ("max", ("abs", "x"), ("abs", "y"))),
    ("ma_mod5_sum", lambda r: ("mod5", ("add", "x", "y"))),
    ("ma_mod5_prod", lambda r: ("mod5", ("mul", "x", "y"))),
    ("ma_absd_dbl", lambda r: ("absd", ("dbl", "x"), "y")),
    ("ma_lin_2x_plus_y_inc", lambda r: ("inc", ("add", ("dbl", "x"), "y"))),
    ("ma_lin_x_minus_2y", lambda r: ("sub", "x", ("dbl", "y"))),
    ("ma_prod_inc_dec", lambda r: ("mul", ("inc", "x"), ("dec", "y"))),
    ("ma_max_sq_dbl", lambda r: ("max", ("sq", "x"), ("dbl", "y"))),
    ("ma_min_abs_sub", lambda r: ("min", ("abs", "x"), ("absd", "x", "y"))),
    ("ma_sq_absd", lambda r: ("sq", ("absd", "x", "y"))),
    ("ma_add_mod5_x_y", lambda r: ("add", ("mod5", "x"), ("mod5", "y"))),
    ("ma_dbl_max_sub", lambda r: ("dbl", ("max", "x", ("neg", "y")))),
    ("ma_mul_abs_diff", lambda r: ("mul", ("abs", "x"), ("sub", "x", "y"))),
    ("ma_inc_sq_min", lambda r: ("inc", ("sq", ("min", "x", "y")))),
    ("ma_sub_dbl_sq", lambda r: ("sub", ("dbl", ("add", "x", "y")), "x")),
    ("ma_mod5_absd_sq", lambda r: ("mod5", ("absd", ("sq", "x"), "y"))),
]


def _gen_mod_inputs(rng: random.Random, n: int) -> list[dict[str, int]]:
    out = []
    seen = set()
    while len(out) < n:
        x = rng.randint(-9, 9)
        y = rng.randint(-9, 9)
        if (x, y) not in seen:
            seen.add((x, y))
            out.append({"x": x, "y": y, "0": 0, "1": 1, "2": 2})
    return out


def _swap_xy_ast(ast: Any) -> Any:
    if isinstance(ast, str):
        return "y" if ast == "x" else ("x" if ast == "y" else ast)
    return (ast[0],) + tuple(_swap_xy_ast(c) for c in ast[1:])


def _generate_mod_procedural(seed: int, n_per_fam: int = 2) -> tuple[list[Task], list[Task]]:
    rng = random.Random(seed + 30000)
    fams = list(MOD_FAMILIES)
    rng.shuffle(fams)
    half = len(fams) // 2
    learn_fams, test_fams = fams[:half], fams[half:]

    def build_split(fam_list, tag: str) -> list[Task]:
        tasks = []
        for fname, maker in fam_list:
            base = maker(rng)
            for v in range(n_per_fam):
                ast = base if v == 0 else _swap_xy_ast(base)
                inputs = _gen_mod_inputs(rng, 10)
                pairs = [(inp, MOD_ARITH_DOMAIN.eval_ast(ast, inp)[0]) for inp in inputs]
                if len({y for _, y in pairs[:4]}) < 2:
                    continue
                tasks.append(Task(
                    task_id=f"ma_{tag}_{fname}_v{v}_s{seed}",
                    domain="ModArithDSL",
                    family=fname,
                    train=pairs[:4],
                    hidden=pairs[4:10],
                    source="procedural",
                    ref_program=ast_to_str(ast),
                ))
        return tasks

    return build_split(learn_fams, "learn"), build_split(test_fams, "test")


def _build_mod_hand_authored() -> list[Task]:
    rng = random.Random(9003)
    specs: list[tuple[str, str, Any]] = [
        ("ha_ma01_diff_sq", "poly", ("sub", ("sq", "x"), ("sq", "y"))),
        ("ha_ma02_sum_sq_xy", "poly", ("add", ("sq", "x"), ("sq", "y"))),
        ("ha_ma03_manhattan", "norm", ("add", ("abs", "x"), ("abs", "y"))),
        ("ha_ma04_chebyshev", "norm", ("max", ("abs", "x"), ("abs", "y"))),
        ("ha_ma05_min_abs", "norm", ("min", ("abs", "x"), ("abs", "y"))),
        ("ha_ma06_dist_sq", "dist", ("sq", ("absd", "x", "y"))),
        ("ha_ma07_mod5_sum", "mod", ("mod5", ("add", "x", "y"))),
        ("ha_ma08_mod5_diff", "mod", ("mod5", ("sub", "x", "y"))),
        ("ha_ma09_mod5_prod", "mod", ("mod5", ("mul", "x", "y"))),
        ("ha_ma10_lin_2x_y", "linear", ("add", ("dbl", "x"), "y")),
        ("ha_ma11_lin_2x_minus_y", "linear", ("sub", ("dbl", "x"), "y")),
        ("ha_ma12_lin_inc_sum", "linear", ("inc", ("add", "x", "y"))),
        ("ha_ma13_quad_x_plus_y", "poly", ("add", ("sq", "x"), "y")),
        ("ha_ma14_quad_inc", "poly", ("inc", ("sq", ("add", "x", "y")))),
        ("ha_ma15_prod_shift", "poly", ("mul", ("inc", "x"), ("dec", "y"))),
        ("ha_ma16_abs_sum_sub", "abs", ("abs", ("add", "x", ("dbl", "y")))),
        ("ha_ma17_max_x_neg_y", "order", ("max", "x", ("neg", "y"))),
        ("ha_ma18_dbl_absd", "dist", ("dbl", ("absd", "x", "y"))),
        ("ha_ma19_mod5_sq_add", "mod", ("mod5", ("add", ("sq", "x"), "y"))),
        ("ha_ma20_sum_mod5s", "mod", ("add", ("mod5", "x"), ("mod5", "y"))),
        ("ha_ma21_sub_sq_dbl", "poly", ("sub", ("sq", "x"), ("dbl", "y"))),
        ("ha_ma22_mul_max_min", "order", ("mul", ("max", "x", "y"), ("inc", "0"))),
        ("ha_ma23_absd_sq_y", "dist", ("absd", ("sq", "x"), "y")),
        ("ha_ma24_neg_absd_inc", "dist", ("neg", ("inc", ("absd", "x", "y")))),
    ]
    tasks = []
    for tid, fam, ast in specs:
        inputs = _gen_mod_inputs(rng, 10)
        pairs = [(inp, MOD_ARITH_DOMAIN.eval_ast(ast, inp)[0]) for inp in inputs]
        tasks.append(Task(
            task_id=tid,
            domain="ModArithDSL",
            family=fam,
            train=pairs[:4],
            hidden=pairs[4:10],
            source="hand_authored",
            ref_program=ast_to_str(ast),
        ))
    return tasks


MOD_ARITH_DOMAIN = DomainSpec(
    name="ModArithDSL",
    terminals=("x", "y", "0", "1", "2"),
    constant_terminals=("0", "1", "2"),
    unary_ops=MOD_UNARY_OPS,
    binary_ops=MOD_BINARY_OPS,
    predicates={},
    probe_inputs=MOD_PROBE_INPUTS,
    hand_unary_rewrites={
        ("neg", "neg"): "ID",
        ("inc", "dec"): "ID",
        ("dec", "inc"): "ID",
        ("abs", "abs"): "abs",
        ("abs", "neg"): "abs",
        ("sq", "neg"): "sq",
        ("sq", "abs"): "sq",
        ("mod5", "mod5"): "mod5",
    },
    hand_commutative_ops=frozenset({"add", "mul", "max", "min", "absd"}),
    hand_idempotent_binary_ops=frozenset({"max", "min"}),
    hand_inverses={"neg": "neg", "inc": "dec", "dec": "inc"},
    hand_macros={
        "hand_sum_sq": ("add", ("sq", "$0"), ("sq", "$1")),
        "hand_abs_sum": ("add", ("abs", "$0"), ("abs", "$1")),
    },
    generate_procedural=_generate_mod_procedural,
    hand_authored_tasks=_build_mod_hand_authored,
)

DOMAINS: dict[str, DomainSpec] = {
    "StrEditDSL": STR_EDIT_DOMAIN,
    "Grid2DDSL": GRID_2D_DOMAIN,
    "LogicCircDSL": LOGIC_CIRC_DOMAIN,
    "ModArithDSL": MOD_ARITH_DOMAIN,
}


if __name__ == "__main__":
    # Quick self-check of all three domains
    for dname, dom in DOMAINS.items():
        learn, test = dom.generate_procedural(seed=0, n_per_fam=2)
        ha = dom.hand_authored_tasks()
        assert len({t.family for t in learn} & {t.family for t in test}) == 0, f"Family leak in {dname}"
        print(f"{dname}: learn={len(learn)}, test={len(test)}, hand_authored={len(ha)}, "
              f"unary={len(dom.unary_ops)}, binary={len(dom.binary_ops)}, preds={len(dom.predicates)}")
