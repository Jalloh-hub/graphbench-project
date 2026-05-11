"""
Comprehensive invariants for the GraphBench benchmark.

Caching: all invariants are cached per graph6 string so we never recompute
the same invariant on the same graph twice during a search.

Names match the benchmark column names in benchmark.xlsx:
  order, size, diameter, radius, density,
  minimum_degree, maximum_degree, average_degree,
  clique_number, triangle_number,
  domination_number, total_domination_number,
  independence_number, vertex_cover_number,
  independent_domination_number, matching_number,
  randic_index, harmonic_index,
  first_zagreb_index, second_zagreb_index,
  proximity, remoteness,
  largest_eigenvalue, largest_distance_eigenvalue,
  second_smallest_laplace_eigenvalue
"""

import math
import networkx as nx
import numpy as np


# ---------------------------------------------------------------------------
# Cache
# ---------------------------------------------------------------------------
_CACHE = {}


def _key(G):
    """A canonical key for caching. graph6 is canonical for relabelled graphs."""
    H = nx.convert_node_labels_to_integers(G)
    try:
        return nx.to_graph6_bytes(H, header=False).decode().strip()
    except Exception:
        return None


def clear_cache():
    _CACHE.clear()


# ---------------------------------------------------------------------------
# Bitmask exact algorithms (for small n)
# ---------------------------------------------------------------------------

def _neighbor_masks(G):
    """For each integer-labelled node, the bitmask of its closed neighbourhood."""
    H = nx.convert_node_labels_to_integers(G)
    n = H.number_of_nodes()
    closed = [0] * n
    open_ = [0] * n
    for v in range(n):
        m_open = 0
        for u in H.neighbors(v):
            m_open |= (1 << u)
        closed[v] = m_open | (1 << v)
        open_[v] = m_open
    return n, closed, open_


def _domination_bitmask(G):
    """Exact minimum dominating set via greedy + branch-and-bound on small n."""
    n, closed, _ = _neighbor_masks(G)
    if n == 0:
        return 0
    full = (1 << n) - 1
    order = sorted(range(n), key=lambda v: bin(closed[v]).count("1"), reverse=True)

    best = [n]

    def search(covered, depth):
        if covered == full:
            best[0] = min(best[0], depth)
            return
        if depth + 1 >= best[0]:
            return
        # pick uncovered vertex with fewest covering options to branch on
        uncovered = full & ~covered
        v = (uncovered & -uncovered).bit_length() - 1
        # Candidates that cover v
        candidates = [u for u in range(n) if closed[u] & (1 << v)]
        candidates.sort(key=lambda u: bin(closed[u] & ~covered).count("1"), reverse=True)
        for u in candidates:
            search(covered | closed[u], depth + 1)

    search(0, 0)
    return best[0]


def _total_domination_bitmask(G):
    """Exact total domination: every vertex (including those in S) must have a
    neighbour in S (open neighbourhood domination)."""
    n, _, open_ = _neighbor_masks(G)
    if n == 0:
        return 0
    if any(open_[v] == 0 for v in range(n)):
        # isolated vertex => no total dominating set; return n (sentinel)
        return n
    full = (1 << n) - 1

    best = [n]

    def search(covered, chosen_count, last):
        if covered == full:
            best[0] = min(best[0], chosen_count)
            return
        if chosen_count + 1 >= best[0]:
            return
        uncovered = full & ~covered
        v = (uncovered & -uncovered).bit_length() - 1
        candidates = [u for u in range(last, n) if open_[u] & (1 << v)]
        candidates.sort(key=lambda u: bin(open_[u] & ~covered).count("1"), reverse=True)
        for u in candidates:
            search(covered | open_[u], chosen_count + 1, 0)

    # Need any vertex u in S (to dominate that u via a neighbour in S),
    # so we just iterate. The simplified search above ignores `last`; that's fine.
    search(0, 0, 0)
    return best[0]


def _independence_number(G):
    """Maximum independent set size (exact, via NetworkX's max_clique on complement
    if small, else branch-and-bound)."""
    n = G.number_of_nodes()
    if n == 0:
        return 0
    # Use Bron-Kerbosch on the complement
    Gc = nx.complement(G)
    best = 0
    for clique in nx.find_cliques(Gc):
        if len(clique) > best:
            best = len(clique)
    return best


