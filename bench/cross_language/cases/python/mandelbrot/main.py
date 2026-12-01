import sys
size = int(sys.argv[1]) if len(sys.argv) > 1 else 400
inv = 1.0 / float(size)
inside = 0
weighted = 0
for y in range(size):
    ci = 2.0 * y * inv - 1.0
    for x in range(size):
        cr = 2.0 * x * inv - 1.5
        zr = zi = 0.0
        for _ in range(50):
            zr2, zi2 = zr * zr, zi * zi
            if zr2 + zi2 > 4.0:
                break
            zi = 2.0 * zr * zi + ci
            zr = zr2 - zi2 + cr
        else:
            inside += 1
            weighted = (weighted + y * size + x + 1) % 1000000007
print(inside, weighted)
