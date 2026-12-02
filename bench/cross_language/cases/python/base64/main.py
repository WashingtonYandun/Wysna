import base64
src = bytes((i * 73 + 19) % 256 for i in range(16384))
total_enc = total_sum = 0
for _ in range(40):
    e = base64.b64encode(src)
    total_enc += len(e)
    d = base64.b64decode(e)
    total_sum += sum(d)
print(total_enc, total_sum)
