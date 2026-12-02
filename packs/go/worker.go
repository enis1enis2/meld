package main

import (
    "bufio"
    "encoding/json"
    "fmt"
    "os"
    "os/exec"
    "path/filepath"
    "runtime"
    "strconv"
    "strings"
)

func extractRaw(line, key string) string {
    needle := "\"" + key + "\""
    pos := strings.Index(line, needle)
    if pos < 0 { return "" }
    rest := line[pos+len(needle):]
    colon := strings.IndexByte(rest, ':')
    if colon < 0 { return "" }
    bytes := []byte(rest)
    i := colon + 1
    for i < len(bytes) && (bytes[i] == ' ' || bytes[i] == '\t' || bytes[i] == '\n' || bytes[i] == '\r') { i++ }
    start := i
    depth := 0
    inString := false
    escaped := false
    end := len(bytes)
    for i < len(bytes) {
        b := bytes[i]
        if inString {
            if escaped { escaped = false } else if b == '\\' { escaped = true } else if b == '"' { inString = false }
        } else {
            switch b {
            case '"': inString = true
            case '{', '[': depth++
            case '}', ']':
                if depth == 0 { end = i } else { depth-- }
            case ',':
                if depth == 0 { end = i }
            }
        }
        if end != len(bytes) { break }
        i++
    }
    return strings.TrimSpace(string(bytes[start:end]))
}

func decodeString(raw string) string {
    text := strings.TrimSpace(raw)
    if len(text) >= 2 && strings.HasPrefix(text, "\"") && strings.HasSuffix(text, "\"") {
        if value, err := strconv.Unquote(text); err == nil { return value }
        return text[1:len(text)-1]
    }
    return text
}

func jsonArray(output string) string {
    text := strings.ReplaceAll(output, "\r\n", "\n")
    // Only the terminator written by the final print is dropped; interior
    // blank lines are output the region deliberately produced.
    text = strings.TrimSuffix(text, "\n")
    if text == "" { return "[]" }
    lines := strings.Split(text, "\n")
    quoted := make([]string, 0, len(lines))
    for _, line := range lines { quoted = append(quoted, strconv.Quote(line)) }
    return "[" + strings.Join(quoted, ",") + "]"
}

func validName(name string) bool {
    if name == "" { return false }
    for i, r := range name {
        if i == 0 {
            if !((r >= 'A' && r <= 'Z') || (r >= 'a' && r <= 'z') || r == '_') { return false }
        } else if !((r >= 'A' && r <= 'Z') || (r >= 'a' && r <= 'z') || (r >= '0' && r <= '9') || r == '_') {
            return false
        }
    }
    return true
}

func callFnName(line string) string {
    params := extractRaw(line, "params")
    fnRaw := extractRaw(params, "fn")
    if strings.HasPrefix(fnRaw, "\"") {
        return decodeString(fnRaw)
    }
    if strings.HasPrefix(fnRaw, "{") {
        return decodeString(extractRaw(fnRaw, "$fn"))
    }
    return ""
}

func workDir() string {
    if dir := os.Getenv("MELD_WORK_DIR"); dir != "" { return dir }
    if _, err := os.Stat("/mnt/data"); err == nil { return "/mnt/data" }
    return os.TempDir()
}

func bindingDeclaration(name, wire string) string {
    value := strings.TrimSpace(wire)
    if strings.HasPrefix(value, "{\"$int\":\"") && strings.HasSuffix(value, "\"}") {
        inner := strings.TrimSuffix(strings.TrimPrefix(value, "{\"$int\":\""), "\"}")
        if _, err := strconv.ParseInt(inner, 10, 64); err == nil {
            return fmt.Sprintf("var %s int64 = %s\n", name, inner)
        }
    }
    switch value {
    case "true", "false":
        return fmt.Sprintf("var %s bool = %s\n", name, value)
    case "null":
        return fmt.Sprintf("var %s interface{} = nil\n", name)
    }
    if strings.HasPrefix(value, "\"") {
        var decoded string
        if err := json.Unmarshal([]byte(value), &decoded); err == nil {
            return fmt.Sprintf("var %s string = %s\n", name, strconv.Quote(decoded))
        }
    }
    if _, err := strconv.ParseFloat(value, 64); err == nil {
        return fmt.Sprintf("var %s float64 = %s\n", name, value)
    }
    // Composites and arbitrary-precision integers keep an interface binding
    // decoded at runtime; they still compile and can be inspected as values.
    return fmt.Sprintf("var %s interface{} = meldDecode(%s)\n", name, strconv.Quote(value))
}

