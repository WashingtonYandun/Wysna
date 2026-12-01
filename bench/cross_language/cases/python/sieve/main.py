limit = 100000
flags = bytearray([1]) * (limit + 1)
count = sum_lo = 0
for _ in range(20):
    flags[:] = b"\x01" * (limit + 1)
    flags[0] = flags[1] = 0
    p = 2
    while p * p <= limit:
        if flags[p]:
            for m in range(p * p, limit + 1, p):
                flags[m] = 0
        p += 1
    count = 0
    sum_lo = 0
    for k in range(2, limit + 1):
        if flags[k]:
            count += 1
            sum_lo = (sum_lo + k) % 1000000007
print(count, sum_lo)
