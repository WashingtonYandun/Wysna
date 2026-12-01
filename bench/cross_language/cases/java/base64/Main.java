import java.nio.charset.StandardCharsets;
import java.util.Base64;

public final class Main {
    public static void main(String[] args) {
        byte[] src = new byte[16384];
        for (int i = 0; i < 16384; i++) src[i] = (byte)((i * 73 + 19) % 256);
        Base64.Encoder enc = Base64.getEncoder();
        Base64.Decoder dec = Base64.getDecoder();
        long totalEnc = 0, totalSum = 0;
        for (int r = 0; r < 40; r++) {
            String s = enc.encodeToString(src);
            totalEnc += s.length();
            byte[] d = dec.decode(s.getBytes(StandardCharsets.US_ASCII));
            for (byte b : d) totalSum += (b & 0xFF);
        }
        System.out.println(totalEnc + " " + totalSum);
    }
}