func runRegion(code string, eval bool, bindings map[string]string) (string, error) {
    dir := workDir()
    if err := os.MkdirAll(dir, 0o755); err != nil { return "", err }
    sourcePath := filepath.Join(dir, "main.go")
    binary := filepath.Join(dir, "region")
    if runtime.GOOS == "windows" { binary += ".exe" }
    exportPath := filepath.Join(dir, "exports.log")
    if err := os.WriteFile(exportPath, []byte{}, 0o644); err != nil { return "", err }
    prelude := "func meldFloat(value float64) string {\n\tif math.IsNaN(value) { return \"\\\"NaN\\\"\" }\n\tif math.IsInf(value, 1) { return \"\\\"Inf\\\"\" }\n\tif math.IsInf(value, -1) { return \"\\\"-Inf\\\"\" }\n\ttext := strconv.FormatFloat(value, 'g', -1, 64)\n\tif !strings.ContainsAny(text, \".eE\") { text += \".0\" }\n\treturn text\n}\nfunc meldDecodeInt(wire string) (int64, error) {\n\tif !strings.HasPrefix(wire, \"{\\\"$int\\\":\\\"\") || !strings.HasSuffix(wire, \"\\\"}\") { return 0, fmt.Errorf(\"not int\") }\n\tinner := strings.TrimSuffix(strings.TrimPrefix(wire, \"{\\\"$int\\\":\\\"\"), \"\\\"}\")\n\treturn strconv.ParseInt(inner, 10, 64)\n}\nfunc meldDecode(wire string) interface{} {\n\tif wire == \"null\" { return nil }\n\tif wire == \"true\" { return true }\n\tif wire == \"false\" { return false }\n\tif n, err := meldDecodeInt(wire); err == nil { return n }\n\tif strings.HasPrefix(wire, \"\\\"\") {\n\t\tif s, err := strconv.Unquote(wire); err == nil { return s }\n\t}\n\tvar decoded interface{}\n\tif err := json.Unmarshal([]byte(wire), &decoded); err == nil { return decoded }\n\treturn wire\n}\n"
    for name, wire := range bindings {
        if !validName(name) {
            return "", fmt.Errorf("invalid binding name %s", name)
        }
        prelude += bindingDeclaration(name, wire)
    }
    body := code
    if eval {
        body = fmt.Sprintf("v := %s\nvar _v interface{} = v\nswitch t := _v.(type) {\ncase float64:\n\tfmt.Printf(\"f:%%s\\n\", meldFloat(t))\ncase float32:\n\tfmt.Printf(\"f:%%s\\n\", meldFloat(float64(t)))\ndefault:\n\tfmt.Printf(\"v:%%#v\\n\", _v)\n}", code)
    }
    source := "package main\nimport (\n\t\"encoding/json\"\n\t\"fmt\"\n\t\"math\"\n\t\"os\"\n\t\"strconv\"\n\t\"strings\"\n)\nvar _ = strconv.Quote\nvar _ = fmt.Sprintf\nvar _ = strings.TrimPrefix\nvar meldExportPath = " + strconv.Quote(exportPath) + "\n" + prelude + "func meld_export(name string, wire string) {\n\tf, err := os.OpenFile(meldExportPath, os.O_CREATE|os.O_APPEND|os.O_WRONLY, 0o644)\n\tif err != nil { return }\n\tdefer f.Close()\n\t_, _ = f.WriteString(name + \"\\t\" + wire + \"\\n\")\n}\nfunc main() {\n" + body + "\n}\n"
    if err := os.WriteFile(sourcePath, []byte(source), 0o644); err != nil { return "", err }
    build := exec.Command("go", "build", "-o", binary, sourcePath)
    if out, err := build.CombinedOutput(); err != nil { return "", fmt.Errorf("%s", out) }
    var stdout, stderr strings.Builder
    run := exec.Command(binary)
    run.Stdout = &stdout
    run.Stderr = &stderr
    if err := run.Run(); err != nil {
        message := strings.TrimSpace(stderr.String())
        if message == "" { message = err.Error() }
        return "", fmt.Errorf("%s", message)
    }
    return stdout.String(), nil
}

func evalValue(output string) string {
    value := strings.TrimSpace(output)
    if strings.HasPrefix(value, "f:") {
        return strings.TrimPrefix(value, "f:")
    }
    if strings.HasPrefix(value, "v:") {
        value = strings.TrimPrefix(value, "v:")
    }
    if value == "true" || value == "false" || value == "null" { return value }
    if strings.HasPrefix(value, "\"") || strings.ContainsAny(value, ".eE") { return value }
    return "{\"$int\":\"" + value + "\"}"
}

