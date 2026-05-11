"""
Mutation operators. Each takes a graph and returns a new graph (possibly the
same one if the mutation could not be applied).

The set of mutations is intentionally rich because different conjectures react
to different structural changes:
 - degree-related conjectures favour add_edge / remove_edge
 - matching/domination conjectures favour subdivide_edge / add_leaf / attach_path
 - clique/triangle conjectures favour attach_clique / add_triangle
 - spectral conjectures favour twin (duplicate vertex) and contract
"""

import random
import networkx as nx


def _fresh_id(G):
    if G.number_of_nodes() == 0:
        return 0
    return max(G.nodes()) + 1


def add_edge(G):
    n = G.number_of_nodes()
    if n < 2:
        return G
    H = G.copy()
    nodes = list(H.nodes())
    # try a few random pairs
    for _ in range(20):
        u, v = random.sample(nodes, 2)
        if not H.has_edge(u, v):
            H.add_edge(u, v)
            return H
    return H


def remove_edge(G):
    if G.number_of_edges() == 0:
        return G
    H = G.copy()
    u, v = random.choice(list(H.edges()))
    H.remove_edge(u, v)
    return H


def add_vertex(G):
    H = G.copy()
    new = _fresh_id(H)
    H.add_node(new)
    if G.number_of_nodes() > 0:
        # connect to 1-3 existing nodes so it stays interesting
        deg = random.randint(1, min(3, G.number_of_nodes()))
        targets = random.sample(list(G.nodes()), deg)
        for t in targets:
            H.add_edge(new, t)
    return H


def remove_vertex(G):
    if G.number_of_nodes() <= 3:
        return G
    H = G.copy()
    v = random.choice(list(H.nodes()))
    H.remove_node(v)
    return H


def subdivide_edge(G):
    """Replace an edge u-v by u-w-v with w a new vertex. Critical for matching/dom."""
    if G.number_of_edges() == 0:
        return G
    H = G.copy()
    u, v = random.choice(list(H.edges()))
    H.remove_edge(u, v)
    w = _fresh_id(H)
    H.add_edge(u, w)
    H.add_edge(w, v)
    return H


def add_leaf(G):
    """Attach a new pendant to a random existing vertex."""
    if G.number_of_nodes() == 0:
        return add_vertex(G)
    H = G.copy()
    v = random.choice(list(H.nodes()))
    new = _fresh_id(H)
    H.add_edge(v, new)
    return H


def add_path(G):
    """Attach a path of length 1-4 to a random vertex."""
    if G.number_of_nodes() == 0:
        return add_vertex(G)
    H = G.copy()
    v = random.choice(list(H.nodes()))
    length = random.randint(1, 4)
    prev = v
    for _ in range(length):
        new = _fresh_id(H)
        H.add_edge(prev, new)
        prev = new
    return H


def attach_clique(G):
    """Attach a small clique by sharing one vertex with G."""
    if G.number_of_nodes() == 0:
        return G
    H = G.copy()
    anchor = random.choice(list(H.nodes()))
    k = random.randint(2, 4)
    new_ids = [_fresh_id(H) + i for i in range(k)]
    # connect anchor with new ids and complete
    cluster = [anchor] + new_ids
    for i in range(len(cluster)):
        for j in range(i + 1, len(cluster)):
            H.add_edge(cluster[i], cluster[j])
    return H


def attach_triangle(G):
    """Add a triangle by reusing one vertex."""
    if G.number_of_nodes() == 0:
        return G
    H = G.copy()
    anchor = random.choice(list(H.nodes()))
    a = _fresh_id(H)
    b = a + 1
    H.add_edge(anchor, a)
    H.add_edge(anchor, b)
    H.add_edge(a, b)
    return H


def twin_vertex(G):
    """Add a 'true twin' v' having exactly the same neighbours as some v (plus optionally v)."""
    if G.number_of_nodes() == 0:
        return G
    H = G.copy()
    v = random.choice(list(H.nodes()))
    new = _fresh_id(H)
    H.add_node(new)
    for u in list(H.neighbors(v)):
        H.add_edge(new, u)
    if random.random() < 0.5:
        H.add_edge(new, v)  # true twin
    return H


def contract_edge(G):
    if G.number_of_edges() == 0 or G.number_of_nodes() <= 3:
        return G
    H = G.copy()
    u, v = random.choice(list(H.edges()))
    try:
        H = nx.contracted_edge(H, (u, v), self_loops=False)
        H = nx.convert_node_labels_to_integers(H)
    except Exception:
        return G
    return H


def two_swap(G):
    """Pick two edges (a,b) and (c,d) (disjoint), remove them, add (a,c) and (b,d)
    if not already present. Preserves degree sequence."""
    edges = list(G.edges())
    if len(edges) < 2:
        return G
    H = G.copy()
    for _ in range(15):
        e1, e2 = random.sample(edges, 2)
        a, b = e1
        c, d = e2
        if len({a, b, c, d}) < 4:
            continue
        if H.has_edge(a, c) or H.has_edge(b, d):
            continue
        H.remove_edge(a, b)
        H.remove_edge(c, d)
        H.add_edge(a, c)
        H.add_edge(b, d)
        return H
    return H


def rewire(G):
    """Move one edge endpoint."""
    if G.number_of_edges() == 0:
        return G
    H = G.copy()
    u, v = random.choice(list(H.edges()))
    H.remove_edge(u, v)
    nodes = list(H.nodes())
    for _ in range(10):
        x = random.choice(nodes)
        if x != u and not H.has_edge(u, x):
            H.add_edge(u, x)
            return H
    H.add_edge(u, v)
    return H


# ---------------------------------------------------------------------------
# Operator selection
# ---------------------------------------------------------------------------

ALL_MUTATIONS = [
    ("add_edge", add_edge, 2),
    ("remove_edge", remove_edge, 2),
    ("add_vertex", add_vertex, 1),
    ("remove_vertex", remove_vertex, 1),
    ("subdivide_edge", subdivide_edge, 2),
    ("add_leaf", add_leaf, 2),
    ("add_path", add_path, 2),
    ("attach_clique", attach_clique, 1),
    ("attach_triangle", attach_triangle, 1),
    ("twin_vertex", twin_vertex, 1),
    ("contract_edge", contract_edge, 1),
    ("two_swap", two_swap, 1),
    ("rewire", rewire, 2),
]


def operator_set_for(graph_classes):
    """Restrict the mutation set when class invariants must be preserved."""
    classes = set(graph_classes or [])
    ops = list(ALL_MUTATIONS)
    if "tree" in classes:
        # Trees: we must remain a tree. Use only operators that preserve tree-ness
        # (or are easy to repair). add_leaf, subdivide_edge, remove leaf via remove_vertex
        # of a degree-1 vertex.
        ops = [
            ("add_leaf", add_leaf, 3),
            ("subdivide_edge", subdivide_edge, 2),
            ("remove_leaf", _remove_leaf, 2),
            ("contract_edge", contract_edge, 1),
            ("add_path", add_path, 2),
        ]
    return ops


def _remove_leaf(G):
    if G.number_of_nodes() <= 2:
        return G
    leaves = [v for v in G.nodes() if G.degree(v) == 1]
    if not leaves:
        return G
    H = G.copy()
    H.remove_node(random.choice(leaves))
    return H


def mutate(G, graph_classes=None):
    ops = operator_set_for(graph_classes)
    names, fns, weights = zip(*ops)
    fn = random.choices(fns, weights=weights, k=1)[0]
    try:
        return fn(G)
    except Exception:
        return G
