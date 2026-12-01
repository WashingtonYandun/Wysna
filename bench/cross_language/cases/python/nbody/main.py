import math, sys
n = int(sys.argv[1]) if len(sys.argv) > 1 else 500000
pi = 3.141592653589793
sm = 4.0 * pi * pi
dy = 365.24
b = [
    [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, sm],
    [4.84143144246472090, -1.16032004402742839, -0.103622044471123109, 0.00166007664274403694 * dy, 0.00769901118419740425 * dy, -0.0000690460016972063023 * dy, 0.000954791938424326609 * sm],
    [8.34336671824457987, 4.12479856412430479, -0.403523417114321381, -0.00276742510726862411 * dy, 0.00499852801234917238 * dy, 0.0000230417297573763929 * dy, 0.000285885980666130812 * sm],
    [12.8943695621391310, -15.1111514016986312, -0.223307578892655734, 0.00296460137564761618 * dy, 0.00237847173959480950 * dy, -0.0000296589568540237556 * dy, 0.0000436624404335156298 * sm],
    [15.3796971148509165, -25.9193146099879641, 0.179258772950371181, 0.00268067772490389322 * dy, 0.00162824170038242295 * dy, -0.0000951592254519715870 * dy, 0.0000515138902046611451 * sm],
]
b[0][3] = -sum(row[3] * row[6] for row in b) / sm
b[0][4] = -sum(row[4] * row[6] for row in b) / sm
b[0][5] = -sum(row[5] * row[6] for row in b) / sm
def energy():
    e = 0.0
    for i in range(5):
        bi = b[i]
        e += 0.5 * bi[6] * (bi[3]*bi[3] + bi[4]*bi[4] + bi[5]*bi[5])
        for j in range(i + 1, 5):
            bj = b[j]
            dx, dy_, dz = bi[0]-bj[0], bi[1]-bj[1], bi[2]-bj[2]
            e -= (bi[6] * bj[6]) / math.sqrt(dx*dx + dy_*dy_ + dz*dz)
    return e
e0 = energy()
dt = 0.01
sqrt = math.sqrt
for _ in range(n):
    for i in range(5):
        bi = b[i]
        for j in range(i + 1, 5):
            bj = b[j]
            dx, dy_, dz = bi[0]-bj[0], bi[1]-bj[1], bi[2]-bj[2]
            d2 = dx*dx + dy_*dy_ + dz*dz
            mag = dt / (d2 * sqrt(d2))
            mi, mj = bj[6] * mag, bi[6] * mag
            bi[3] -= dx * mi; bi[4] -= dy_ * mi; bi[5] -= dz * mi
            bj[3] += dx * mj; bj[4] += dy_ * mj; bj[5] += dz * mj
    for bi in b:
        bi[0] += dt * bi[3]; bi[1] += dt * bi[4]; bi[2] += dt * bi[5]
e1 = energy()
print(int(round(e0 * 1e9)), int(round(e1 * 1e9)))
