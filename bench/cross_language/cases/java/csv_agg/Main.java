import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;

public final class Main {
    public static void main(String[] args) throws Exception {
        if (args.length < 1) System.exit(2);
        byte[] data = Files.readAllBytes(Path.of(args[0]));
        int n = data.length, i = 0;
        while (i < n && data[i] != '\n') i++;
        if (i < n && data[i] == '\n') i++;
        long accepted = 0, na = 0, eu = 0, apac = 0, latam = 0;
        String[] fields = new String[5];
        while (i < n) {
            int fidx = 0;
            while (i < n && fidx < 5) {
                if (data[i] == '"') {
                    i++;
                    int s = i;
                    while (i < n) {
                        if (data[i] == '"') {
                            if (i + 1 < n && data[i + 1] == '"') i += 2;
                            else break;
                        } else i++;
                    }
                    fields[fidx++] = new String(data, s, i - s, StandardCharsets.US_ASCII);
                    if (i < n && data[i] == '"') i++;
                    while (i < n && data[i] != ',' && data[i] != '\n' && data[i] != '\r') i++;
                } else {
                    int s = i;
                    while (i < n && data[i] != ',' && data[i] != '\n' && data[i] != '\r') i++;
                    fields[fidx++] = new String(data, s, i - s, StandardCharsets.US_ASCII);
                }
                if (i < n && data[i] == ',') { i++; continue; }
                if (i < n && data[i] == '\r') i++;
                if (i < n && data[i] == '\n') i++;
                break;
            }
            if (fidx == 5 && "true".equals(fields[4])) {
                long id = Long.parseLong(fields[0]);
                if (id > 0) {
                    long u = Long.parseLong(fields[3]);
                    accepted++;
                    switch (fields[1]) {
                        case "NA": na += u; break;
                        case "EU": eu += u; break;
                        case "APAC": apac += u; break;
                        case "LATAM": latam += u; break;
                    }
                }
            }
        }
        System.out.println(accepted + " " + na + " " + eu + " " + apac + " " + latam);
    }
}
