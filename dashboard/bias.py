"""Small MLX joint-score offsets. The active prefix belongs to one decoder."""
from collections import defaultdict


class PrefixBias:
    def __init__(self, paths, boundary):
        edges = defaultdict(set)
        self.roots = set()
        for path in paths:
            if path[0] != boundary:
                self.roots.add(path[0])
            for i in range(1, len(path)):
                if path[:i] != [boundary]:
                    edges[tuple(path[:i])].add(path[i])
        self.edges = edges
        self.depth = max(map(len, edges), default=0)

    def next(self, tokens):
        suffix = tuple(tokens[-self.depth:]) if self.depth else ()
        found = set()
        for i in range(len(suffix)):
            found.update(self.edges.get(suffix[i:], ()))
        return found


class BiasedJoint:
    """Per-stream proxy. Keep the installed greedy loop and predictor intact."""

    def __init__(self, model, tokens, tree, vectors):
        self.model = model
        self.tokens = tokens
        self.tree = tree
        self.vectors = vectors
        self.count = -1

    def __copy__(self):
        return type(self)(self.model, self.tokens, self.tree, self.vectors)

    def __getattr__(self, name):
        return getattr(self.model, name)

    def joint(self, encoded, prediction):
        logits = self.model.joint(encoded, prediction)
        if len(self.tokens) != self.count:
            self.count = len(self.tokens)
            self.bias = self.vectors[frozenset(self.tree.next(self.tokens))]
        return logits if self.bias is None else logits + self.bias


def compile_bias(model, tree, entry, continuation):
    import mlx.core as mx
    import numpy as np

    vectors = {}
    for targets in {frozenset(tree.next(p)) for p in [(), *tree.edges]}:
        if not targets and not entry:
            vectors[targets] = None
            continue
        bias = np.zeros(model.blank_id + 1, dtype=np.float32)
        bias[list(tree.roots)] = entry
        bias[list(targets)] = continuation
        vectors[targets] = mx.array(bias)
    mx.eval(*[v for v in vectors.values() if v is not None])
    return tree, vectors
