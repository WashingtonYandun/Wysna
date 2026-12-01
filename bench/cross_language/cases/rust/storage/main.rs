struct SNode { children: Vec<SNode> }

fn build_tree(depth: i32, seed: &mut u32) -> SNode {
    *seed = (*seed * 1309 + 13849) & 65535;
    if depth <= 0 { return SNode { children: Vec::new() }; }
    let mut kids = Vec::with_capacity(4);
    for _ in 0..4 { kids.push(build_tree(depth - 1, seed)); }
    SNode { children: kids }
}

fn count_tree(n: &SNode) -> i64 {
    let mut total = 1;
    for c in &n.children { total += count_tree(c); }
    total
}

fn main() {
    let mut args = std::env::args().skip(1);
    let depth: i32 = args.next().and_then(|s| s.parse().ok()).unwrap_or(7);
    let rounds: i32 = args.next().and_then(|s| s.parse().ok()).unwrap_or(5);
    let mut seed: u32 = 74755;
    let mut total: i64 = 0;
    for _ in 0..rounds { total += count_tree(&build_tree(depth, &mut seed)); }
    println!("{total}");
}
