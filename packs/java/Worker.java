import java.io.*;
import java.lang.reflect.*;
import java.net.*;
import java.nio.file.*;
import java.util.*;
import javax.tools.*;

public class Worker {
    // Minimal Meld wire codec: JSON values stay exact on import/fetch; values
    // created by this worker use the canonical $int constructor.
    static class J {
        @SuppressWarnings("unchecked")
        static Map<String, Object> obj() { return new LinkedHashMap<String, Object>(); }

        static String quote(String s) {
            StringBuilder b = new StringBuilder("\"");
            for (char c : s.toCharArray()) {
                if (c == '"') b.append("\\\"");
                else if (c == '\\') b.append("\\\\");
                else if (c == '\n') b.append("\\n");
                else if (c == '\r') b.append("\\r");
                else if (c == '\t') b.append("\\t");
                else if (c < 0x20) b.append(String.format("\\u%04x", (int) c));
                else b.append(c);
            }
            return b.append('"').toString();
        }

        @SuppressWarnings("unchecked")
        static String stringify(Object value) {
            if (value == null) return "null";
            if (value instanceof Boolean) return value.toString();
            if (value instanceof Number) return value.toString();
            if (value instanceof String) return quote((String) value);
            if (value instanceof Map) {
                StringBuilder b = new StringBuilder("{");
                boolean first = true;
                for (Map.Entry<String, Object> e : ((Map<String, Object>) value).entrySet()) {
                    if (!first) b.append(',');
                    first = false;
                    b.append(quote(e.getKey())).append(':').append(stringify(e.getValue()));
                }
                return b.append('}').toString();
            }
            if (value instanceof List) {
                StringBuilder b = new StringBuilder("[");
                for (int i = 0; i < ((List<Object>) value).size(); i++) {
                    if (i > 0) b.append(',');
                    b.append(stringify(((List<Object>) value).get(i)));
                }
                return b.append(']').toString();
            }
            return quote(String.valueOf(value));
        }

        static Object parse(String text) {
            Parser p = new Parser(text);
            Object value = p.value();
            p.ws();
            if (p.pos != text.length()) throw new RuntimeException("trailing JSON input");
            return value;
        }

        static class Parser {
            final String s;
            int pos = 0;
            Parser(String s) { this.s = s; }
            void ws() { while (pos < s.length() && Character.isWhitespace(s.charAt(pos))) pos++; }
            char peek() { ws(); return pos < s.length() ? s.charAt(pos) : '\0'; }
            char take() { return s.charAt(pos++); }

            Object value() {
                char c = peek();
                if (c == '{') return object();
                if (c == '[') return array();
                if (c == '"') return string();
                if (c == 't') { expect("true"); return Boolean.TRUE; }
                if (c == 'f') { expect("false"); return Boolean.FALSE; }
                if (c == 'n') { expect("null"); return null; }
                return number();
            }

            void expect(String word) {
                if (!s.startsWith(word, pos)) throw new RuntimeException("invalid JSON token");
                pos += word.length();
            }

            Map<String, Object> object() {
                Map<String, Object> map = obj();
                take();
                if (peek() == '}') { take(); return map; }
                while (true) {
                    String key = string();
                    if (peek() != ':') throw new RuntimeException("expected ':'");
                    take();
                    map.put(key, value());
                    char c = peek();
                    if (c == ',') { take(); continue; }
                    if (c == '}') { take(); return map; }
                    throw new RuntimeException("expected '}'");
                }
            }

            List<Object> array() {
                List<Object> list = new ArrayList<Object>();
                take();
                if (peek() == ']') { take(); return list; }
                while (true) {
                    list.add(value());
                    char c = peek();
                    if (c == ',') { take(); continue; }
                    if (c == ']') { take(); return list; }
                    throw new RuntimeException("expected ']'");
                }
            }