def _independent_domination_bitmask(G):
    """Minimum independent dominating set."""
    n, closed, _ = _neighbor_masks(G)
    if n == 0:
        return 0
    H = nx.convert_node_labels_to_integers(G)
    adj = [set(H.neighbors(v)) for v in range(n)]
    full = (1 << n) - 1

    best = [n]

    def search(covered, chosen_set, depth):
        if covered == full:
            best[0] = min(best[0], depth)
            return
        if depth + 1 >= best[0]:
            return
        uncovered = full & ~covered
        v = (uncovered & -uncovered).bit_length() - 1
        # vertices that cover v AND are not adjacent to any chosen vertex
        for u in range(n):
            if not (closed[u] & (1 << v)):
                continue
            if any(u in adj[s] for s in chosen_set):
                continue
            chosen_set.append(u)
            search(covered | closed[u], chosen_set, depth + 1)
            chosen_set.pop()

    search(0, [], 0)
    return best[0]


# ---------------------------------------------------------------------------
# Approximations / fallbacks for large graphs
# ---------------------------------------------------------------------------

def _greedy_domination(G):
    H = nx.convert_node_labels_to_integers(G)
    nodes = list(H.nodes())
    uncovered = set(nodes)
    count = 0
    while uncovered:
        v = max(nodes, key=lambda x: len((set(H.neighbors(x)) | {x}) & uncovered))
        uncovered -= (set(H.neighbors(v)) | {v})
        count += 1
    return count


def _greedy_total_domination(G):
    H = nx.convert_node_labels_to_integers(G)
    nodes = list(H.nodes())
    if any(H.degree(v) == 0 for v in nodes):
        return len(nodes)
    uncovered = set(nodes)
    count = 0
    while uncovered:
        v = max(nodes, key=lambda x: len(set(H.neighbors(x)) & uncovered))
        uncovered -= set(H.neighbors(v))
        count += 1
    return count


def _greedy_independent_domination(G):
    """Greedy independent dominating set: take a maximal independent set then
    extend if not dominating (it always is for connected graphs)."""
    H = nx.convert_node_labels_to_integers(G)
    nodes = sorted(H.nodes(), key=lambda v: H.degree(v))
    chosen = []
    forbidden = set()
    for v in nodes:
        if v not in forbidden:
            chosen.append(v)
            forbidden.add(v)
            forbidden.update(H.neighbors(v))
    # All non-chosen are neighbours of chosen, so it dominates.
    return len(chosen)


# ---------------------------------------------------------------------------
# Spectral / topological invariants
# ---------------------------------------------------------------------------

def _largest_eigenvalue(G):
    H = nx.convert_node_labels_to_integers(G)
    A = nx.adjacency_matrix(H).toarray().astype(float)
    if A.size == 0:
        return 0.0
    eigs = np.linalg.eigvalsh(A)
    return float(eigs[-1])


def _largest_distance_eigenvalue(G):
    if not nx.is_connected(G) or G.number_of_nodes() < 2:
        return 0.0
    H = nx.convert_node_labels_to_integers(G)
    n = H.number_of_nodes()
    D = np.zeros((n, n))
    sp = dict(nx.all_pairs_shortest_path_length(H))
    for u in range(n):
        for v in range(n):
            D[u, v] = sp[u].get(v, 0)
    eigs = np.linalg.eigvalsh(D)
    return float(eigs[-1])


def _algebraic_connectivity(G):
    """Second smallest Laplacian eigenvalue."""
    H = nx.convert_node_labels_to_integers(G)
    n = H.number_of_nodes()
    if n < 2:
        return 0.0
    L = nx.laplacian_matrix(H).toarray().astype(float)
    eigs = np.linalg.eigvalsh(L)
    return float(eigs[1])


