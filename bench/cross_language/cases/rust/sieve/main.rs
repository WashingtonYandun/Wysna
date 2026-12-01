fn main() {
    let limit = 100_000usize;
    let mut flags = vec![1u8; limit + 1];
    let mut count: i64 = 0;
    let mut sum_lo: i64 = 0;
    for _ in 0..20 {
        flags.fill(1);
        flags[0] = 0; flags[1] = 0;
        let mut p = 2usize;
        while p * p <= limit {
            if flags[p] == 1 {
                let mut m = p * p;
                while m <= limit { flags[m] = 0; m += p; }
            }
            p += 1;
        }
        count = 0; sum_lo = 0;
        for k in 2..=limit {
            if flags[k] == 1 { count += 1; sum_lo = (sum_lo + k as i64) % 1_000_000_007; }
        }
    }
    println!("{count} {sum_lo}");
}