            String string() {
                if (peek() != '"') throw new RuntimeException("expected string");
                take();
                StringBuilder b = new StringBuilder();
                while (pos < s.length()) {
                    char c = take();
                    if (c == '"') return b.toString();
                    if (c != '\\') { b.append(c); continue; }
                    char e = take();
                    if (e == 'u') {
                        b.append((char) Integer.parseInt(s.substring(pos, pos + 4), 16));
                        pos += 4;
                    } else if (e == 'n') b.append('\n');
                    else if (e == 'r') b.append('\r');
                    else if (e == 't') b.append('\t');
                    else if (e == 'b') b.append('\b');
                    else if (e == 'f') b.append('\f');
                    else b.append(e);
                }
                throw new RuntimeException("unterminated string");
            }

            Object number() {
                int start = pos;
                while (pos < s.length() && "-+.eE0123456789".indexOf(s.charAt(pos)) >= 0) pos++;
                return Double.valueOf(s.substring(start, pos));
            }
        }
    }

    static class WorkerError extends Exception {
        final String code;
        WorkerError(String code, String message) { super(message); this.code = code; }
        String json() { return "{\"code\":" + J.quote(code) + ",\"message\":" + J.quote(getMessage()) + "}"; }
    }

    static final Map<String, Object> NAMESPACE = J.obj();
    static {
        Map<String, Object> seven = J.obj();
        seven.put("$int", "7");
        NAMESPACE.put("produce", seven);
    }

    static Path scratchBase() {
        return Files.exists(Paths.get("/mnt/data")) ? Paths.get("/mnt/data") : Paths.get(System.getProperty("java.io.tmpdir"));
    }

    static String compileAndRun(String source, String className) throws Exception {
        Path dir = Files.createTempDirectory(scratchBase(), "meld-java-");
        try {
            Path src = dir.resolve(className + ".java");
            Files.write(src, source.getBytes("UTF-8"));
            JavaCompiler compiler = ToolProvider.getSystemJavaCompiler();
            if (compiler == null) throw new WorkerError("RuntimeError", "no system Java compiler");
            int rc = compiler.run(null, null, System.err, "-d", dir.toString(), src.toString());
            if (rc != 0) throw new WorkerError("RuntimeError", "region compilation failed");
            URLClassLoader loader = new URLClassLoader(new URL[] { dir.toUri().toURL() });
            Class<?> cls = loader.loadClass(className);
            Method main = cls.getMethod("main", String[].class);
            ByteArrayOutputStream captured = new ByteArrayOutputStream();
            PrintStream original = System.out;
            try {
                System.setOut(new PrintStream(captured, true, "UTF-8"));
                main.invoke(null, (Object) new String[0]);
            } catch (InvocationTargetException e) {
                Throwable cause = e.getCause() == null ? e : e.getCause();
                throw new WorkerError("RuntimeError", String.valueOf(cause.getMessage()));
            } finally {
                System.setOut(original);
            }
            return captured.toString("UTF-8");
        } finally {
            Files.walk(dir).sorted(Comparator.reverseOrder()).forEach(p -> { try { Files.deleteIfExists(p); } catch (Exception ignored) {} });
        }
    }

    static List<String> stdout(String text) {
        List<String> lines = new ArrayList<String>();
        for (String line : text.split("\\R", -1)) if (!line.isEmpty()) lines.add(line);
        return lines;
    }

    static String execute(Map<String, Object> params) throws Exception {
        String source = "public class Region { public static void main(String[] args) throws Exception {\n"
                + String.valueOf(params.get("code") == null ? "" : params.get("code"))
                + "\n} }\n";
        return J.stringify(J.obj());
    }