def _proximity_remoteness(G):
    """Min and max average transmission over vertices."""
    if not nx.is_connected(G) or G.number_of_nodes() < 2:
        return 0.0, 0.0
    H = nx.convert_node_labels_to_integers(G)
    n = H.number_of_nodes()
    sp = dict(nx.all_pairs_shortest_path_length(H))
    avg_dists = []
    for v in range(n):
        s = sum(sp[v].get(u, 0) for u in range(n))
        avg_dists.append(s / (n - 1))
    return min(avg_dists), max(avg_dists)


def _randic_index(G):
    H = nx.convert_node_labels_to_integers(G)
    s = 0.0
    for u, v in H.edges():
        du, dv = H.degree(u), H.degree(v)
        if du > 0 and dv > 0:
            s += 1.0 / math.sqrt(du * dv)
    return s


def _harmonic_index(G):
    H = nx.convert_node_labels_to_integers(G)
    s = 0.0
    for u, v in H.edges():
        du, dv = H.degree(u), H.degree(v)
        if du + dv > 0:
            s += 2.0 / (du + dv)
    return s


def _first_zagreb(G):
    return sum(d * d for _, d in G.degree())


def _second_zagreb(G):
    s = 0
    for u, v in G.edges():
        s += G.degree(u) * G.degree(v)
    return s


# ---------------------------------------------------------------------------
# Public dispatcher
# ---------------------------------------------------------------------------

# Threshold under which we use exact bitmask / backtracking for NP-hard invariants.
EXACT_LIMIT = 28


def compute_invariant(G, name):
    """Return the named invariant for G. Cached by graph6."""
    key = _key(G)
    if key is not None:
        cached = _CACHE.get((key, name))
        if cached is not None:
            return cached
    val = _compute(G, name)
    if key is not None:
        _CACHE[(key, name)] = val
    return val


def _compute(G, name):
    n = G.number_of_nodes()
    m = G.number_of_edges()

    if name in ("order", "n"):
        return n
    if name in ("size", "m"):
        return m

    if name == "density":
        return nx.density(G)

    degs = [d for _, d in G.degree()]
    if name == "minimum_degree":
        return min(degs) if degs else 0
    if name == "maximum_degree":
        return max(degs) if degs else 0
    if name == "average_degree":
        return (sum(degs) / n) if n else 0.0

    if name == "diameter":
        if n < 2:
            return 0
        if not nx.is_connected(G):
            return n  # sentinel
        return nx.diameter(G)
    if name == "radius":
        if n < 2:
            return 0
        if not nx.is_connected(G):
            return n
        return nx.radius(G)

    if name == "triangle_number":
        return sum(nx.triangles(G).values()) // 3

    if name == "clique_number":
        if n == 0:
            return 0
        best = 1
        for c in nx.find_cliques(G):
            if len(c) > best:
                best = len(c)
        return best

    if name == "matching_number":
        return len(nx.max_weight_matching(G, maxcardinality=True))

    if name == "domination_number":
        if n == 0:
            return 0
        if n <= EXACT_LIMIT:
            return _domination_bitmask(G)
        return _greedy_domination(G)

    if name == "total_domination_number":
        if n == 0:
            return 0
        if n <= EXACT_LIMIT:
            return _total_domination_bitmask(G)
        return _greedy_total_domination(G)

    if name == "independent_domination_number":
        if n == 0:
            return 0
        if n <= EXACT_LIMIT:
            return _independent_domination_bitmask(G)
        return _greedy_independent_domination(G)

    if name == "independence_number":
        return _independence_number(G)

    if name == "vertex_cover_number":
        return n - _independence_number(G)

    if name == "randic_index":
        return _randic_index(G)
    if name == "harmonic_index":
        return _harmonic_index(G)
    if name == "first_zagreb_index":
        return _first_zagreb(G)
    if name == "second_zagreb_index":
        return _second_zagreb(G)

    if name == "proximity":
        return _proximity_remoteness(G)[0]
    if name == "remoteness":
        return _proximity_remoteness(G)[1]

    if name == "largest_eigenvalue":
        return _largest_eigenvalue(G)
    if name == "largest_distance_eigenvalue":
        return _largest_distance_eigenvalue(G)
    if name == "second_smallest_laplace_eigenvalue":
        return _algebraic_connectivity(G)

    raise ValueError(f"Invariant non supporté : {name}")
