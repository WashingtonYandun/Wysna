const B64: &[u8; 64] = b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

fn encode(data: &[u8]) -> String {
    let mut out = String::with_capacity(((data.len() + 2) / 3) * 4);
    for chunk in data.chunks(3) {
        let a = chunk[0] as u32;
        let b = if chunk.len() > 1 { chunk[1] as u32 } else { 0 };
        let c = if chunk.len() > 2 { chunk[2] as u32 } else { 0 };
        let v = (a << 16) | (b << 8) | c;
        out.push(B64[((v >> 18) & 63) as usize] as char);
        out.push(B64[((v >> 12) & 63) as usize] as char);
        out.push(if chunk.len() > 1 { B64[((v >> 6) & 63) as usize] as char } else { '=' });
        out.push(if chunk.len() > 2 { B64[(v & 63) as usize] as char } else { '=' });
    }
    out
}

fn decode(enc: &[u8], tab: &[i32; 256]) -> Vec<u8> {
    let mut out = Vec::with_capacity((enc.len() / 4) * 3);
    for chunk in enc.chunks_exact(4) {
        let v0 = tab[chunk[0] as usize] as u32;
        let v1 = tab[chunk[1] as usize] as u32;
        let v2 = if chunk[2] == b'=' { 0 } else { tab[chunk[2] as usize] as u32 };
        let v3 = if chunk[3] == b'=' { 0 } else { tab[chunk[3] as usize] as u32 };
        let v = (v0 << 18) | (v1 << 12) | (v2 << 6) | v3;
        out.push(((v >> 16) & 255) as u8);
        if chunk[2] != b'=' { out.push(((v >> 8) & 255) as u8); }
        if chunk[3] != b'=' { out.push((v & 255) as u8); }
    }
    out
}

fn main() {
    let mut tab = [-1i32; 256];
    for (i, &b) in B64.iter().enumerate() { tab[b as usize] = i as i32; }
    let src: Vec<u8> = (0..16384).map(|i| ((i * 73 + 19) % 256) as u8).collect();
    let mut total_enc: usize = 0;
    let mut total_sum: i64 = 0;
    for _ in 0..40 {
        let e = encode(&src);
        total_enc += e.len();
        let d = decode(e.as_bytes(), &tab);
        for b in d { total_sum += b as i64; }
    }
    println!("{total_enc} {total_sum}");
}
