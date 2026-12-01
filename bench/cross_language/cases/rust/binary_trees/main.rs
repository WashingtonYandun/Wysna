struct Node { left: Option<Box<Node>>, right: Option<Box<Node>> }

fn make_tree(depth: i32) -> Box<Node> {
    if depth <= 0 { Box::new(Node { left: None, right: None }) }
    else { Box::new(Node { left: Some(make_tree(depth - 1)), right: Some(make_tree(depth - 1)) }) }
}

fn check_tree(n: &Node) -> i64 {
    match (&n.left, &n.right) {
        (Some(l), Some(r)) => 1 + check_tree(l) + check_tree(r),
        _ => 1,
    }
}

fn main() {
    let max_depth: i32 = std::env::args().nth(1).and_then(|s| s.parse().ok()).unwrap_or(14);
    let min_depth = 4;
    let long_lived = make_tree(max_depth);
    let mut total_check: i64 = 0;
    let mut depth = min_depth;
    while depth <= max_depth {
        let iterations = 1usize << (max_depth - depth + min_depth);
        for _ in 0..iterations { total_check += check_tree(&make_tree(depth)); }
        depth += 2;
    }
    println!("{} {total_check}", check_tree(&long_lived));
}