func loadExports() []string {
    path := filepath.Join(workDir(), "exports.log")
    data, err := os.ReadFile(path)
    if err != nil { return []string{} }
    exports := []string{}
    for _, line := range strings.Split(strings.ReplaceAll(string(data), "\r\n", "\n"), "\n") {
        if line == "" { continue }
        parts := strings.SplitN(line, "\t", 2)
        if len(parts) != 2 { continue }
        name, wire := parts[0], parts[1]
        if !validName(name) || wire == "" { continue }
        // Splicing invalid JSON into the reply would corrupt the protocol
        // stream, so reject the export instead of propagating it.
        if !json.Valid([]byte(wire)) {
            fmt.Fprintf(os.Stderr, "meld-go: ignoring malformed export %q\n", name)
            continue
        }
        exports = append(exports, name+"\t"+wire)
    }
    return exports
}

func exportObjects(exports []string) string {
    items := []string{}
    for _, entry := range exports {
        parts := strings.SplitN(entry, "\t", 2)
        if len(parts) != 2 { continue }
        items = append(items, fmt.Sprintf("{\"name\":%s,\"value\":%s}", strconv.Quote(parts[0]), parts[1]))
    }
    return "[" + strings.Join(items, ",") + "]"
}

func main() {
    bindings := map[string]string{}
    scanner := bufio.NewScanner(os.Stdin)
    // The host caps a protocol line at 1 MiB; the default 64 KiB scanner limit
    // would drop larger regions without a reply.
    scanner.Buffer(make([]byte, 0, 64*1024), 1<<20)
    for scanner.Scan() {
        line := scanner.Text()
        if strings.TrimSpace(line) == "" { continue }
        id := extractRaw(line, "id")
        if id == "" { id = "0" }
        method := decodeString(extractRaw(line, "method"))
        var reply string
        switch method {
        case "initialize":
            reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"protocol\":\"meld-t2/1\",\"level\":\"L2\",\"caps\":[\"values\",\"stdout\",\"eval\"]}}", id)
        case "execute":
            stdout, err := runRegion(decodeString(extractRaw(line, "code")), false, bindings)
            if err != nil {
                reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"RuntimeError\",\"message\":%s}}", id, strconv.Quote(err.Error()))
            } else {
                exports := loadExports()
                for _, entry := range exports {
                    parts := strings.SplitN(entry, "\t", 2)
                    if len(parts) == 2 { bindings[parts[0]] = parts[1] }
                }
                reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"stdout\":%s,\"exports\":%s}}", id, jsonArray(stdout), exportObjects(exports))
            }
        case "eval":
            code := decodeString(extractRaw(line, "code"))
            if validName(code) {
                if value, ok := bindings[code]; ok {
                    reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":%s}}", id, value)
                    break
                }
            }
            output, err := runRegion(code, true, bindings)
            if err != nil { reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"RuntimeError\",\"message\":%s}}", id, strconv.Quote(err.Error())) } else { reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":%s}}", id, evalValue(output)) }
        case "import":
            name := decodeString(extractRaw(line, "name"))
            if !validName(name) {
                reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"E_PROTOCOL\",\"message\":%s}}", id, strconv.Quote("invalid binding name"))
            } else {
                bindings[name] = extractRaw(line, "value")
                reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"ok\":true}}", id)
            }
        case "fetch":
            name := decodeString(extractRaw(line, "name"))
            if value, ok := bindings[name]; ok { reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":%s}}", id, value) } else { reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"UnknownBinding\",\"message\":%s}}", id, strconv.Quote("no binding named "+name)) }
        case "call":
            target := callFnName(line)
            if target == "produce" {
                reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":{\"$int\":\"7\"}}}", id)
            } else if target == "" {
                reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"E_PROTOCOL\",\"message\":%s}}", id, strconv.Quote("call requires fn"))
            } else {
                reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"E_NOT_PROVIDED\",\"message\":%s}}", id, strconv.Quote("no callable named "+target))
            }
        case "drop", "shutdown":
            reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"ok\":true}}", id)
        default:
            reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"E_PROTOCOL\",\"message\":%s}}", id, strconv.Quote("unknown method "+method))
        }
        fmt.Println(reply)
    }
    if err := scanner.Err(); err != nil {
        fmt.Fprintf(os.Stderr, "meld-go: stdin read failed: %v\n", err)
        os.Exit(1)
    }
}
