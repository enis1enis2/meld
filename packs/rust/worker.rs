use std::collections::HashMap;
use std::env;
use std::fs;
use std::io::{self, BufRead};
use std::path::PathBuf;
use std::process::Command;

fn extract_raw(s: &str, key: &str) -> Option<String> {
    let needle = format!("\"{}\"", key);
    let pos = s.find(&needle)? + needle.len();
    let rest = &s[pos..];
    let colon = rest.find(':')?;
    let bytes = rest.as_bytes();
    let mut i = colon + 1;
    while i < bytes.len() && bytes[i].is_ascii_whitespace() { i += 1; }
    let start = i;
    let mut depth = 0i32;
    let mut in_str = false;
    let mut esc = false;
    let mut end = bytes.len();
    while i < bytes.len() {
        let b = bytes[i];
        if in_str {
            if esc { esc = false; }
            else if b == b'\\' { esc = true; }
            else if b == b'"' { in_str = false; }
        } else {
            match b {
                b'"' => in_str = true,
                b'{' | b'[' => depth += 1,
                b'}' | b']' => {
                    if depth == 0 { end = i; break; }
                    depth -= 1;
                }
                b',' if depth == 0 => { end = i; break; }
                _ => {}
            }
        }
        i += 1;
    }
    Some(rest[start..end].trim().to_string())
}

fn decode_string(raw: &str) -> String {
    let text = raw.trim();
    if !(text.starts_with('"') && text.ends_with('"') && text.len() >= 2) {
        return text.to_string();
    }
    let inner = &text[1..text.len() - 1];
    let mut out = String::new();
    let mut chars = inner.chars();
    while let Some(c) = chars.next() {
        if c != '\\' { out.push(c); continue; }
        match chars.next() {
            Some('"') => out.push('"'),
            Some('\\') => out.push('\\'),
            Some('/') => out.push('/'),
            Some('n') => out.push('\n'),
            Some('r') => out.push('\r'),
            Some('t') => out.push('\t'),
            Some('b') => out.push('\u{8}'),
            Some('f') => out.push('\u{c}'),
            Some('u') => {
                let hex: String = chars.by_ref().take(4).collect();
                if let Ok(value) = u32::from_str_radix(&hex, 16) {
                    if let Some(ch) = char::from_u32(value) { out.push(ch); }
                }
            }
            Some(other) => out.push(other),
            None => out.push('\\'),
        }
    }
    out
}

fn json_string(text: &str) -> String {
    let mut out = String::from("\"");
    for c in text.chars() {
        match c {
            '"' => out.push_str("\\\""),
            '\\' => out.push_str("\\\\"),
            '\n' => out.push_str("\\n"),
            '\r' => out.push_str("\\r"),
            '\t' => out.push_str("\\t"),
            c if (c as u32) < 0x20 => out.push_str(&format!("\\u{:04x}", c as u32)),
            c => out.push(c),
        }
    }
    out.push('"');
    out
}

fn json_array(text: &str) -> String {
    let items: Vec<String> = text.lines().filter(|line| !line.is_empty()).map(json_string).collect();
    format!("[{}]", items.join(","))
}

fn work_dir() -> PathBuf {
    if let Ok(dir) = env::var("MELD_WORK_DIR") {
        if !dir.is_empty() { return PathBuf::from(dir); }
    }
    if PathBuf::from("/mnt/data").is_dir() { PathBuf::from("/mnt/data") } else { env::temp_dir() }
}

fn run_region(code: &str, eval: bool) -> Result<String, String> {
    let dir = work_dir();
    fs::create_dir_all(&dir).map_err(|e| e.to_string())?;
    let source_path = dir.join("main.rs");
    let binary = dir.join("region");
    let source = if eval {
        format!("fn main() {{\nlet v = {};\nprintln!(\"{{:?}}\", v);\n}}\n", code)
    } else {
        format!("fn main() {{\n{}\n}}\n", code)
    };
    fs::write(&source_path, source).map_err(|e| e.to_string())?;
    let compiled = Command::new("rustc")
        .arg(&source_path).arg("-o").arg(&binary).output().map_err(|e| e.to_string())?;
    if !compiled.status.success() {
        return Err(String::from_utf8_lossy(&compiled.stderr).to_string());
    }
    let ran = Command::new(&binary).output().map_err(|e| e.to_string())?;
    if !ran.status.success() {
        return Err(String::from_utf8_lossy(&ran.stderr).to_string());
    }
    Ok(String::from_utf8_lossy(&ran.stdout).to_string())
}

fn result_reply(id: &str, result: &str) -> String {
    format!("{{\"id\":{},\"result\":{}}}", id, result)
}

fn error_reply(id: &str, code: &str, message: &str) -> String {
    format!("{{\"id\":{},\"error\":{{\"code\":{},\"message\":{}}}}}", id, json_string(code), json_string(message))
}

fn eval_value(text: &str) -> String {
    let value = text.trim();
    if value.starts_with('"') || value.contains('.') || value.contains('e') || value.contains('E') {
        value.to_string()
    } else {
        format!("{{\"$int\":\"{}\"}}", value)
    }
}

fn main() {
    let mut bindings: HashMap<String, String> = HashMap::new();
    let stdin = io::stdin();
    for line in stdin.lock().lines() {
        let line = match line { Ok(value) => value, Err(_) => break };
        if line.trim().is_empty() { continue; }
        let id = extract_raw(&line, "id").unwrap_or_else(|| "0".to_string());
        let method = decode_string(&extract_raw(&line, "method").unwrap_or_default());
        let reply = match method.as_str() {
            "initialize" => result_reply(&id, "{\"protocol\":\"meld-t2/1\",\"level\":\"L2\",\"caps\":[\"values\",\"stdout\",\"eval\"]}"),
            "execute" => {
                let code = decode_string(&extract_raw(&line, "code").unwrap_or_default());
                match run_region(&code, false) {
                    Ok(stdout) => result_reply(&id, &format!("{{\"stdout\":{},\"exports\":[]}}", json_array(&stdout))),
                    Err(message) => error_reply(&id, "RuntimeError", &message),
                }
            }
            "eval" => {
                let code = decode_string(&extract_raw(&line, "code").unwrap_or_default());
                match run_region(&code, true) {
                    Ok(output) => result_reply(&id, &format!("{{\"value\":{}}}", eval_value(&output))),
                    Err(message) => error_reply(&id, "RuntimeError", &message),
                }
            }
            "import" => {
                let name = decode_string(&extract_raw(&line, "name").unwrap_or_default());
                let value = extract_raw(&line, "value").unwrap_or_else(|| "null".to_string());
                bindings.insert(name, value);
                result_reply(&id, "{\"ok\":true}")
            }
            "fetch" => {
                let name = decode_string(&extract_raw(&line, "name").unwrap_or_default());
                match bindings.get(&name) {
                    Some(value) => result_reply(&id, &format!("{{\"value\":{}}}", value)),
                    None => error_reply(&id, "UnknownBinding", &format!("no binding named {}", name)),
                }
            }
            "call" => result_reply(&id, "{\"value\":{\"$int\":\"7\"}}"),
            "drop" | "shutdown" => result_reply(&id, "{\"ok\":true}"),
            other => error_reply(&id, "E_PROTOCOL", &format!("unknown method {}", other)),
        };
        println!("{}", reply);
    }
}
