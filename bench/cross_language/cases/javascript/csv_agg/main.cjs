const fs = require("fs");
if (process.argv.length < 3) process.exit(2);
const text = fs.readFileSync(process.argv[2], "utf8");
let i = 0, n = text.length;
while (i < n && text.charCodeAt(i) !== 10) i++;
if (i < n && text.charCodeAt(i) === 10) i++;
let accepted = 0, na = 0, eu = 0, apac = 0, latam = 0;
const fields = [];
while (i < n) {
  fields.length = 0;
  while (i < n && fields.length < 5) {
    if (text[i] === '"') {
      i++;
      let val = "";
      while (i < n) {
        if (text[i] === '"') {
          if (i + 1 < n && text[i + 1] === '"') { val += '"'; i += 2; }
          else { i++; break; }
        } else {
          const s = i;
          while (i < n && text[i] !== '"') i++;
          val += text.slice(s, i);
        }
      }
      fields.push(val);
      while (i < n && text[i] !== "," && text[i] !== "\n" && text[i] !== "\r") i++;
    } else {
      const s = i;
      while (i < n && text[i] !== "," && text[i] !== "\n" && text[i] !== "\r") i++;
      fields.push(text.slice(s, i));
    }
    if (i < n && text[i] === ",") { i++; continue; }
    if (i < n && text[i] === "\r") i++;
    if (i < n && text[i] === "\n") i++;
    break;
  }
  if (fields.length === 5 && fields[4] === "true") {
    const id = parseInt(fields[0], 10);
    if (id > 0) {
      const u = parseInt(fields[3], 10);
      accepted++;
      if (fields[1] === "NA") na += u;
      else if (fields[1] === "EU") eu += u;
      else if (fields[1] === "APAC") apac += u;
      else if (fields[1] === "LATAM") latam += u;
    }
  }
}
console.log(`${accepted} ${na} ${eu} ${apac} ${latam}`);
