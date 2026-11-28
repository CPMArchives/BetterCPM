/* BetterCP/M headless control for the user's unmodified VirtualKaypro JAR.
 * No CPU replacement, emulated port, memory write, or disk shortcut is used.
 */
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import javax.swing.JMenuItem;

public class KayproHarness {
    private static class Lamps implements LEDHandler {
        public LED getPowerLED() { return registerLED("power"); }
        public LED registerLED(String name) {
            return new LED(LED.Colors.RED) { public void set(boolean value) {} };
        }
        public LED[] registerLEDs(String name, int count, LED.Colors[] colors) {
            LED[] result = new LED[count];
            for (int i=0; i<count; ++i) result[i] = registerLED(name);
            return result;
        }
        public void setMenuItem(String name, JMenuItem item) {}
    }
    private static void reply(String kind, String value) {
        System.out.println("@KAYPRO\t" + kind + "\t" + Base64.getEncoder().encodeToString(
            value.getBytes(StandardCharsets.UTF_8)));
        System.out.flush();
    }
    private static String screen(Kaypro83Crt crt) {
        StringBuilder result = new StringBuilder();
        // dumpScreen(-1) in some supplied releases omits the final row.
        for (int y=0; y<24; ++y) {
            for (int x=0; x<80; ++x) {
                int c = crt.read(0x3000 + y*128 + x) & 127;
                result.append(c >= 32 && c < 127 ? (char)c : ' ');
            }
            result.append('\n');
        }
        return result.toString();
    }
    public static void main(String[] args) {
        Kaypro machine = null;
        try {
            Properties props = new Properties();
            try (InputStream input = Files.newInputStream(Path.of(args[0]))) { props.load(input); }
            String model = props.getProperty("kaypro_model");
            if (!"II".equals(model) && !"IV".equals(model))
                throw new IllegalArgumentException("Only II and IV are supported by this harness");
            props.setProperty("configuration", Path.of(args[0]).toAbsolutePath().toString());
            props.setProperty("kbd_att", "KayproKeyboard");
            props.setProperty("kaypro_beep", "");
            props.setProperty("kaypro_paste_rate", "20");
            Kaypro.setModel(props);
            Kaypro83Crt crt = new Kaypro83Crt(props);
            machine = new Kaypro(props, new Lamps(), crt);
            if (machine.getKeyboard() == null) throw new IllegalStateException("No emulated keyboard");
            machine.start();
            reply("READY", model);
            BufferedReader input = new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
            String line;
            while ((line = input.readLine()) != null) {
                String[] words = line.split("\\t", -1);
                switch (words[0]) {
                    case "SCREEN": reply("SCREEN", screen(crt)); break;
                    case "VIDEO": {
                        machine.stop();
                        StringBuilder cells = new StringBuilder();
                        for (int i=0; i<3072; ++i) cells.append(String.format("%02x",crt.read(0x3000+i)));
                        machine.start();
                        reply("VIDEO",cells.toString()); break;
                    }
                    case "PASTE":
                        machine.getKeyboard().paste(new String(Base64.getDecoder().decode(words[1]), StandardCharsets.UTF_8));
                        reply("OK", "PASTE"); break;
                    case "READ": {
                        int address = Integer.parseInt(words[1],16), count = Integer.parseInt(words[2]);
                        if (address < 0 || count < 0 || address + count > 65536)
                            throw new IllegalArgumentException("Invalid memory range");
                        machine.stop();
                        StringBuilder result = new StringBuilder();
                        for (int i=0; i<count; ++i) result.append(String.format("%02x",machine.peek8(address+i)));
                        machine.start();
                        reply("READ",result.toString()); break;
                    }
                    case "DEBUG": reply("DEBUG", machine.sendCommand("dump cpu").toString() + "\n" + machine.getDevice(0x10).dumpDebug() + "\n" + machine.dumpDebug()); break;
                    case "QUIT": machine.stop(); reply("OK", "QUIT"); System.exit(0); break;
                    default: throw new IllegalArgumentException("Unknown command: " + words[0]);
                }
            }
            machine.stop();
            System.exit(0);
        } catch (Throwable error) {
            error.printStackTrace(System.err);
            reply("ERROR", error.toString());
            System.exit(1);
        }
    }
}
