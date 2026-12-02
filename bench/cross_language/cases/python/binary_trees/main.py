import sys
class Node:
    __slots__ = ("left", "right")
    def __init__(self, left=None, right=None):
        self.left = left
        self.right = right
def make_tree(depth):
    return Node(make_tree(depth - 1), make_tree(depth - 1)) if depth > 0 else Node()
def check_tree(n):
    return 1 + check_tree(n.left) + check_tree(n.right) if n.left is not None else 1
max_depth = int(sys.argv[1]) if len(sys.argv) > 1 else 14
min_depth = 4
long_lived = make_tree(max_depth)
total = 0
for depth in range(min_depth, max_depth + 1, 2):
    for _ in range(1 << (max_depth - depth + min_depth)):
        total += check_tree(make_tree(depth))
print(check_tree(long_lived), total)
