fn main() {
    let path = std::env::args().nth(1).unwrap_or_else(|| std::process::exit(2));
    let data = std::fs::read(&path).unwrap_or_else(|_| std::process::exit(2));
    let n = data.len();
    let mut i = 0usize;
    while i < n && data[i] != b'\n' { i += 1; }
    if i < n && data[i] == b'\n' { i += 1; }
    let (mut accepted, mut na, mut eu, mut apac, mut latam) = (0i64, 0i64, 0i64, 0i64, 0i64);
    let mut fields: Vec<&[u8]> = Vec::with_capacity(5);
    while i < n {
        fields.clear();
        while i < n && fields.len() < 5 {
            if data[i] == b'"' {
                i += 1;
                let s = i;
                while i < n {
                    if data[i] == b'"' {
                        if i + 1 < n && data[i + 1] == b'"' { i += 2; }
                        else { break; }
                    } else { i += 1; }
                }
                fields.push(&data[s..i]);
                if i < n && data[i] == b'"' { i += 1; }
                while i < n && data[i] != b',' && data[i] != b'\n' && data[i] != b'\r' { i += 1; }
            } else {
                let s = i;
                while i < n && data[i] != b',' && data[i] != b'\n' && data[i] != b'\r' { i += 1; }
                fields.push(&data[s..i]);
            }
            if i < n && data[i] == b',' { i += 1; continue; }
            if i < n && data[i] == b'\r' { i += 1; }
            if i < n && data[i] == b'\n' { i += 1; }
            break;
        }
        if fields.len() == 5 && fields[4] == b"true" {
            let id: i64 = std::str::from_utf8(fields[0]).unwrap_or("-1").parse().unwrap_or(-1);
            if id > 0 {
                let units: i64 = std::str::from_utf8(fields[3]).unwrap_or("0").parse().unwrap_or(0);
                accepted += 1;
                match fields[1] {
                    b"NA" => na += units,
                    b"EU" => eu += units,
                    b"APAC" => apac += units,
                    b"LATAM" => latam += units,
                    _ => {}
                }
            }
        }
    }
    println!("{accepted} {na} {eu} {apac} {latam}");
}
