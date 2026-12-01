package main

import (
	"fmt"
	"math"
	"os"
	"strconv"
)

type body struct{ x, y, z, vx, vy, vz, mass float64 }

func energy(b *[5]body) float64 {
	e := 0.0
	for i := 0; i < 5; i++ {
		e += 0.5 * b[i].mass * (b[i].vx*b[i].vx + b[i].vy*b[i].vy + b[i].vz*b[i].vz)
		for j := i + 1; j < 5; j++ {
			dx, dy, dz := b[i].x-b[j].x, b[i].y-b[j].y, b[i].z-b[j].z
			e -= (b[i].mass * b[j].mass) / math.Sqrt(dx*dx+dy*dy+dz*dz)
		}
	}
	return e
}

func main() {
	n := 500000
	if len(os.Args) > 1 {
		if v, err := strconv.Atoi(os.Args[1]); err == nil { n = v }
	}
	const pi = 3.141592653589793
	sm := 4.0 * pi * pi
	dy := 365.24
	b := [5]body{
		{0, 0, 0, 0, 0, 0, sm},
		{4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01, 1.66007664274403694e-03 * dy, 7.69901118419740425e-03 * dy, -6.90460016972063023e-05 * dy, 9.54791938424326609e-04 * sm},
		{8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01, -2.76742510726862411e-03 * dy, 4.99852801234917238e-03 * dy, 2.30417297573763929e-05 * dy, 2.85885980666130812e-04 * sm},
		{1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01, 2.96460137564761618e-03 * dy, 2.37847173959480950e-03 * dy, -2.96589568540237556e-05 * dy, 4.36624404335156298e-05 * sm},
		{1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01, 2.68067772490389322e-03 * dy, 1.62824170038242295e-03 * dy, -9.51592254519715870e-05 * dy, 5.15138902046611451e-05 * sm},
	}
	var px, py, pz float64
	for i := 0; i < 5; i++ { px += b[i].vx * b[i].mass; py += b[i].vy * b[i].mass; pz += b[i].vz * b[i].mass }
	b[0].vx = -px / sm; b[0].vy = -py / sm; b[0].vz = -pz / sm
	e0 := energy(&b)
	dt := 0.01
	for step := 0; step < n; step++ {
		for i := 0; i < 5; i++ {
			for j := i + 1; j < 5; j++ {
				dx, dy_, dz := b[i].x-b[j].x, b[i].y-b[j].y, b[i].z-b[j].z
				d2 := dx*dx + dy_*dy_ + dz*dz
				mag := dt / (d2 * math.Sqrt(d2))
				mi, mj := b[j].mass*mag, b[i].mass*mag
				b[i].vx -= dx * mi; b[i].vy -= dy_ * mi; b[i].vz -= dz * mi
				b[j].vx += dx * mj; b[j].vy += dy_ * mj; b[j].vz += dz * mj
			}
		}
		for i := 0; i < 5; i++ { b[i].x += dt * b[i].vx; b[i].y += dt * b[i].vy; b[i].z += dt * b[i].vz }
	}
	e1 := energy(&b)
	fmt.Printf("%d %d\n", int64(math.Round(e0*1e9)), int64(math.Round(e1*1e9)))
}
