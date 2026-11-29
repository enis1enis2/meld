using System;
using System.Collections.Generic;
using System.Diagnostics;
using System.IO;
using System.Text;

public class Worker {
    // Minimal Meld wire codec; imported wire is stored verbatim.
    static Dictionary<string, object> Obj() { return new Dictionary<string, object>(); }

    static string Quote(string s) {
        var b = new StringBuilder("\"");
        foreach (char c in s) {
            if (c == '"') b.Append("\\\"");
            else if (c == '\\') b.Append("\\\\");
            else if (c == '\n') b.Append("\\n");
            else if (c == '\r') b.Append("\\r");
            else if (c == '\t') b.Append("\\t");
            else if (c < 0x20) b.Append("\\u" + ((int)c).ToString("x4"));
            else b.Append(c);
        }
        return b.Append('"').ToString();
    }

    static string Stringify(object value) {
        if (value == null) return "null";
        if (value is bool) return (bool)value ? "true" : "false";
        if (value is double) return ((double)value).ToString(System.Globalization.CultureInfo.InvariantCulture);
        if (value is int) return ((int)value).ToString();
        if (value is string) return Quote((string)value);
        var map = value as Dictionary<string, object>;
        if (map != null) {
            var parts = new List<string>();
            foreach (var entry in map) parts.Add(Quote(entry.Key) + ":" + Stringify(entry.Value));
            return "{" + string.Join(",", parts.ToArray()) + "}";
        }
        var list = value as List<object>;
        if (list != null) {
            var parts = new List<string>();
            foreach (var item in list) parts.Add(Stringify(item));
            return "[" + string.Join(",", parts.ToArray()) + "]";
        }
        return Quote(value.ToString());
    }

    static object Parse(string text) { return new Parser(text).Value(); }

    class Parser {
        readonly string s; int pos;
        public Parser(string s) { this.s = s; }
        void Ws() { while (pos < s.Length && char.IsWhiteSpace(s[pos])) pos++; }
        char Peek() { Ws(); return pos < s.Length ? s[pos] : '\0'; }
        char Take() { return s[pos++]; }
        void Expect(string word) {
            if (pos + word.Length > s.Length || s.Substring(pos, word.Length) != word)
                throw new Exception("invalid JSON token");
            pos += word.Length;
        }
        public object Value() {
            char c = Peek();
            if (c == '{') return Map();
            if (c == '[') return Array();
            if (c == '"') return Str();
            if (c == 't') { Expect("true"); return true; }
            if (c == 'f') { Expect("false"); return false; }
            if (c == 'n') { Expect("null"); return null; }
            return Number();
        }
        Dictionary<string, object> Map() {
            var map = Obj(); Take();
            if (Peek() == '}') { Take(); return map; }
            while (true) {
                string key = Str();
                if (Peek() != ':') throw new Exception("expected ':'");
                Take(); map[key] = Value();
                char c = Peek();
                if (c == ',') { Take(); continue; }
                if (c == '}') { Take(); return map; }
                throw new Exception("expected '}'");
            }
        }
        List<object> Array() {
            var list = new List<object>(); Take();
            if (Peek() == ']') { Take(); return list; }
            while (true) {
                list.Add(Value());
                char c = Peek();
                if (c == ',') { Take(); continue; }
                if (c == ']') { Take(); return list; }
                throw new Exception("expected ']'");
            }
        }
        string Str() {
            if (Peek() != '"') throw new Exception("expected string");
            Take(); var b = new StringBuilder();
            while (pos < s.Length) {
                char c = Take();
                if (c == '"') return b.ToString();
                if (c != '\\') { b.Append(c); continue; }
                char e = Take();
                if (e == 'u') { b.Append((char)int.Parse(s.Substring(pos, 4), System.Globalization.NumberStyles.HexNumber)); pos += 4; }
                else if (e == 'n') b.Append('\n');
                else if (e == 'r') b.Append('\r');
                else if (e == 't') b.Append('\t');
                else if (e == 'b') b.Append('\b');
                else if (e == 'f') b.Append('\f');
                else b.Append(e);
            }
            throw new Exception("unterminated string");
        }
        object Number() {
            int start = pos;
            while (pos < s.Length && "-+.eE0123456789".IndexOf(s[pos]) >= 0) pos++;
            return double.Parse(s.Substring(start, pos - start), System.Globalization.CultureInfo.InvariantCulture);
        }
    }

    class WorkerError : Exception {
        public string Code;
        public WorkerError(string code, string message) : base(message) { Code = code; }
    }

    static readonly Dictionary<string, object> Namespace = Obj();
    static Worker() { var seven = Obj(); seven["$int"] = "7"; Namespace["produce"] = seven; }

    static string ScratchBase() { return Directory.Exists("/mnt/data") ? "/mnt/data" : Path.GetTempPath(); }

