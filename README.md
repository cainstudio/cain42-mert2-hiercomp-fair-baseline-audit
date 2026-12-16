# Audit of MERT-2 and HIERCOMP-1: fair baselines, fresh seeds

AGI: NOT ESTABLISHED · RSI: EXPERIMENTAL · LEVEL E: NOT ESTABLISHED

This is an internal study. External verification of CAIN-42: [Amanda](https://github.com/cainstudio/cain-42-external-review-ledger) (signed paid offline review, 165 checks across 100 repositories) · [Darla Brown](https://zenodo.org/records/25246277) (signed reproduction of the frozen KSR-81R engine; run output not public yet). Neither covered this study.

**One of eight planned tests passed: MERT-2 beats a fair baseline on logic circuits, 19.4% to 0.0%. Six other gains were large (10 to 23 points) but missed our strict test. On text, MERT-2 showed no gain.**

This is an internal check by a different AI session (Claude) from the agent that built both studies. The [plan](PLAN.md) was [published](https://github.com/cainstudio/cain42-mert2-hiercomp-fair-baseline-audit/commit/fae9178ab3f7afd3b0d34270ddc81695f6dcc04b) before any of seeds 401-420 was run.

## Planned tests
M1-M4 and C1-C2 compare with baselines that remove duplicates and learn nothing. In M1-M4 the baseline gets the same total operations, learning included; in C1-C2 it gets more than the learned version.

| Test | Learned | Compared with | Gain, points [95% interval] | Task families up / down | Corrected p | Verdict |
|---|---|---|---|---|---|---|
| M1 MERT-2, text | 69.0% | 70.5% | -1.5 [-5.9, +3.5] | 2 / 9 | 0.26 | Not supported |
| M2 MERT-2, grids | 70.9% | 61.1% | +9.8 [+3.3, +18.0] | 11 / 2 | 0.11 | Not supported |
| **M3 MERT-2, logic** | 19.4% | 0.0% | **+19.4 [+7.2, +33.0]** | 10 / 0 | 0.016 | **Supported** |
| M4 MERT-2, arithmetic | 56.7% | 35.6% | +21.0 [+3.3, +39.8] | 11 / 5 | 0.42 | Not supported |
| M5 MERT-2 vs V13, logic | 19.4% | 5.9% | +13.5 [+2.4, +25.4] | 7 / 1 | 0.26 | Not supported |
| M6 MERT-2 vs V13, arithmetic | 56.7% | 43.1% | +13.5 [-3.8, +30.9] | 13 / 7 | 0.42 | Not supported |
| C1 HIERCOMP-1, full system | 52.1% | 29.9% | +22.1 [+7.5, +39.4] | 18 / 5 | 0.074 | Not supported |
| C2 HIERCOMP-1, one round | 52.7% | 29.9% | +22.8 [+8.4, +39.8] | 16 / 4 | 0.074 | Not supported |

**"Not supported" is not the same as "no effect".** In M2, M4, M5, C1 and C2 the interval is above zero. These tests count task families, not seeds, because most tasks repeat across seeds, and there are few families. The plan warned that C1 and C2 could fail this way even if the gain repeated in full, and it did repeat (the original reported +22.0). We keep the verdicts as planned.

Predictions: right on M1, M2 and M3; wrong on M5, M6, C1 and C2; unsure on M4.

## What did the work? (secondary, no verdicts)
**In MERT-2, the algebra it discovers, not the function library it learns.** We gave the same laws and inverses to a version with no learned library, at no more total operations:

| Domain | MERT-2 | Laws only, no library | Difference, points [95% interval] |
|---|---|---|---|
| Text | 69.0% | 72.4% | -3.4 [-6.6, -0.9] |
| Grids | 70.9% | 69.4% | +1.5 [-0.7, +4.1] |
| Logic | 19.4% | 18.1% | +1.4 [-0.2, +3.9] |
| Arithmetic | 56.7% | **67.5%** | -10.8 [-17.7, -4.6] |

The laws-only version ran with raised storage limits, so part of this difference may come from that.

**In HIERCOMP-1, one round of learning is enough.** The full system scored 52.1% and the one-round version 52.7%, while the full system used 1.84 times the operations. One round also beat random functions by 24.6 points [+10.8, +41.0]. Transfer to its two other domains was worse than the baseline: -4.2 [-7.6, -1.5] and -6.1 [-11.2, -1.4].

Removing test tasks whose formula was also practised gives similar gains (`results/analysis.txt`).

## Limits
- Both studies' own engines and task generators were used. Verdicts were rescored with a separately written interpreter: all of MERT-2's, and HIERCOMP-1's Boolean circuits only.
- Fresh seeds renew only part of the test set, because many tasks are handwritten and repeat.
- MERT-2 accepts learned functions partly on measured processor time, and the server was busy, so reruns can differ slightly.
- Equal operations is not equal time or memory.

## Check it
```
python3 -B verify.py    # standard library only, a few minutes
```
It checks file hashes, rescores all MERT-2 results and the HIERCOMP-1 Boolean results with the separate interpreter, recomputes the full analysis, and checks the two tables above against it. HIERCOMP-1's other two domains rely on its own engine's verdicts. To rerun: `./run.sh 401 420 rerun` (needs gcc).
