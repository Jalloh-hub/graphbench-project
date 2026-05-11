import networkx as nx


def relabel(G):
    """Return a copy of G with integer labels 0..n-1 (graph6 requires this)."""
    return nx.convert_node_labels_to_integers(G, first_label=0, ordering="default")


def graph6(G):
    """Encode G as a graph6 string."""
    H = relabel(G)
    return nx.to_graph6_bytes(H, header=False).decode().strip()


def from_graph6(s):
    """Decode a graph6 string into a NetworkX graph."""
    return nx.from_graph6_bytes(s.encode())
