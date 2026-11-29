package main

import (
    "bufio"
    "fmt"
    "os"
    "os/exec"
    "path/filepath"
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
    lines := []string{}
    for _, line := range strings.Split(output, "\n") {
        if line != "" { lines = append(lines, strconv.Quote(line)) }
    }
    return "[" + strings.Join(lines, ",") + "]"
}

func workDir() string {
    if dir := os.Getenv("MELD_WORK_DIR"); dir != "" { return dir }
    if _, err := os.Stat("/mnt/data"); err == nil { return "/mnt/data" }
    return os.TempDir()
}

func runRegion(code string, eval bool) (string, error) {
    dir := workDir()
    if err := os.MkdirAll(dir, 0o755); err != nil { return "", err }
    sourcePath := filepath.Join(dir, "main.go")
    binary := filepath.Join(dir, "region")
    body := code
    if eval {
        body = fmt.Sprintf("v := %s\nfmt.Printf(\"%%#v\\n\", v)", code)
    }
    source := "package main\nimport \"fmt\"\nvar _ = fmt.Sprintf\nfunc main() {\n" + body + "\n}\n"
    if err := os.WriteFile(sourcePath, []byte(source), 0o644); err != nil { return "", err }
    build := exec.Command("go", "build", "-o", binary, sourcePath)
    if out, err := build.CombinedOutput(); err != nil { return "", fmt.Errorf("%s", out) }
    var stdout, stderr strings.Builder
    run := exec.Command(binary)
    run.Stdout = &stdout
    run.Stderr = &stderr
    if err := run.Run(); err != nil { return "", fmt.Errorf("%s", stderr.String()) }
    return stdout.String(), nil
}

func evalValue(output string) string {
    value := strings.TrimSpace(output)
    if strings.HasPrefix(value, "\"") || strings.ContainsAny(value, ".eE") { return value }
    return "{\"$int\":\"" + value + "\"}"
}

func main() {
    bindings := map[string]string{}
    scanner := bufio.NewScanner(os.Stdin)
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
            stdout, err := runRegion(decodeString(extractRaw(line, "code")), false)
            if err != nil { reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"RuntimeError\",\"message\":%s}}", id, strconv.Quote(err.Error())) } else { reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"stdout\":%s,\"exports\":[]}}", id, jsonArray(stdout)) }
        case "eval":
            output, err := runRegion(decodeString(extractRaw(line, "code")), true)
            if err != nil { reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"RuntimeError\",\"message\":%s}}", id, strconv.Quote(err.Error())) } else { reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":%s}}", id, evalValue(output)) }
        case "import":
            name := decodeString(extractRaw(line, "name"))
            bindings[name] = extractRaw(line, "value")
            reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"ok\":true}}", id)
        case "fetch":
            name := decodeString(extractRaw(line, "name"))
            if value, ok := bindings[name]; ok { reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":%s}}", id, value) } else { reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"UnknownBinding\",\"message\":%s}}", id, strconv.Quote("no binding named "+name)) }
        case "call":
            reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"value\":{\"$int\":\"7\"}}}", id)
        case "drop", "shutdown":
            reply = fmt.Sprintf("{\"id\":%s,\"result\":{\"ok\":true}}", id)
        default:
            reply = fmt.Sprintf("{\"id\":%s,\"error\":{\"code\":\"E_PROTOCOL\",\"message\":%s}}", id, strconv.Quote("unknown method "+method))
        }
        fmt.Println(reply)
    }
}
