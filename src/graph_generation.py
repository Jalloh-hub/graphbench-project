"""
Generators returning a list of *templates* (concrete graph instances) and
*samplers* (random generators producing a graph of a given size).

Templates are tried first because many counter-examples in the literature are
specific named graphs (subdivided stars, coronas, generalized Petersen,
gluings of K_n, friendship graphs, ...). They are NOT counter-examples
themselves: they are generic graph families.
"""

import random
import networkx as nx


# ---------------------------------------------------------------------------
# Generic random generators
# ---------------------------------------------------------------------------

def random_connected(min_n=6, max_n=20):
    n = random.randint(min_n, max_n)
    p = random.uniform(2.0 / n, 0.6)
    G = nx.erdos_renyi_graph(n, p)
    if not nx.is_connected(G):
        comps = list(nx.connected_components(G))
        for i in range(len(comps) - 1):
            u = random.choice(list(comps[i]))
            v = random.choice(list(comps[i + 1]))
            G.add_edge(u, v)
    return G


def random_tree(min_n=6, max_n=30):
    n = random.randint(min_n, max_n)
    return nx.random_labeled_tree(n) if hasattr(nx, "random_labeled_tree") else nx.random_tree(n)


def random_bipartite(min_n=6, max_n=20):
    n1 = random.randint(2, max_n // 2)
    n2 = random.randint(2, max_n - n1)
    p = random.uniform(0.2, 0.7)
    G = nx.bipartite.random_graph(n1, n2, p)
    if not nx.is_connected(G):
        # add a few edges between sides until connected
        left = [v for v, d in G.nodes(data=True) if d.get("bipartite") == 0]
        right = [v for v, d in G.nodes(data=True) if d.get("bipartite") == 1]
        for u in left:
            for v in right:
                if not nx.is_connected(G):
                    G.add_edge(u, v)
                else:
                    break
            if nx.is_connected(G):
                break
    return G


def random_planar(min_n=6, max_n=18):
    n = random.randint(min_n, max_n)
    for _ in range(15):
        radius = random.uniform(0.25, 0.55)
        G = nx.random_geometric_graph(n, radius=radius)
        if nx.is_planar(G):
            if nx.is_connected(G):
                return G
            comps = list(nx.connected_components(G))
            for i in range(len(comps) - 1):
                u = random.choice(list(comps[i]))
                v = random.choice(list(comps[i + 1]))
                G.add_edge(u, v)
                if not nx.is_planar(G):
                    G.remove_edge(u, v)
            if nx.is_connected(G) and nx.is_planar(G):
                return G
    # fallback: a tree (always planar)
    return nx.random_labeled_tree(n) if hasattr(nx, "random_labeled_tree") else nx.random_tree(n)


def random_claw_free(min_n=6, max_n=20):
    """Reliable strategy: line graph of an arbitrary simple graph is claw-free."""
    n_base = random.randint(max(3, min_n // 2), max(4, max_n // 2))
    p = random.uniform(0.2, 0.6)
    base = nx.erdos_renyi_graph(n_base, p)
    if not nx.is_connected(base):
        comps = list(nx.connected_components(base))
        for i in range(len(comps) - 1):
            u = random.choice(list(comps[i]))
            v = random.choice(list(comps[i + 1]))
            base.add_edge(u, v)
    if base.number_of_edges() < 2:
        base = nx.path_graph(random.randint(min_n, max_n))
    L = nx.line_graph(base)
    L = nx.convert_node_labels_to_integers(L)
    return L


# ---------------------------------------------------------------------------
# Named templates (parametrised graph families). Each returns a fresh graph.
# ---------------------------------------------------------------------------

def t_path(n):
    return nx.path_graph(n)


def t_cycle(n):
    return nx.cycle_graph(n)


def t_complete(n):
    return nx.complete_graph(n)


def t_complete_bipartite(a, b):
    return nx.complete_bipartite_graph(a, b)


def t_star(n):
    return nx.star_graph(n)  # K_{1,n}, has n+1 vertices


def t_wheel(n):
    return nx.wheel_graph(n)  # has n vertices total


def t_petersen():
    return nx.petersen_graph()


def t_generalized_petersen(n, k):
    """Generalized Petersen GP(n,k): two cycles linked. Always 2n vertices, 3-regular."""
    G = nx.Graph()
    for i in range(n):
        G.add_edge(i, (i + 1) % n)              # outer cycle
        G.add_edge(n + i, n + ((i + k) % n))    # inner cycle
        G.add_edge(i, n + i)                    # spokes
    return G


def t_subdivided_star(k, s=2):
    """K_{1,k} with each edge subdivided s times. Counter-example for 1587 with k=5,s=2."""
    G = nx.Graph()
    center = 0
    next_id = 1
    for _ in range(k):
        prev = center
        for _ in range(s + 1):
            G.add_edge(prev, next_id)
            prev = next_id
            next_id += 1
    return G


def t_spider(legs, length):
    """Spider with `legs` paths of `length` edges from a central vertex."""
    return t_subdivided_star(legs, length - 1)


def t_caterpillar(spine, leaves_per_node):
    """Path of length `spine` with `leaves_per_node` pendants on each spine vertex."""
    G = nx.path_graph(spine)
    next_id = spine
    for v in range(spine):
        for _ in range(leaves_per_node):
            G.add_edge(v, next_id)
            next_id += 1
    return G


def t_corona(G, k=1):
    """G ∘ K_1 repeated: attach k pendants to every vertex of G."""
    H = G.copy()
    H = nx.convert_node_labels_to_integers(H)
    next_id = H.number_of_nodes()
    original = list(H.nodes())
    for v in original:
        for _ in range(k):
            H.add_edge(v, next_id)
            next_id += 1
    return H


def t_friendship(k):
    """k triangles sharing a common vertex (windmill F_k). 2k+1 vertices."""
    G = nx.Graph()
    G.add_node(0)
    for i in range(k):
        u, v = 1 + 2 * i, 2 + 2 * i
        G.add_edge(0, u)
        G.add_edge(0, v)
        G.add_edge(u, v)
    return G


def t_glued_kn(num, k):
    """`num` copies of K_k joined linearly by single edges."""
    G = nx.Graph()
    for c in range(num):
        base = c * k
        for i in range(k):
            for j in range(i + 1, k):
                G.add_edge(base + i, base + j)
        if c > 0:
            G.add_edge(c * k - 1, c * k)
    return G


def t_double_star(a, b):
    G = nx.Graph()
    G.add_edge(0, 1)
    nid = 2
    for _ in range(a):
        G.add_edge(0, nid)
        nid += 1
    for _ in range(b):
        G.add_edge(1, nid)
        nid += 1
    return G


def t_book(k):
    """Book graph B_k: k triangles sharing an edge."""
    G = nx.Graph()
    G.add_edge(0, 1)
    for i in range(k):
        G.add_edge(0, 2 + i)
        G.add_edge(1, 2 + i)
    return G


def t_grid(a, b):
    G = nx.grid_2d_graph(a, b)
    return nx.convert_node_labels_to_integers(G)


def t_random_regular(n, d):
    if (n * d) % 2 != 0 or d >= n:
        return None
    try:
        return nx.random_regular_graph(d, n)
    except Exception:
        return None


def t_lollipop(m, k):
    """K_m with a path of length k attached."""
    return nx.lollipop_graph(m, k)


def t_barbell(m, k):
    """Two K_m connected by a path of length k."""
    return nx.barbell_graph(m, k)


def t_line_of_complete_bipartite(a, b):
    G = nx.complete_bipartite_graph(a, b)
    L = nx.line_graph(G)
    return nx.convert_node_labels_to_integers(L)


# ---------------------------------------------------------------------------
# Build a template list adapted to the conjecture's class
# ---------------------------------------------------------------------------

def template_list(graph_classes):
    """Return a list of candidate templates suitable for the given graph class.
    Templates that don't satisfy the class will be filtered later by repair_class.
    """
    classes = set(graph_classes or [])
    templates = []

    # Always include a wide structural variety.
    for n in (6, 8, 10, 12, 14, 16, 18, 20, 22, 25):
        templates.append(t_path(n))
        templates.append(t_cycle(n))
    for n in (5, 7, 9, 11, 13, 17, 19):
        templates.append(t_path(n))
    for n in (6, 8, 10, 12, 14, 16, 20, 24):
        templates.append(t_caterpillar(n // 2, 1))
        templates.append(t_caterpillar(n // 2, 2))

    # Subdivided stars (key for 1587-type conjectures)
    for k in range(3, 9):
        for s in range(1, 5):
            templates.append(t_subdivided_star(k, s))

    # Coronas
    for n in (4, 5, 6, 7, 8, 9, 10):
        templates.append(t_corona(nx.path_graph(n), 1))
        templates.append(t_corona(nx.cycle_graph(n), 1))

    # Double stars
    for a in (2, 3, 4, 5, 6):
        for b in (2, 3, 4, 5, 6):
            templates.append(t_double_star(a, b))

    # Spiders with various leg counts/lengths
    for legs in range(3, 9):
        for length in range(2, 6):
            templates.append(t_spider(legs, length))

    if "tree" not in classes:
        # Templates that are not trees
        for n in (4, 5, 6, 7, 8, 9, 10, 12):
            templates.append(t_complete(n))
        for a in (2, 3, 4, 5, 6, 7):
            for b in (2, 3, 4, 5, 6, 7):
                templates.append(t_complete_bipartite(a, b))
        for n in (5, 6, 7, 8, 9, 10, 12, 15):
            templates.append(t_wheel(n))
        templates.append(t_petersen())
        for n_p, k_p in [(5, 2), (6, 2), (7, 2), (7, 3), (8, 3), (9, 2),
                          (9, 4), (10, 3), (11, 2), (12, 5)]:
            templates.append(t_generalized_petersen(n_p, k_p))
        for k in (2, 3, 4, 5, 6, 8, 10):
            templates.append(t_friendship(k))
        for k in (2, 3, 4, 5, 6, 8):
            templates.append(t_book(k))
        for num, k in [(2, 3), (3, 3), (4, 3), (2, 4), (3, 4), (4, 4),
                        (2, 5), (3, 5), (2, 6)]:
            templates.append(t_glued_kn(num, k))
        for a in (3, 4, 5, 6, 7):
            for b in (3, 4, 5, 6, 7):
                templates.append(t_grid(a, b))
        for n, d in [(8, 3), (10, 3), (10, 4), (12, 3), (12, 4), (12, 5),
                      (14, 3), (16, 3), (16, 5), (20, 3)]:
            r = t_random_regular(n, d)
            if r is not None:
                templates.append(r)
        for m, k in [(3, 2), (4, 2), (4, 4), (5, 3), (6, 4)]:
            templates.append(t_lollipop(m, k))
        for m, k in [(3, 2), (4, 2), (4, 3), (5, 3), (6, 4)]:
            templates.append(t_barbell(m, k))
        for a in (2, 3, 4, 5):
            for b in (2, 3, 4, 5):
                templates.append(t_line_of_complete_bipartite(a, b))

    # Filter by class quickly (drop obvious mismatches; repair will fix the rest)
    if "tree" in classes:
        templates = [g for g in templates if nx.is_tree(g)]
    if "bipartite" in classes:
        templates = [g for g in templates if nx.is_bipartite(g)]
    if "planar" in classes:
        templates = [g for g in templates if nx.is_planar(g)]
    if "claw_free" in classes:
        templates = [g for g in templates if _is_claw_free(g)]

    # Always keep connected
    templates = [g for g in templates if g.number_of_nodes() >= 2 and nx.is_connected(g)]
    return templates


def _is_claw_free(G):
    """Check that G has no induced K_{1,3}."""
    for v in G.nodes():
        nbrs = list(G.neighbors(v))
        if len(nbrs) < 3:
            continue
        # Look for 3 mutually non-adjacent neighbours
        for i in range(len(nbrs)):
            for j in range(i + 1, len(nbrs)):
                if G.has_edge(nbrs[i], nbrs[j]):
                    continue
                for k in range(j + 1, len(nbrs)):
                    if not G.has_edge(nbrs[i], nbrs[k]) and not G.has_edge(nbrs[j], nbrs[k]):
                        return False
    return True


def random_for_class(graph_classes, min_n=6, max_n=24):
    classes = set(graph_classes or [])
    if "tree" in classes:
        return random_tree(min_n, max_n)
    if "bipartite" in classes:
        return random_bipartite(min_n, max_n)
    if "planar" in classes:
        return random_planar(min_n, max_n)
    if "claw_free" in classes:
        return random_claw_free(min_n, max_n)
    return random_connected(min_n, max_n)
