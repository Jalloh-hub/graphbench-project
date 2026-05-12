import random
import time
import networkx as nx

from src.graph_generation import (template_list, random_for_class,
                                   is_claw_free, extreme_seeds)
from src.mutations import mutate
from src.repair import repair_class
from src.scoring import (compute_required_invariants, base_violation,
                          heuristic_score, build_extended_invariants)
from src.graph6 import graph6


def make_candidate(G, inv, v, score, g6):
    return {"G": G, "inv": inv, "v": v, "score": score, "g6": g6}


def is_in_class(G, classes):
    classes = set(classes or [])
    if G.number_of_nodes() < 2: return False
    if "connected" in classes and not nx.is_connected(G): return False
    if "tree" in classes and not nx.is_tree(G): return False
    if "bipartite" in classes and not nx.is_bipartite(G): return False
    if "planar" in classes and not nx.is_planar(G): return False
    if "claw_free" in classes and not is_claw_free(G): return False
    return True


def evaluate_graph(G, conjecture, score_fn=None):
    G = nx.convert_node_labels_to_integers(G)
    try:
        inv = compute_required_invariants(G, conjecture)
        v = base_violation(inv, conjecture)
        if score_fn is None:
            s = heuristic_score(G, inv, conjecture)
        else:
            ext = build_extended_invariants(G, conjecture, inv)
            s = score_fn(G, ext, conjecture)
        return make_candidate(G, inv, v, s, graph6(G))
    except Exception:
        return None


def search(conjecture, time_limit=60, verbose=False, score_fn=None):
    """Refute `conjecture` within `time_limit` seconds.

    Phases:
      1. templates   — try every graph in template_list + extreme_seeds,
                       in random order. Most conjectures finish here.
      2. init        — seed the population with 8 random class-conforming graphs.
      3. search      — population-based local search (tournament + mutation +
                       repair). Random restart on stagnation.
      4. final sweep — if templates were not exhausted in phase 1 (because
                       phase 3 took over after init), give the remaining
                       templates one last pass before declaring failure.
                       Strictly capped by ``time_limit``.
    """
    start = time.time()
    classes = conjecture.graph_classes
    seen = set()
    best = None
    visited = 0
    skipped_templates = []   # templates not yet evaluated (for the final sweep)

    def left():
        return time_limit - (time.time() - start)

    def consider(G):
        nonlocal best, visited
        if G is None or G.number_of_nodes() < 2: return None
        G = nx.convert_node_labels_to_integers(G)
        if not is_in_class(G, classes): return None
        try:
            g6 = graph6(G)
        except Exception:
            return None
        if g6 in seen: return None
        seen.add(g6)
        cand = evaluate_graph(G, conjecture, score_fn=score_fn)
        visited += 1
        if cand is None: return None
        if best is None or cand["score"] > best["score"]:
            best = cand
        return cand

    # --- Phase 1: templates --------------------------------------------------
    # Reserve a minimum fraction of time for search (10s out of 60s typically).
    # This way templates almost always run to completion (they're cheap)
    # but if a slow-template family eats the budget we still have search.
    SEARCH_RESERVE = max(8.0, time_limit * 0.15)
    seeds = extreme_seeds(classes, conjecture.x_invariant, conjecture.y_invariant)
    templates = template_list(classes) + seeds
    random.shuffle(templates)
    template_idx = 0
    for tpl in templates:
        template_idx += 1
        # Hard stop if we've used everything except the search reserve
        if left() <= SEARCH_RESERVE:
            break
        c = consider(tpl)
        if c is not None and c["v"] > 1e-9:
            return c["G"], c["v"], {"phase": "template", "n_evaluated": visited,
                                     "elapsed": time.time() - start}
    skipped_templates = templates[template_idx:]

    # --- Phase 2: initialisation --------------------------------------------
    population = []
    if best is not None:
        population.append(best)
    for _ in range(8):
        if left() <= 1.0: break
        G0 = random_for_class(classes)
        G0 = repair_class(G0, classes)
        c = consider(G0)
        if c is not None:
            population.append(c)
            if c["v"] > 1e-9:
                return c["G"], c["v"], {"phase": "init", "n_evaluated": visited,
                                         "elapsed": time.time() - start}

    if not population:
        Gd = repair_class(nx.path_graph(8), classes)
        c = consider(Gd)
        if c is not None:
            population.append(c)

    # --- Phase 3: population-based local search ------------------------------
    POP_MAX = 12
    POP_CUT = 8
    STAG_LIMIT = 80
    stag = 0

    while left() > 0.5:
        if not population: break
        ps = random.sample(population, min(3, len(population)))
        parent = max(ps, key=lambda c: c["score"])
        H = mutate(parent["G"], classes)
        H = repair_class(H, classes)
        c = consider(H)
        if c is None:
            stag += 1
        else:
            if c["v"] > 1e-9:
                return c["G"], c["v"], {"phase": "search", "n_evaluated": visited,
                                         "elapsed": time.time() - start}
            if c["score"] > parent["score"]:
                stag = 0
                population.append(c)
                if len(population) > POP_MAX:
                    population.sort(key=lambda x: x["score"], reverse=True)
                    population = population[:POP_CUT]
            else:
                stag += 1

        # Random restart on stagnation: sometimes try a skipped template
        if stag > STAG_LIMIT:
            stag = 0
            if skipped_templates and random.random() < 0.4:
                tpl = skipped_templates.pop()
                c = consider(tpl)
                if c is not None and c["v"] > 1e-9:
                    return c["G"], c["v"], {"phase": "skipped_template",
                                              "n_evaluated": visited,
                                              "elapsed": time.time() - start}
                if c is not None:
                    population.append(c)
                continue
            G0 = random_for_class(classes, min_n=8,
                                   max_n=random.choice([16, 22, 30, 40, 60, 80]))
            G0 = repair_class(G0, classes)
            c = consider(G0)
            if c is not None:
                population.append(c)
                if c["v"] > 1e-9:
                    return c["G"], c["v"], {"phase": "restart", "n_evaluated": visited,
                                             "elapsed": time.time() - start}

    # --- Phase 4 (Action 3): final template sweep ----------------------------
    # Try every remaining template once, strictly within the budget.
    while skipped_templates and left() > 0:
        tpl = skipped_templates.pop()
        c = consider(tpl)
        if c is not None and c["v"] > 1e-9:
            return c["G"], c["v"], {"phase": "final_sweep", "n_evaluated": visited,
                                     "elapsed": time.time() - start}

    if best is None:
        return None, float("-inf"), {"phase": "none", "n_evaluated": visited,
                                      "elapsed": time.time() - start}
    return best["G"], best["v"], {"phase": "best", "n_evaluated": visited,
                                   "elapsed": time.time() - start}
