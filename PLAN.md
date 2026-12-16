# Plan: do the gains in MERT-2 and HIERCOMP-1 survive fair baselines and fresh seeds?

Written and published before any of seeds 401-420 was run. This is an internal check by a different AI session (Claude) from the agent that built both studies. It is not an external replication.

## Why
- [MERT-2](https://github.com/cainstudio/cain42-mert2-targetpool-meta-rsi) (`c05eb42`): its "equal-ledger" baseline runs with duplicate removal off and gets an equal per-task limit, not equal total operations. The same two problems removed most of V13's reported gains.
- [HIERCOMP-1](https://github.com/cainstudio/cain42-hiercomp-1-rsi-study) (`6a0481f`): its baseline already removes duplicates and spends at least as much in total. The open questions are whether the gain repeats on fresh seeds, holds when counted over task families, and needs more than one round of learning.

## What runs
Seeds 401-420. Both studies' engines are unchanged for their own versions. Baselines for MERT-2 use a copy with storage caps raised, so that a larger budget can be used (`mert2/UNCAPPED.diff`).
- **DEDUP:** duplicate removal, nothing learned.
- **LAWS:** DEDUP plus the algebraic laws and inverses MERT-2 discovers, but no learned library.

"Equal total" means: for each seed, one common per-task limit, the largest whose total operations do not exceed the learned version's total, learning included. Limits use operation counts, never scores.

## Planned tests
| Test | Comparison | Prediction |
|---|---|---|
| M1 | Text: MERT-2 vs DEDUP, equal total | Not supported |
| M2 | Grids: MERT-2 vs DEDUP, equal total | Not supported |
| M3 | Logic: MERT-2 vs DEDUP, equal total | Supported |
| M4 | Arithmetic: MERT-2 vs DEDUP, equal total | Unsure |
| M5 | Logic: MERT-2 vs V13, each as published | Supported |
| M6 | Arithmetic: MERT-2 vs V13, each as published | Supported |
| C1 | Boolean circuits: HIERCOMP-1's G4 vs its equal-ledger baseline | Supported |
| C2 | Boolean circuits: HIERCOMP-1's one-round version (G2_R1) vs the same baseline | Supported |

**Supported** needs all three: a gain of at least 5 points, a 95% interval above zero (bootstrap over task families, 5,000 draws), and Holm-corrected p below 0.05 across all eight tests (two-sided sign test over task families). **Reversed** means the whole interval is below zero. Anything else is **not supported**. Every result is published, whichever way it goes.

Secondary results carry no verdict: MERT-2's own limit rule, learning not charged, only formulas that were not practised, MERT-2 vs LAWS, and the other HIERCOMP-1 comparisons in `analyze.py`.

## Known before freezing
- Both studies' published results, and our recomputation of HIERCOMP-1's: G4 vs baseline +22.0 points, 17 families up and 6 down, p 0.035 before correction; one-round version +22.0, p 0.027. With eight tests, C1 and C2 could therefore fail the corrected test even if the gain repeats in full.
- HIERCOMP-1 reran exactly on seeds 101-102 (6,144 rows, 0 differences).
- The pipeline was tested on development seeds 0-1 (`dev/`). Those scores were visible.
- Reading lower limits off one long run matched direct runs in 240 of 240 checks.

## Limits
- Both studies' own engines and task generators are used. Verdicts are rescored with a separately written interpreter, for Boolean circuits only in HIERCOMP-1.
- Many tasks are handwritten and repeat in every seed, so fresh seeds renew only part of the test set.
- MERT-2, like V13, accepts learned functions partly on measured processor time, so reruns can differ slightly.
