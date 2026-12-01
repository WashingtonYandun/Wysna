import sys
def build_tree(depth, seed):
    seed[0] = (seed[0] * 1309 + 13849) & 65535
    return [] if depth <= 0 else [build_tree(depth - 1, seed) for _ in range(4)]
def count_tree(n):
    return 1 + sum(count_tree(c) for c in n)
depth = int(sys.argv[1]) if len(sys.argv) > 1 else 7
rounds = int(sys.argv[2]) if len(sys.argv) > 2 else 5
seed = [74755]
print(sum(count_tree(build_tree(depth, seed)) for _ in range(rounds)))
