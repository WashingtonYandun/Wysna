#[derive(Clone, Copy)]
struct Body { x: f64, y: f64, z: f64, vx: f64, vy: f64, vz: f64, mass: f64 }

fn energy(b: &[Body; 5]) -> f64 {
    let mut e = 0.0;
    for i in 0..5 {
        e += 0.5 * b[i].mass * (b[i].vx * b[i].vx + b[i].vy * b[i].vy + b[i].vz * b[i].vz);
        for j in (i + 1)..5 {
            let dx = b[i].x - b[j].x;
            let dy = b[i].y - b[j].y;
            let dz = b[i].z - b[j].z;
            e -= (b[i].mass * b[j].mass) / (dx * dx + dy * dy + dz * dz).sqrt();
        }
    }
    e
}

fn main() {
    let n: usize = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(500000);
    let pi = 3.141592653589793_f64;
    let sm = 4.0 * pi * pi;
    let dy = 365.24_f64;
    let mut b = [
        Body { x: 0.0, y: 0.0, z: 0.0, vx: 0.0, vy: 0.0, vz: 0.0, mass: sm },
        Body { x: 4.84143144246472090e+00, y: -1.16032004402742839e+00, z: -1.03622044471123109e-01, vx: 1.66007664274403694e-03 * dy, vy: 7.69901118419740425e-03 * dy, vz: -6.90460016972063023e-05 * dy, mass: 9.54791938424326609e-04 * sm },
        Body { x: 8.34336671824457987e+00, y: 4.12479856412430479e+00, z: -4.03523417114321381e-01, vx: -2.76742510726862411e-03 * dy, vy: 4.99852801234917238e-03 * dy, vz: 2.30417297573763929e-05 * dy, mass: 2.85885980666130812e-04 * sm },
        Body { x: 1.28943695621391310e+01, y: -1.51111514016986312e+01, z: -2.23307578892655734e-01, vx: 2.96460137564761618e-03 * dy, vy: 2.37847173959480950e-03 * dy, vz: -2.96589568540237556e-05 * dy, mass: 4.36624404335156298e-05 * sm },
        Body { x: 1.53796971148509165e+01, y: -2.59193146099879641e+01, z: 1.79258772950371181e-01, vx: 2.68067772490389322e-03 * dy, vy: 1.62824170038242295e-03 * dy, vz: -9.51592254519715870e-05 * dy, mass: 5.15138902046611451e-05 * sm },
    ];
    let (mut px, mut py, mut pz) = (0.0, 0.0, 0.0);
    for body in &b { px += body.vx * body.mass; py += body.vy * body.mass; pz += body.vz * body.mass; }
    b[0].vx = -px / sm; b[0].vy = -py / sm; b[0].vz = -pz / sm;
    let e0 = energy(&b);
    let dt = 0.01_f64;
    for _ in 0..n {
        for i in 0..5 {
            for j in (i + 1)..5 {
                let dx = b[i].x - b[j].x;
                let dy_ = b[i].y - b[j].y;
                let dz = b[i].z - b[j].z;
                let d2 = dx * dx + dy_ * dy_ + dz * dz;
                let mag = dt / (d2 * d2.sqrt());
                let mi = b[j].mass * mag;
                let mj = b[i].mass * mag;
                b[i].vx -= dx * mi; b[i].vy -= dy_ * mi; b[i].vz -= dz * mi;
                b[j].vx += dx * mj; b[j].vy += dy_ * mj; b[j].vz += dz * mj;
            }
        }
        for body in &mut b { body.x += dt * body.vx; body.y += dt * body.vy; body.z += dt * body.vz; }
    }
    let e1 = energy(&b);
    println!("{} {}", (e0 * 1e9).round() as i64, (e1 * 1e9).round() as i64);
}
