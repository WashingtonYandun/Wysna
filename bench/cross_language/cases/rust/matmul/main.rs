fn main() {
    let n: usize = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(128);
    let nn = n * n;
    let mut a = vec![0.0_f64; nn];
    let mut b = vec![0.0_f64; nn];
    let mut c = vec![0.0_f64; nn];
    for i in 0..n {
        for j in 0..n {
            a[i * n + j] = ((i * 31 + j * 17) % 100) as f64 / 100.0;
            b[i * n + j] = ((i * 13 + j * 29) % 100) as f64 / 100.0;
        }
    }
    for i in 0..n {
        let row = i * n;
        for k in 0..n {
            let aik = a[row + k];
            let krow = k * n;
            for j in 0..n { c[row + j] += aik * b[krow + j]; }
        }
    }
    let trace: f64 = (0..n).map(|i| c[i * n + i]).sum();
    let total: f64 = c.iter().sum();
    println!("{} {}", (trace * 1000.0).round() as i64, (total * 10.0).round() as i64);
}
