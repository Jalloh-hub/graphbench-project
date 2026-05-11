"""
Multi-strategy local search.

Strategy:
1. Try a curated list of *templates* (random graph families) and check if any
   of them is already a counter-example. This gets us many easy wins for free
   and is decisive for conjectures whose counter-example is a well-known graph.
2. If templates don't suffice, run a population-based local search:
   - keep a small population of best graphs
   - select a parent (tournament), apply a random mutation, repair, score
   - tabu set on graph6 strings to avoid re-evaluating the same graph
   - periodic restart with a fresh template
"""

import random
import time
import networkx as nx

from src.graph_generation import template_list, random_for_class
from src.mutations import mutate
from src.repair import repair_class
from src.scoring import compute_required_invariants, base_violation, heuristic_score
from src.graph6 import graph6


# ---------------------------------------------------------------------------

class Candidate:
    __slots__ = ("G", "g6", "inv", "v", "score")

    def __init__(self, G, inv, v, score, g6):
        self.G = G
        self.inv = inv
        self.v = v
        self.score = score
        self.g6 = g6


def _evaluate(G, conjecture):
    G = nx.convert_node_labels_to_integers(G)
    try:
        inv = compute_required_invariants(G, conjecture)
        v = base_violation(inv, conjecture)
        s = heuristic_score(G, inv, conjecture)
        return Candidate(G, inv, v, s, graph6(G))
    except Exception:
        return None


def _is_in_class(G, classes):
    """Quick validation that G satisfies the class constraints."""
    classes = set(classes or [])
    if G.number_of_nodes() < 2:
        return False
    if "connected" in classes and not nx.is_connected(G):
        return False
    if "tree" in classes and not nx.is_tree(G):
        return False
    if "bipartite" in classes and not nx.is_bipartite(G):
        return False
    if "planar" in classes and not nx.is_planar(G):
        return False
    if "claw_free" in classes:
        from src.graph_generation import _is_claw_free
        if not _is_claw_free(G):
            return False
    return True


# ---------------------------------------------------------------------------

def search(conjecture, time_limit=60, verbose=False):
    """Search a counter-example for `conjecture`. Returns (G, violation, info)."""
    start = time.time()
    classes = conjecture.graph_classes
    seen = set()

    best = None
    visited_graphs = 0

    def consider(G):
        nonlocal best, visited_graphs
        if G is None or G.number_of_nodes() < 2:
            return None
        G = nx.convert_node_labels_to_integers(G)
        if not _is_in_class(G, classes):
            return None
        try:
            g6 = graph6(G)
        except Exception:
            return None
        if g6 in seen:
            return None
        seen.add(g6)
        cand = _evaluate(G, conjecture)
        visited_graphs += 1
        if cand is None:
            return None
        if best is None or cand.score > best.score:
            best = cand
        return cand

    # ----- Phase 1: templates -----
    templates = template_list(classes)
    random.shuffle(templates)
    for tpl in templates:
        if time.time() - start >= time_limit:
            break
        c = consider(tpl)
        if c is not None and c.v > 1e-9:
            return c.G, c.v, {"phase": "template", "n_evaluated": visited_graphs,
                              "elapsed": time.time() - start}

    # ----- Phase 2: local search with population -----
    population = []
    # Seed with the top templates we already evaluated, plus a few random graphs
    if best is not None:
        population.append(best)
    for _ in range(6):
        if time.time() - start >= time_limit:
            break
        G0 = random_for_class(classes)
        G0 = repair_class(G0, classes)
        c = consider(G0)
        if c is not None:
            population.append(c)
            if c.v > 1e-9:
                return c.G, c.v, {"phase": "init", "n_evaluated": visited_graphs,
                                   "elapsed": time.time() - start}
    if not population:
        # last-resort default
        Gd = nx.path_graph(8)
        Gd = repair_class(Gd, classes)
        c = consider(Gd)
        if c is not None:
            population.append(c)

    # local search
    stagnation = 0
    while time.time() - start < time_limit:
        if not population:
            break

        # Tournament selection
        parents = random.sample(population, min(3, len(population)))
        parent = max(parents, key=lambda c: c.score)
        H = mutate(parent.G, classes)
        H = repair_class(H, classes)
        c = consider(H)
        if c is None:
            stagnation += 1
        else:
            if c.v > 1e-9:
                return c.G, c.v, {"phase": "search", "n_evaluated": visited_graphs,
                                   "elapsed": time.time() - start}
            if c.score > parent.score:
                stagnation = 0
                # add to population
                population.append(c)
                if len(population) > 12:
                    population.sort(key=lambda x: x.score, reverse=True)
                    population = population[:8]
            else:
                stagnation += 1

        # Restart on stagnation: inject diversity
        if stagnation > 80:
            stagnation = 0
            G0 = random_for_class(classes, min_n=8, max_n=random.choice([16, 22, 30, 40]))
            G0 = repair_class(G0, classes)
            c = consider(G0)
            if c is not None:
                population.append(c)
                if c.v > 1e-9:
                    return c.G, c.v, {"phase": "restart", "n_evaluated": visited_graphs,
                                       "elapsed": time.time() - start}

    if best is None:
        return None, float("-inf"), {"phase": "none", "n_evaluated": visited_graphs,
                                      "elapsed": time.time() - start}
    return best.G, best.v, {"phase": "best", "n_evaluated": visited_graphs,
                             "elapsed": time.time() - start}
