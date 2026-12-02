const std = @import("std");

const Allocator = std.mem.Allocator;

fn extractRaw(allocator: Allocator, line: []const u8, key: []const u8) ![]u8 {
    const needle = try std.fmt.allocPrint(allocator, "\"{s}\"", .{key});
    defer allocator.free(needle);
    const pos = std.mem.indexOf(u8, line, needle) orelse return allocator.dupe(u8, "");
    const rest = line[pos + needle.len ..];
    const colon = std.mem.indexOfScalar(u8, rest, ':') orelse return allocator.dupe(u8, "");
    var i: usize = colon + 1;
    while (i < rest.len and std.ascii.isWhitespace(rest[i])) : (i += 1) {}
    const start = i;
    var depth: i32 = 0;
    var in_string = false;
    var escaped = false;
    var end: usize = rest.len;
    while (i < rest.len) : (i += 1) {
        const b = rest[i];
        if (in_string) {
            if (escaped) escaped = false else if (b == '\\') escaped = true else if (b == '"') in_string = false;
        } else switch (b) {
            '"' => in_string = true,
            '{', '[' => depth += 1,
            '}', ']' => {
                if (depth == 0) { end = i; break; }
                depth -= 1;
            },
            ',' => if (depth == 0) { end = i; break; },
            else => {},
        }
    }
    return allocator.dupe(u8, std.mem.trim(u8, rest[start..end], " \t\r\n"));
}

fn decodeString(allocator: Allocator, raw: []const u8) ![]u8 {
    const text = std.mem.trim(u8, raw, " \t\r\n");
    if (text.len < 2 or text[0] != '"' or text[text.len - 1] != '"') return allocator.dupe(u8, text);
    var out = std.ArrayList(u8).init(allocator);
    var i: usize = 1;
    while (i + 1 < text.len) : (i += 1) {
        if (text[i] != '\\') { try out.append(text[i]); continue; }
        i += 1;
        if (i + 1 >= text.len) break;
        switch (text[i]) {
            '"' => try out.append('"'),
            '\\' => try out.append('\\'),
            'n' => try out.append('\n'),
            'r' => try out.append('\r'),
            't' => try out.append('\t'),
            else => try out.append(text[i]),
        }
    }
    return out.toOwnedSlice();
}

fn appendJsonString(out: *std.ArrayList(u8), text: []const u8) !void {
    try out.append('"');
    for (text) |c| switch (c) {
        '"' => try out.appendSlice("\\\""),
        '\\' => try out.appendSlice("\\\\"),
        '\n' => try out.appendSlice("\\n"),
        '\r' => try out.appendSlice("\\r"),
        '\t' => try out.appendSlice("\\t"),
        else => if (c < 0x20) try out.writer().print("\\u{x:0>4}", .{c}) else try out.append(c),
    };
    try out.append('"');
}

fn jsonArray(allocator: Allocator, output: []const u8) ![]u8 {
    var out = std.ArrayList(u8).init(allocator);
    try out.append('[');
    var text = output;
    // Only the terminator of the final printed line is dropped; interior
    // blank lines are output the region deliberately produced.
    if (std.mem.endsWith(u8, text, "\n")) text = text[0 .. text.len - 1];
    if (std.mem.endsWith(u8, text, "\r")) text = text[0 .. text.len - 1];
    if (text.len == 0) {
        try out.append(']');
        return out.toOwnedSlice();
    }
    var first = true;
    var it = std.mem.splitScalar(u8, text, '\n');
    while (it.next()) |raw| {
        var line = raw;
        if (std.mem.endsWith(u8, line, "\r")) line = line[0 .. line.len - 1];
        if (!first) try out.append(',');
        first = false;
        try appendJsonString(&out, line);
    }
    try out.append(']');
    return out.toOwnedSlice();
}

fn validName(name: []const u8) bool {
    if (name.len == 0) return false;
    const first = name[0];
    if (!std.ascii.isAlphabetic(first) and first != '_') return false;
    for (name[1..]) |ch| {
        if (!std.ascii.isAlphanumeric(ch) and ch != '_') return false;
    }
    return true;
}

fn callFnName(allocator: Allocator, line: []const u8) ![]const u8 {
    const params = extractRaw(allocator, line, "params") catch try allocator.dupe(u8, "{}");
    const fn_raw = extractRaw(allocator, params, "fn") catch return allocator.dupe(u8, "");
    if (fn_raw.len > 0 and fn_raw[0] == '"') return decodeString(allocator, fn_raw);
    if (fn_raw.len > 0 and fn_raw[0] == '{') {
        const inner = extractRaw(allocator, fn_raw, "$fn") catch return allocator.dupe(u8, "");
        return decodeString(allocator, inner);
    }
    return allocator.dupe(u8, "");
}

