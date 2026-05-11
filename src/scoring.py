"""
Scoring functions used by the local search.

base_violation: the official violation as defined in the project statement.
heuristic_score: violation + soft guidance pushing the search toward graph
                 structures that empirically tend to violate the conjecture.

The heuristic is intentionally GENERIC (no per-id hard-coded knowledge) but
it does adapt to which invariants the conjecture involves.

A FunSearch-evolved replacement can be loaded at runtime via
``install_evolved_score(path)`` — this monkey-patches ``heuristic_score``
so the rest of the codebase (search.py) does not need to change.
"""

import importlib.util
import os

from src.invariants import compute_invariant


def base_violation(invariants_dict, conjecture):
    x = invariants_dict[conjecture.x_invariant]
    y = invariants_dict[conjecture.y_invariant]
    return conjecture.violation(x, y)


def compute_required_invariants(G, conjecture):
    """Compute exactly the invariants the conjecture is about, plus a few
    cheap structural ones used by the heuristic."""
    inv = {
        "n": G.number_of_nodes(),
        "m": G.number_of_edges(),
    }
    for name in (conjecture.x_invariant, conjecture.y_invariant):
        if name not in inv:
            inv[name] = compute_invariant(G, name)
    return inv


def heuristic_score(G, invariants_dict, conjecture):
    """Score to maximise. Includes the violation plus soft guidance terms."""
    v = base_violation(invariants_dict, conjecture)

    # Once the violation is positive we're done: reward strongly so the search
    # can stop quickly.
    if v > 1e-9:
        return 1e6 + v

    n = invariants_dict["n"]
    m = invariants_dict["m"]
    if n <= 1:
        return v - 100  # dead-end

    # Generic guidance based on which invariants the conjecture mentions.
    score = v
    x_name = conjecture.x_invariant
    y_name = conjecture.y_invariant

    # Push toward extreme x for >= conjectures (we want y small relative to x)
    # and toward extreme x for <= conjectures (we want y large relative to x).
    # In both cases, *larger* graphs tend to give wider gaps.
    score += 0.001 * n

    # Diversity push: avoid trivial graphs (too small / too dense / too sparse).
    if n > 1:
        density = 2 * m / (n * (n - 1))
        # mild penalty for extremes
        if density < 0.05 or density > 0.95:
            score -= 0.5

    # Encourage relevant structural perturbations:
    # - matching/total_domination conjectures love subdivided & pendant-rich graphs
    if "matching_number" in (x_name, y_name) or "total_domination_number" in (x_name, y_name) \
       or "domination_number" in (x_name, y_name) or "independent_domination_number" in (x_name, y_name):
        leaves = sum(1 for _, d in G.degree() if d == 1)
        score += 0.05 * leaves

    # - clique/triangle conjectures: push triangle count
    if "clique_number" in (x_name, y_name) or "triangle_number" in (x_name, y_name):
        # cheap proxy: encourage edges (without computing triangles here)
        score += 0.005 * m

    # - degree-based conjectures: push toward extreme degree
    if "maximum_degree" in (x_name, y_name) or "minimum_degree" in (x_name, y_name) \
       or "average_degree" in (x_name, y_name):
        score += 0.001 * m

    return score


# ---------------------------------------------------------------------------
# Hot-swap support for the FunSearch-evolved score
# ---------------------------------------------------------------------------

def install_evolved_score(path):
    """Load ``heuristic_score`` from an external Python file and replace the
    module-level binding. The file must define a function with that name.
    """
    if not path or not os.path.isfile(path):
        raise FileNotFoundError(f"Evolved score file not found: {path}")
    spec = importlib.util.spec_from_file_location("evolved_score_module", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    if not hasattr(mod, "heuristic_score"):
        raise AttributeError(f"{path} does not define heuristic_score")
    global heuristic_score
    heuristic_score = mod.heuristic_score
    # Re-bind in the search module if already imported
    try:
        from src import search as _search
        _search.heuristic_score = heuristic_score
    except Exception:
        pass
    return heuristic_score
