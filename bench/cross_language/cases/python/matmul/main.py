import sys
n = int(sys.argv[1]) if len(sys.argv) > 1 else 128
a = [((i * 31 + j * 17) % 100) / 100.0 for i in range(n) for j in range(n)]
b = [((i * 13 + j * 29) % 100) / 100.0 for i in range(n) for j in range(n)]
c = [0.0] * (n * n)
for i in range(n):
    row = i * n
    for k in range(n):
        aik = a[row + k]
        krow = k * n
        for j in range(n):
            c[row + j] += aik * b[krow + j]
trace = sum(c[i * n + i] for i in range(n))
total = sum(c)
print(int(round(trace * 1000.0)), int(round(total * 10.0)))