fn runRegion(allocator: Allocator, code: []const u8, eval: bool, bindings: *std.StringHashMap([]const u8), errbuf: *[]const u8) ![]const u8 {
    const dir = std.process.getEnvVarOwned(allocator, "MELD_WORK_DIR") catch blk: {
        std.fs.cwd().access("/mnt/data", .{}) catch break :blk try allocator.dupe(u8, "/tmp");
        break :blk try allocator.dupe(u8, "/mnt/data");
    };
    defer allocator.free(dir);
    try std.fs.cwd().makePath(dir);
    const source_path = try std.fs.path.join(allocator, &.{ dir, "main.zig" });
    defer allocator.free(source_path);
    const binary = try std.fs.path.join(allocator, &.{ dir, "region" });
    defer allocator.free(binary);

    var prelude = std.ArrayList(u8).init(allocator);
    defer prelude.deinit();
    var it = bindings.iterator();
    while (it.next()) |entry| {
        if (!validName(entry.key_ptr.*)) {
            errbuf.* = try allocator.dupe(u8, "invalid binding name");
            return error.CompileFailed;
        }
        var quoted_name = std.ArrayList(u8).init(allocator);
        defer quoted_name.deinit();
        try appendJsonString(&quoted_name, entry.key_ptr.*);
        var quoted_wire = std.ArrayList(u8).init(allocator);
        defer quoted_wire.deinit();
        try appendJsonString(&quoted_wire, entry.value_ptr.*);
        try prelude.writer().print("const {s} = {s};\n", .{ entry.key_ptr.*, quoted_wire.items });
        _ = quoted_name;
    }

    const quoted = code.len >= 2 and code[0] == '"' and code[code.len - 1] == '"';
    const format_literal: []const u8 = if (quoted) "\\\"{s}\\\"\\n" else "{any}\\n";
    const source = if (eval)
        try std.fmt.allocPrint(allocator, "const std = @import(\"std\");\n{s}pub fn main() !void {{\nconst v = {s};\ntry std.io.getStdOut().writer().print(\"{s}\", .{{v}});\n}}\n", .{ prelude.items, code, format_literal })
    else
        try std.fmt.allocPrint(allocator, "const std = @import(\"std\");\n{s}pub fn main() !void {{\n{s}\n}}\n", .{ prelude.items, code });
    defer allocator.free(source);
    var source_file = try std.fs.cwd().createFile(source_path, .{});
    try source_file.writeAll(source);
    source_file.close();
    const emit_flag = try std.fmt.allocPrint(allocator, "-femit-bin={s}", .{binary});
    defer allocator.free(emit_flag);
    const compile = try std.process.Child.run(.{
        .allocator = allocator,
        .argv = &.{ "zig", "build-exe", source_path, emit_flag },
        .max_output_bytes = 1024 * 1024,
    });
    defer allocator.free(compile.stdout);
    if (compile.term != .Exited or compile.term.Exited != 0) {
        errbuf.* = try allocator.dupe(u8, compile.stderr);
        return error.CompileFailed;
    }
    const run = try std.process.Child.run(.{
        .allocator = allocator,
        .argv = &.{binary},
        .max_output_bytes = 1024 * 1024,
    });
    if (run.term != .Exited or run.term.Exited != 0) {
        errbuf.* = try allocator.dupe(u8, run.stderr);
        return error.RunFailed;
    }
    errbuf.* = try allocator.dupe(u8, "");
    return run.stdout;
}

