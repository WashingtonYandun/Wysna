const n = process.argv.length > 2 ? parseInt(process.argv[2], 10) : 500000;
const pi = 3.141592653589793, sm = 4.0 * pi * pi, dy = 365.24;
const b = [
  { x: 0, y: 0, z: 0, vx: 0, vy: 0, vz: 0, mass: sm },
  { x: 4.84143144246472090, y: -1.16032004402742839, z: -0.103622044471123109, vx: 0.00166007664274403694 * dy, vy: 0.00769901118419740425 * dy, vz: -0.0000690460016972063023 * dy, mass: 0.000954791938424326609 * sm },
  { x: 8.34336671824457987, y: 4.12479856412430479, z: -0.403523417114321381, vx: -0.00276742510726862411 * dy, vy: 0.00499852801234917238 * dy, vz: 0.0000230417297573763929 * dy, mass: 0.000285885980666130812 * sm },
  { x: 12.8943695621391310, y: -15.1111514016986312, z: -0.223307578892655734, vx: 0.00296460137564761618 * dy, vy: 0.00237847173959480950 * dy, vz: -0.0000296589568540237556 * dy, mass: 0.0000436624404335156298 * sm },
  { x: 15.3796971148509165, y: -25.9193146099879641, z: 0.179258772950371181, vx: 0.00268067772490389322 * dy, vy: 0.00162824170038242295 * dy, vz: -0.0000951592254519715870 * dy, mass: 0.0000515138902046611451 * sm },
];
let px = 0, py = 0, pz = 0;
for (let i = 0; i < 5; i++) { px += b[i].vx * b[i].mass; py += b[i].vy * b[i].mass; pz += b[i].vz * b[i].mass; }
b[0].vx = -px / sm; b[0].vy = -py / sm; b[0].vz = -pz / sm;
function energy() {
  let e = 0;
  for (let i = 0; i < 5; i++) {
    const bi = b[i];
    e += 0.5 * bi.mass * (bi.vx * bi.vx + bi.vy * bi.vy + bi.vz * bi.vz);
    for (let j = i + 1; j < 5; j++) {
      const bj = b[j];
      const dx = bi.x - bj.x, dy_ = bi.y - bj.y, dz = bi.z - bj.z;
      e -= (bi.mass * bj.mass) / Math.sqrt(dx * dx + dy_ * dy_ + dz * dz);
    }
  }
  return e;
}
const e0 = energy(), dt = 0.01;
for (let step = 0; step < n; step++) {
  for (let i = 0; i < 5; i++) {
    const bi = b[i];
    for (let j = i + 1; j < 5; j++) {
      const bj = b[j];
      const dx = bi.x - bj.x, dy_ = bi.y - bj.y, dz = bi.z - bj.z;
      const d2 = dx * dx + dy_ * dy_ + dz * dz;
      const mag = dt / (d2 * Math.sqrt(d2));
      const mi = bj.mass * mag, mj = bi.mass * mag;
      bi.vx -= dx * mi; bi.vy -= dy_ * mi; bi.vz -= dz * mi;
      bj.vx += dx * mj; bj.vy += dy_ * mj; bj.vz += dz * mj;
    }
  }
  for (let i = 0; i < 5; i++) { b[i].x += dt * b[i].vx; b[i].y += dt * b[i].vy; b[i].z += dt * b[i].vz; }
}
const e1 = energy();
console.log(`${Math.round(e0 * 1e9)} ${Math.round(e1 * 1e9)}`);