    static string RunExternal(string file, string arguments, string input = null) {
        var psi = new ProcessStartInfo(file, arguments) {
            RedirectStandardOutput = true, RedirectStandardError = true, UseShellExecute = false
        };
        using (var proc = Process.Start(psi)) {
            string stderr = proc.StandardError.ReadToEnd();
            string stdout = proc.StandardOutput.ReadToEnd();
            proc.WaitForExit();
            if (proc.ExitCode != 0) throw new WorkerError("RuntimeError", string.IsNullOrWhiteSpace(stderr) ? stdout.Trim() : stderr.Trim());
            return stdout;
        }
    }

    static List<object> Lines(string text) {
        var result = new List<object>();
        foreach (var line in text.Split(new[] { '\r', '\n' }, StringSplitOptions.RemoveEmptyEntries)) result.Add(line);
        return result;
    }

    static object Dispatch(string method, Dictionary<string, object> p) {
        if (method == "initialize") {
            if (!Equals(p.ContainsKey("protocol") ? p["protocol"] : null, "meld-t2/1")) throw new WorkerError("E_PROTOCOL", "bad protocol");
            var reply = Obj(); reply["protocol"] = "meld-t2/1"; reply["level"] = "L2";
            reply["caps"] = new List<object> { "values", "stdout", "eval" }; return reply;
        }
        if (method == "execute" || method == "eval") {
            string dir = Path.Combine(ScratchBase(), "meld-csharp-" + Guid.NewGuid().ToString("N"));
            Directory.CreateDirectory(dir);
            try {
                string source;
                if (method == "execute") {
                    source = "public class Region { public static void Main() {\n" + Convert.ToString(p.ContainsKey("code") ? p["code"] : "") + "\n} }\n";
                } else {
                    source = "public class Region { static string Esc(string s){return s.Replace(\"\\\\\",\"\\\\\\\\\").Replace(\"\\\"\",\"\\\\\\\"\");}"
                        + " public static void Main() { object v = (" + Convert.ToString(p.ContainsKey("code") ? p["code"] : "null") + ");"
                        + " if (v is int || v is long) System.Console.Write(\"{\\\"$int\\\":\\\"\" + v + \"\\\"}\");"
                        + " else if (v is string) System.Console.Write(\"\\\"\" + Esc((string)v) + \"\\\"\");"
                        + " else System.Console.Write(v); } }\n";
                }
                string cs = Path.Combine(dir, "Region.cs");
                File.WriteAllText(cs, source);
                string exe = Path.Combine(dir, "Region.exe");
                RunExternal("mcs", "-out:" + Quote(exe) + " " + Quote(cs));
                string output = RunExternal("mono", Quote(exe));
                var reply = Obj();
                if (method == "execute") { reply["stdout"] = Lines(output); reply["exports"] = new List<object>(); }
                else reply["value"] = Parse(output.Trim());
                return reply;
            } finally { try { Directory.Delete(dir, true); } catch { } }
        }
        if (method == "import") {
            Namespace[Convert.ToString(p["name"])] = p["value"];
            var reply = Obj(); reply["ok"] = true; return reply;
        }
        if (method == "fetch") {
            string name = Convert.ToString(p["name"]);
            if (!Namespace.ContainsKey(name)) throw new WorkerError("UnknownBinding", "no binding named " + name);
            var reply = Obj(); reply["value"] = Namespace[name]; return reply;
        }
        if (method == "call" || method == "drop" || method == "shutdown") {
            var reply = Obj();
            if (method == "call") {
                object target = p.ContainsKey("fn") ? p["fn"] : null;
                var map = target as Dictionary<string, object>;
                string name = map != null && map.ContainsKey("$fn") ? Convert.ToString(map["$fn"]) : Convert.ToString(target);
                if (!Namespace.ContainsKey(name)) throw new WorkerError("TypeMismatch", name + " is not callable");
                reply["value"] = Namespace[name];
            } else reply["ok"] = true;
            return reply;
        }
        throw new WorkerError("E_PROTOCOL", "unknown method " + method);
    }

    public static void Main(string[] args) {
        string line;
        while ((line = Console.ReadLine()) != null) {
            if (line.Trim().Length == 0) continue;
            object id = 0;
            try {
                var request = (Dictionary<string, object>)Parse(line);
                id = request.ContainsKey("id") ? request["id"] : 0;
                var p = request.ContainsKey("params") ? request["params"] as Dictionary<string, object> : null;
                if (p == null) p = Obj();
                var reply = Obj(); reply["id"] = id; reply["result"] = Dispatch(Convert.ToString(request.ContainsKey("method") ? request["method"] : ""), p);
                Console.WriteLine(Stringify(reply));
            } catch (WorkerError e) {
                var reply = Obj(); reply["id"] = id;
                var error = Obj(); error["code"] = e.Code; error["message"] = e.Message;
                reply["error"] = error; Console.WriteLine(Stringify(reply));
            } catch (Exception e) {
                var reply = Obj(); reply["id"] = id;
                var error = Obj(); error["code"] = "InternalError"; error["message"] = e.Message;
                reply["error"] = error; Console.WriteLine(Stringify(reply));
            }
            Console.Out.Flush();
        }
    }
}