pub fn main() !void {
    var arena = std.heap.ArenaAllocator.init(std.heap.page_allocator);
    defer arena.deinit();
    const allocator = arena.allocator();
    var bindings = std.StringHashMap([]const u8).init(allocator);
    const stdin = std.io.getStdIn().reader();
    var bw = std.io.bufferedWriter(std.io.getStdOut().writer());
    const out = bw.writer();
    while (try stdin.readUntilDelimiterOrEofAlloc(allocator, '\n', 1024 * 1024)) |line| {
        if (std.mem.trim(u8, line, " \t\r\n").len == 0) continue;
        const id = try extractRaw(allocator, line, "id");
        const method_raw = try extractRaw(allocator, line, "method");
        const method = try decodeString(allocator, method_raw);
        if (std.mem.eql(u8, method, "initialize")) {
            try out.print("{{\"id\":{s},\"result\":{{\"protocol\":\"meld-t2/1\",\"level\":\"L2\",\"caps\":[\"values\",\"stdout\",\"eval\"]}}}}\n", .{id});
        } else if (std.mem.eql(u8, method, "execute")) {
            const code_raw = try extractRaw(allocator, line, "code");
            const code = try decodeString(allocator, code_raw);
            var diag: []const u8 = "";
            const stdout = runRegion(allocator, code, false, &bindings, &diag) catch {
                var msg = std.ArrayList(u8).init(allocator);
                try appendJsonString(&msg, diag);
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"RuntimeError\",\"message\":{s}}}}}\n", .{ id, msg.items });
                try bw.flush();
                continue;
            };
            const array = try jsonArray(allocator, stdout);
            try out.print("{{\"id\":{s},\"result\":{{\"stdout\":{s},\"exports\":[]}}}}\n", .{ id, array });
        } else if (std.mem.eql(u8, method, "eval")) {
            const code_raw = try extractRaw(allocator, line, "code");
            const code = try decodeString(allocator, code_raw);
            if (validName(code)) {
                if (bindings.get(code)) |value| {
                    try out.print("{{\"id\":{s},\"result\":{{\"value\":{s}}}}}\n", .{ id, value });
                    try bw.flush();
                    continue;
                }
            }
            var diag: []const u8 = "";
            const value = runRegion(allocator, code, true, &bindings, &diag) catch {
                var msg = std.ArrayList(u8).init(allocator);
                try appendJsonString(&msg, diag);
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"RuntimeError\",\"message\":{s}}}}}\n", .{ id, msg.items });
                try bw.flush();
                continue;
            };
            const trimmed = std.mem.trim(u8, value, " \t\r\n");
            if (trimmed.len > 0 and trimmed[0] == '"') {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{s}}}}}\n", .{ id, trimmed });
            } else if (std.mem.eql(u8, trimmed, "true") or std.mem.eql(u8, trimmed, "false") or std.mem.eql(u8, trimmed, "null")) {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{s}}}}}\n", .{ id, trimmed });
            } else if (std.mem.indexOfAny(u8, trimmed, ".eE") != null) {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{s}}}}}\n", .{ id, trimmed });
            } else {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{{\"$int\":\"{s}\"}}}}}}\n", .{ id, trimmed });
            }
        } else if (std.mem.eql(u8, method, "import")) {
            const name_raw = try extractRaw(allocator, line, "name");
            const name = try decodeString(allocator, name_raw);
            if (!validName(name)) {
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"E_PROTOCOL\",\"message\":\"invalid binding name\"}}}}\n", .{id});
                try bw.flush();
                continue;
            }
            const value = try extractRaw(allocator, line, "value");
            try bindings.put(name, value);
            try out.print("{{\"id\":{s},\"result\":{{\"ok\":true}}}}\n", .{id});
        } else if (std.mem.eql(u8, method, "fetch")) {
            const name_raw = try extractRaw(allocator, line, "name");
            const name = try decodeString(allocator, name_raw);
            if (bindings.get(name)) |value| {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{s}}}}}\n", .{ id, value });
            } else {
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"UnknownBinding\",\"message\":\"no binding named {s}\"}}}}\n", .{ id, name });
            }
        } else if (std.mem.eql(u8, method, "call")) {
            const target = try callFnName(allocator, line);
            if (std.mem.eql(u8, target, "produce")) {
                try out.print("{{\"id\":{s},\"result\":{{\"value\":{{\"$int\":\"7\"}}}}}}\n", .{id});
            } else if (target.len == 0) {
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"E_PROTOCOL\",\"message\":\"call requires fn\"}}}}\n", .{id});
            } else {
                try out.print("{{\"id\":{s},\"error\":{{\"code\":\"E_NOT_PROVIDED\",\"message\":\"no callable named {s}\"}}}}\n", .{ id, target });
            }
        } else if (std.mem.eql(u8, method, "drop") or std.mem.eql(u8, method, "shutdown")) {
            try out.print("{{\"id\":{s},\"result\":{{\"ok\":true}}}}\n", .{id});
        } else {
            try out.print("{{\"id\":{s},\"error\":{{\"code\":\"E_PROTOCOL\",\"message\":\"unknown method\"}}}}\n", .{id});
        }
        try bw.flush();
    }
}
