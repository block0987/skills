"""Deterministic single-site edits to one Python function, never to files on disk."""
import ast

SWAPS = {
    ast.Lt: ast.LtE, ast.LtE: ast.Lt, ast.Gt: ast.GtE, ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq, ast.NotEq: ast.Eq, ast.In: ast.NotIn, ast.NotIn: ast.In,
    ast.Is: ast.IsNot, ast.IsNot: ast.Is,
    ast.And: ast.Or, ast.Or: ast.And, ast.Add: ast.Sub, ast.Sub: ast.Add,
    ast.Mult: ast.FloorDiv, ast.FloorDiv: ast.Mult,
}


def function(tree, name):
    scope = tree
    for part in name.split("."):
        matches = [n for n in scope.body
                   if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                   and n.name == part]
        if len(matches) != 1:
            raise ValueError(f"expected one definition for {name}")
        scope = matches[0]
    if isinstance(scope, ast.ClassDef):
        raise ValueError("select a method with Class.method")
    return scope


def edits(tree, name):
    """Yield site information and a deferred edit. Keep AST annotations out of scope."""
    fn = function(tree, name)
    stack = list(reversed(fn.body))
    while stack:
        node = stack.pop()
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(reversed(list(ast.iter_child_nodes(node))))
        pos = {"line": node.lineno, "column": node.col_offset+1} if hasattr(node, "lineno") else {}
        if isinstance(node, (ast.Compare, ast.BinOp, ast.BoolOp, ast.AugAssign)):
            ops = node.ops if isinstance(node, ast.Compare) else [node.op]
            for i, op in enumerate(ops):
                swap = SWAPS.get(type(op))
                if not swap:
                    continue
                desc = f"{type(op).__name__}->{swap.__name__}"
                if isinstance(node, ast.Compare):
                    yield dict(pos, edit=f"{desc}[{i}]"), lambda n=node, j=i, s=swap: n.ops.__setitem__(j, s())
                else:
                    yield dict(pos, edit=desc), lambda n=node, s=swap: setattr(n, "op", s())
        if isinstance(node, ast.BoolOp):
            for i in range(len(node.values)):
                def omit(n=node, j=i):
                    # Keep the original short-circuit order and the surviving operand's value.
                    if len(n.values) == 2:
                        identity = isinstance(n.op, ast.And)
                        n.values = [ast.copy_location(ast.Constant(identity), n), n.values[1-j]]
                    else:
                        del n.values[j]
                yield dict(pos, edit=f"omit condition {i+1}"), omit
        if isinstance(node, ast.Constant) and type(node.value) is bool:
            yield dict(pos, edit=f"return {not node.value}"), lambda n=node: setattr(n, "value", not n.value)
        if isinstance(node, ast.If):
            def drop(n=node):
                n.test = ast.copy_location(ast.Constant(False), n.test)
            yield dict(pos, edit="skip if branch"), drop
