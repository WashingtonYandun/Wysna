fn main() {
    let size: i64 = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(400);
    let inv = 1.0 / (size as f64);
    let mut inside: i64 = 0;
    let mut weighted: i64 = 0;
    for y in 0..size {
        let ci = 2.0 * (y as f64) * inv - 1.0;
        for x in 0..size {
            let cr = 2.0 * (x as f64) * inv - 1.5;
            let (mut zr, mut zi) = (0.0_f64, 0.0_f64);
            let mut escaped = false;
            for _ in 0..50 {
                let zr2 = zr * zr;
                let zi2 = zi * zi;
                if zr2 + zi2 > 4.0 { escaped = true; break; }
                zi = 2.0 * zr * zi + ci;
                zr = zr2 - zi2 + cr;
            }
            if !escaped {
                inside += 1;
                weighted = (weighted + y * size + x + 1) % 1_000_000_007;
            }
        }
    }
    println!("{inside} {weighted}");
}
