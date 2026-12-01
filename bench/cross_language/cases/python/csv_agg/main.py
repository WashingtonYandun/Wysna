import csv, sys
if len(sys.argv) < 2: sys.exit(2)
accepted = na = eu = apac = latam = 0
with open(sys.argv[1], "r", encoding="utf-8", newline="") as f:
    reader = csv.reader(f)
    next(reader)
    for row in reader:
        if int(row[0]) > 0 and row[4] == "true":
            u = int(row[3])
            accepted += 1
            r = row[1]
            if r == "NA": na += u
            elif r == "EU": eu += u
            elif r == "APAC": apac += u
            elif r == "LATAM": latam += u
print(accepted, na, eu, apac, latam)
