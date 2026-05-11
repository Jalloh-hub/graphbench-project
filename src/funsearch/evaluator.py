"""Evaluate a candidate program on a sub-benchmark of conjectures.

A program's fitness mixes:
  - the number of conjectures refuted under a (small) per-conjecture budget,
  - the inverse of the total time spent (faster is better),
  - a bonus for the residual violation when no counter-example is reached.

The evaluator is intentionally fast (3–5 seconds per conjecture, 8–12
conjectures) so the evolution loop can run many iterations within minutes.
"""

import random
import time
import networkx as nx

from src import scoring as scoring_module
from src.invariants import clear_cache
from src.parser import load_benchmark
from src.search import search


# ---------------------------------------------------------------------------
# Conjecture selection
# ---------------------------------------------------------------------------

def select_subbenchmark(benchmark_path, k=10, seed=42, ids=None):
    """Pick `k` conjectures for evaluation.

    If ``ids`` is provided (iterable of int), return exactly those conjectures
    in the order they appear in ``ids``. Otherwise stratify across graph
    classes so the fitness signal mixes easy and hard regimes.
    """
    conjectures = load_benchmark(benchmark_path)

    if ids is not None:
        wanted = list(ids)
        by_id = {c.conjecture_id: c for c in conjectures}
        return [by_id[i] for i in wanted if i in by_id][:k] if k else \
               [by_id[i] for i in wanted if i in by_id]

    rng = random.Random(seed)
    buckets = {}
    for c in conjectures:
        key = tuple(sorted(c.graph_classes or []))
        buckets.setdefault(key, []).append(c)

    selected = []
    bucket_keys = list(buckets.keys())
    rng.shuffle(bucket_keys)
    while len(selected) < k and bucket_keys:
        for key in list(bucket_keys):
            pool = buckets[key]
            if not pool:
                bucket_keys.remove(key)
                continue
            c = rng.choice(pool)
            pool.remove(c)
            selected.append(c)
            if len(selected) >= k:
                break

    return selected


# IDs that the baseline static heuristic struggled with (from run_full.log,
# before scipy installation). They cluster on proximity / remoteness /
# spectral conjectures. Used by `--hard` flag of run_funsearch.py to bias
# evolution toward problems where the scoring function actually matters.
HARD_IDS = [
    688, 713, 737, 1591, 1729, 1793, 1917, 1919, 2129, 2131,
    3144, 3157, 3191, 3193, 3368, 3384, 3550, 3961, 3979, 4288,
    5421, 5968, 5983, 6011, 6013, 6020, 6466, 6472, 6617, 7565,
]


# ---------------------------------------------------------------------------
# Program scoring
# ---------------------------------------------------------------------------

def evaluate_program(program, conjectures, time_per_conjecture=3.0, seed=0):
    """Install `program` as the active heuristic_score, run a short search on
    each conjecture in `conjectures`, and return (fitness, refuted, total_time).
    """
    # Capture and replace heuristic_score in BOTH the scoring module and the
    # search module (search.py imports the name directly).
    from src import search as search_module
    original_scoring = scoring_module.heuristic_score
    original_search = search_module.heuristic_score

    def patched(G, invariants, conjecture):
        return program.score(G, invariants, conjecture)

    scoring_module.heuristic_score = patched
    search_module.heuristic_score = patched

    refuted = 0
    total_time = 0.0
    total_partial_violation = 0.0

    try:
        rng_state = random.getstate()
        random.seed(seed)
        for c in conjectures:
            clear_cache()
            t0 = time.time()
            G, viol, info = search(c, time_limit=time_per_conjecture)
            dt = time.time() - t0
            total_time += dt
            if G is not None and viol > 1e-9:
                refuted += 1
            else:
                # add a bounded reward for partial progress so the evolution
                # can climb even before any conjecture is refuted
                if viol != float("-inf"):
                    total_partial_violation += max(-5.0, min(5.0, float(viol)))
        random.setstate(rng_state)
    finally:
        scoring_module.heuristic_score = original_scoring
        search_module.heuristic_score = original_search

    # Fitness: refuted is the dominant term, partial violation is a tie-breaker,
    # and remaining time is a small bonus to favour fast programs.
    speed_bonus = max(0.0, len(conjectures) * time_per_conjecture - total_time) / 10.0
    fitness = 100.0 * refuted + 0.5 * total_partial_violation + speed_bonus
    return fitness, refuted, total_time
