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

    static Object[] compileAndRun(String source, String className, boolean wantExports) throws Exception {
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
            Object exports = null;
            if (wantExports) {
                try {
                    exports = cls.getDeclaredField("EXPORTS").get(null);
                } catch (NoSuchFieldException ignored) {
                    exports = null;
                }
            }
            return new Object[] { captured.toString("UTF-8"), exports };
        } finally {
            Files.walk(dir).sorted(Comparator.reverseOrder()).forEach(p -> { try { Files.deleteIfExists(p); } catch (Exception ignored) {} });
        }
    }

    static List<String> stdout(String text) {
        // `split(-1)` keeps interior empty lines; only the terminator written
        // by the final print is removed.
        String[] parts = text.split("\\R", -1);
        int end = parts.length;
        if (end > 0 && parts[end - 1].isEmpty()) end--;
        List<String> lines = new ArrayList<String>();
        for (int i = 0; i < end; i++) lines.add(parts[i]);
        return lines;
    }

    static boolean validJavaName(String name) {
        if (name == null || name.isEmpty()) return false;
        if (!Character.isJavaIdentifierStart(name.charAt(0))) return false;
        for (int i = 1; i < name.length(); i++) {
            if (!Character.isJavaIdentifierPart(name.charAt(i))) return false;
        }
        return !java.util.Arrays.asList("abstract", "assert", "boolean", "break", "byte", "case", "catch",
                "char", "class", "const", "continue", "default", "do", "double", "else", "enum", "extends",
                "final", "finally", "float", "for", "goto", "if", "implements", "import", "instanceof", "int",
                "interface", "long", "native", "new", "package", "private", "protected", "public", "return",
                "short", "static", "strictfp", "super", "switch", "synchronized", "this", "throw", "throws",
                "transient", "try", "void", "volatile", "while", "true", "false", "null").contains(name);
    }

    @SuppressWarnings("unchecked")
    static String javaLiteral(Object wire) {
        if (wire == null) return "null";
        if (wire instanceof String) return J.quote((String) wire);
        if (wire instanceof Boolean) return wire.toString();
        if (wire instanceof Double) {
            double d = (Double) wire;
            if (Double.isNaN(d)) return "Double.NaN";
            if (d == Double.POSITIVE_INFINITY) return "Double.POSITIVE_INFINITY";
            if (d == Double.NEGATIVE_INFINITY) return "Double.NEGATIVE_INFINITY";
            return Double.toString(d);
        }
        if (wire instanceof Number) return wire.toString() + "L";
        if (wire instanceof Map) {
            Map<String, Object> map = (Map<String, Object>) wire;
            if (map.size() == 1) {
                Object tag = map.containsKey("$int") ? map.get("$int")
                        : map.containsKey("$map") ? map.get("$map") : null;
                if (tag != null && map.containsKey("$int")) {
                    try {
                        return Long.parseLong(String.valueOf(tag)) + "L";
                    } catch (NumberFormatException ignored) {
                        return "null";
                    }
                }
                if (map.containsKey("$map")) return javaLiteral(tag);
                if (map.containsKey("$bytes")) {
                    return "java.util.Base64.getDecoder().decode("
                            + J.quote(String.valueOf(map.get("$bytes"))) + ")";
                }
            }
            StringBuilder b = new StringBuilder("meldMap(");
            boolean first = true;
            for (Map.Entry<String, Object> e : map.entrySet()) {
                if (!first) b.append(", ");
                first = false;
                b.append(J.quote(e.getKey())).append(", ").append(javaLiteral(e.getValue()));
            }
            return b.append(')').toString();
        }
        if (wire instanceof List) {
            StringBuilder b = new StringBuilder("meldList(");
            List<Object> list = (List<Object>) wire;
            for (int i = 0; i < list.size(); i++) {
                if (i > 0) b.append(", ");
                b.append(javaLiteral(list.get(i)));
            }
            return b.append(')').toString();
        }
        return "null";
    }

    @SuppressWarnings("unchecked")
    static String javaType(Object wire) {
        if (wire instanceof String) return "String";
        if (wire instanceof Boolean) return "boolean";
        if (wire instanceof Double) return "double";
        if (wire instanceof Map) {
            Map<String, Object> map = (Map<String, Object>) wire;
            if (map.size() == 1 && map.containsKey("$int")) {
                try {
                    Long.parseLong(String.valueOf(map.get("$int")));
                    return "long";
                } catch (NumberFormatException ignored) {
                    return "Object";
                }
            }
            if (map.size() == 1 && map.containsKey("$bytes")) return "byte[]";
        }
        return "Object";
    }

    @SuppressWarnings("unchecked")
    static Object toWire(Object value) {
        if (value == null || value instanceof Boolean || value instanceof String || value instanceof Double) return value;
        if (value instanceof Float) return Double.valueOf(((Float) value).doubleValue());
        if (value instanceof Number) {
            Map<String, Object> tag = J.obj();
            tag.put("$int", String.valueOf(value));
            return tag;
        }
        if (value instanceof byte[]) {
            Map<String, Object> tag = J.obj();
            tag.put("$bytes", Base64.getEncoder().encodeToString((byte[]) value));
            return tag;
        }
        if (value instanceof Map) {
            Map<String, Object> out = J.obj();
            for (Map.Entry<Object, Object> e : ((Map<Object, Object>) value).entrySet()) {
                out.put(String.valueOf(e.getKey()), toWire(e.getValue()));
            }
            return out;
        }
        if (value instanceof List) {
            List<Object> out = new ArrayList<Object>();
            for (Object item : (List<Object>) value) out.add(toWire(item));
            return out;
        }
        return String.valueOf(value);
    }

    static String regionSource(Map<String, Object> params, boolean exports) {
        StringBuilder source = new StringBuilder();
        source.append("import java.util.*;\n");
        source.append("public class Region {\n");
        if (exports) {
            // The region writes produced values here; fetch() reads them back.
            source.append("    public static final java.util.Map<String, Object> EXPORTS = new java.util.LinkedHashMap<String, Object>();\n");
        }
        source.append("    public static void main(String[] args) throws Exception {\n");
        for (Map.Entry<String, Object> binding : NAMESPACE.entrySet()) {
            String name = binding.getKey();
            if (!validJavaName(name)) continue;
            Object value = binding.getValue();
            source.append("        ").append(javaType(value)).append(' ').append(name)
                    .append(" = ").append(javaLiteral(value)).append(";\n");
        }
        source.append(String.valueOf(params.get("code") == null ? "" : params.get("code")));
        source.append("\n    }\n}\n");
        return source.toString();
    }

    @SuppressWarnings("unchecked")
    static List<Object> exportsList(Object exports) {
        List<Object> out = new ArrayList<Object>();
        if (!(exports instanceof Map)) return out;
        for (Map.Entry<String, Object> entry : ((Map<String, Object>) exports).entrySet()) {
            Map<String, Object> item = J.obj();
            item.put("name", String.valueOf(entry.getKey()));
            item.put("value", toWire(entry.getValue()));
            out.add(item);
        }
        return out;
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
            String source = regionSource(params, true);
            Map<String, Object> reply = J.obj();
            Object[] run = compileAndRun(source, "Region", true);
            @SuppressWarnings("unchecked")
            Map<String, Object> produced = run[1] instanceof Map
                    ? (Map<String, Object>) run[1] : J.obj();
            for (Map.Entry<String, Object> entry : produced.entrySet()) {
                NAMESPACE.put(entry.getKey(), toWire(entry.getValue()));
            }
            reply.put("stdout", stdout((String) run[0]));
            reply.put("exports", exportsList(produced));
            return reply;
        }
        if (method.equals("eval")) {
            String source = "public class Region { static String esc(String s){return s.replace(\"\\\\\",\"\\\\\\\\\").replace(\"\\\"\",\"\\\\\\\"\");}"
                    + " static void emit(Object v) { if (v == null) System.out.print(\"null\");"
                    + " else if (v instanceof Boolean) System.out.print(v.toString());"
                    + " else if (v instanceof String) System.out.print(\"\\\"\" + esc((String)v) + \"\\\"\");"
                    + " else if (v instanceof Float || v instanceof Double) System.out.print(v.toString());"
                    + " else if (v instanceof Number) System.out.print(\"{\\\"$int\\\":\\\"\" + v + \"\\\"}\");"
                    + " else if (v instanceof byte[]) System.out.print(\"{\\\"$bytes\\\":\\\"\" + java.util.Base64.getEncoder().encodeToString((byte[])v) + \"\\\"}\");"
                    + " else System.out.print(esc(String.valueOf(v))); }"
                    + " public static void main(String[] args) throws Exception { Object v = ("
                    + String.valueOf(params.get("code") == null ? "null" : params.get("code"))
                    + "); emit(v); } }\n";
            Map<String, Object> reply = J.obj();
            String output = (String) compileAndRun(source, "Region", false)[0];
            reply.put("value", output.trim().isEmpty() ? null : J.parse(output));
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
