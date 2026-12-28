"""Small finite models for use in independent verification contracts."""
from itertools import product


def choose(rows, *, priority=False):
    """Return the winning (requirement, outcome) and reject gaps or accidental overlaps."""
    hits = []
    for rule, condition, outcome in rows:
        if type(condition) is not bool:
            raise TypeError(f"{rule}: guard must be a boolean")
        if condition:
            hits.append((rule, outcome))
    if not hits:
        raise ValueError("decision table gap")
    if len(hits) > 1 and not priority:
        raise ValueError(f"overlapping rules {[k for k, _ in hits]}")
    return hits[0]


def traces(actions, depth):
    """Enumerate action sequences, shortest first. Include rejected steps in the model."""
    alphabet = tuple(actions)
    if not alphabet or type(depth) is not int or depth < 0:
        raise ValueError("expected actions and a nonnegative depth")
    for length in range(depth + 1):
        for path in product(alphabet, repeat=length):
            yield list(path)
