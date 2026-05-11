"""Point d'entree."""

import argparse
import sys
import time
import pandas as pd

from src.parser import load_benchmark
from src.invariants import compute_invariant, clear_cache
from src.graph6 import graph6
from src import scoring
from src.search import search


def build_certificate(G, c):
    return {
        "id": c.conjecture_id,
        "x_invariant": c.x_invariant,
        "y_invariant": c.y_invariant,
        "x_value": compute_invariant(G, c.x_invariant),
        "y_value": compute_invariant(G, c.y_invariant),
        "graph6": graph6(G),
        "nodes": G.number_of_nodes(),
        "edges": G.number_of_edges(),
    }


def log(msg):
    print(msg, flush=True)


def main():
    log("=== START ===")
    parser = argparse.ArgumentParser()
    parser.add_argument("--benchmark", default="benchmark/benchmark.xlsx")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--time", type=float, default=60.0)
    parser.add_argument("--output", default="results_counterexamples.xlsx")
    parser.add_argument("--ids", type=str, default=None)
    parser.add_argument("--score", default="static",
                        help="static (built-in heuristic) or path to an "
                             "evolved score file, or the keyword 'evolved' "
                             "(=> results/evolved_score.py)")
    args = parser.parse_args()

    if args.score and args.score != "static":
        path = "results/evolved_score.py" if args.score == "evolved" else args.score
        log(f"Loading evolved heuristic_score from {path} ...")
        scoring.install_evolved_score(path)

    log(f"Loading benchmark from {args.benchmark} ...")
    conjectures = load_benchmark(args.benchmark)
    log(f"Loaded {len(conjectures)} conjectures.")

    if args.ids:
        wanted = {int(x) for x in args.ids.split(",")}
        conjectures = [c for c in conjectures if c.conjecture_id in wanted]
        log(f"Filtered to {len(conjectures)} conjectures by ID.")
    elif args.limit is not None:
        conjectures = conjectures[: args.limit]
        log(f"Limited to first {len(conjectures)} conjectures.")

    if not conjectures:
        log("No conjectures to run. Exiting.")
        return

    results = []
    total_cost = 0.0
    refuted = 0

    for i, c in enumerate(conjectures, 1):
        log(f"\n[{i}/{len(conjectures)}] ID={c.conjecture_id}  "
            f"{c.y_invariant} {c.sign} f({c.x_invariant})  "
            f"classes={c.graph_classes}")
        clear_cache()
        t0 = time.time()
        G, viol, info = search(c, time_limit=args.time)
        elapsed = time.time() - t0

        if G is not None and viol > 1e-9:
            cert = build_certificate(G, c)
            cost = elapsed
            refuted += 1
            log(f"  -> COUNTER-EXAMPLE  v={viol:.4f}  n={cert['nodes']}  "
                f"{c.x_invariant}={cert['x_value']}  "
                f"{c.y_invariant}={cert['y_value']}  "
                f"phase={info['phase']}  evals={info['n_evaluated']}  "
                f"t={elapsed:.2f}s")
            results.append({
                "id": c.conjecture_id, "found": True,
                "x_invariant": c.x_invariant, "y_invariant": c.y_invariant,
                "x_value": cert["x_value"], "y_value": cert["y_value"],
                "violation": viol,
                "nodes": cert["nodes"], "edges": cert["edges"],
                "graph6": cert["graph6"], "phase": info["phase"],
                "evaluations": info["n_evaluated"], "elapsed_s": elapsed,
            })
        else:
            cost = 120.0
            log(f"  -> NO COUNTER-EXAMPLE   best v={viol:.4f}  evals={info['n_evaluated']}  "
                f"t={elapsed:.2f}s")
            cert = build_certificate(G, c) if G is not None else {
                "nodes": 0, "edges": 0, "graph6": "",
                "x_value": None, "y_value": None}
            results.append({
                "id": c.conjecture_id, "found": False,
                "x_invariant": c.x_invariant, "y_invariant": c.y_invariant,
                "x_value": cert.get("x_value"), "y_value": cert.get("y_value"),
                "violation": viol,
                "nodes": cert.get("nodes"), "edges": cert.get("edges"),
                "graph6": cert.get("graph6"), "phase": info["phase"],
                "evaluations": info["n_evaluated"], "elapsed_s": elapsed,
            })
        total_cost += cost

    pd.DataFrame(results).to_excel(args.output, index=False)
    log("\n" + "=" * 70)
    log(f"Refuted {refuted}/{len(conjectures)} conjectures.")
    log(f"Total cost: {total_cost:.2f}")
    log(f"Results -> {args.output}")


# Appel direct sans guard, pour eviter tout probleme de '__main__'
try:
    sys.stdout.reconfigure(line_buffering=True)
except Exception:
    pass
main()