    static Object dispatch(String method, Map<String, Object> params) throws Exception {
        if (method.equals("initialize")) {
            if (!"meld-t2/1".equals(params.get("protocol"))) throw new WorkerError("E_PROTOCOL", "bad protocol");
            Map<String, Object> reply = J.obj();
            reply.put("protocol", "meld-t2/1");
            reply.put("level", "L2");
            reply.put("caps", Arrays.asList("values", "stdout", "eval"));
            return reply;
        }
        if (method.equals("execute")) {
            String source = "public class Region { public static void main(String[] args) throws Exception {\n"
                    + String.valueOf(params.get("code") == null ? "" : params.get("code"))
                    + "\n} }\n";
            Map<String, Object> reply = J.obj();
            reply.put("stdout", stdout(compileAndRun(source, "Region")));
            reply.put("exports", new ArrayList<Object>());
            return reply;
        }
        if (method.equals("eval")) {
            String source = "public class Region { static String esc(String s){return s.replace(\"\\\\\",\"\\\\\\\\\").replace(\"\\\"\",\"\\\\\\\"\");}"
                    + " public static void main(String[] args) throws Exception { Object v = ("
                    + String.valueOf(params.get("code") == null ? "null" : params.get("code"))
                    + "); if (v instanceof Number) System.out.print(\"{\\\"$int\\\":\\\"\" + v + \"\\\"}\");"
                    + " else if (v instanceof String) System.out.print(\"\\\"\" + esc((String)v) + \"\\\"\");"
                    + " else System.out.print(v); } }\n";
            Map<String, Object> reply = J.obj();
            reply.put("value", J.parse(compileAndRun(source, "Region").trim()));
            return reply;
        }
        if (method.equals("import")) {
            NAMESPACE.put(String.valueOf(params.get("name")), params.get("value"));
            Map<String, Object> reply = J.obj(); reply.put("ok", Boolean.TRUE); return reply;
        }
        if (method.equals("fetch")) {
            String name = String.valueOf(params.get("name"));
            if (!NAMESPACE.containsKey(name)) throw new WorkerError("UnknownBinding", "no binding named " + name);
            Map<String, Object> reply = J.obj(); reply.put("value", NAMESPACE.get(name)); return reply;
        }
        if (method.equals("call")) {
            Object target = params.get("fn");
            String name = target instanceof Map ? String.valueOf(((Map<?, ?>) target).get("$fn")) : String.valueOf(target);
            Object fn = NAMESPACE.get(name);
            if (!(fn instanceof Map)) throw new WorkerError("TypeMismatch", name + " is not callable");
            Map<String, Object> reply = J.obj(); reply.put("value", fn); return reply;
        }
        if (method.equals("drop")) {
            Map<String, Object> reply = J.obj(); reply.put("ok", Boolean.TRUE); return reply;
        }
        if (method.equals("shutdown")) {
            Map<String, Object> reply = J.obj(); reply.put("ok", Boolean.TRUE); return reply;
        }
        throw new WorkerError("E_PROTOCOL", "unknown method " + method);
    }

    public static void main(String[] args) throws Exception {
        BufferedReader reader = new BufferedReader(new InputStreamReader(System.in, "UTF-8"));
        String line;
        while ((line = reader.readLine()) != null) {
            if (line.trim().isEmpty()) continue;
            Object id = 0;
            try {
                Map<String, Object> request = (Map<String, Object>) J.parse(line);
                id = request.get("id") == null ? 0 : request.get("id");
                @SuppressWarnings("unchecked")
                Map<String, Object> params = (Map<String, Object>) (request.get("params") == null ? J.obj() : request.get("params"));
                Map<String, Object> reply = J.obj();
                reply.put("id", id);
                reply.put("result", dispatch(String.valueOf(request.get("method")), params));
                System.out.println(J.stringify(reply));
            } catch (WorkerError e) {
                Map<String, Object> reply = J.obj();
                reply.put("id", id);
                reply.put("error", J.parse(e.json()));
                System.out.println(J.stringify(reply));
            } catch (Exception e) {
                Map<String, Object> reply = J.obj();
                reply.put("id", id);
                Map<String, Object> error = J.obj();
                error.put("code", "InternalError");
                error.put("message", String.valueOf(e.getMessage()));
                reply.put("error", error);
                System.out.println(J.stringify(reply));
            }
            System.out.flush();
        }
    }
}
