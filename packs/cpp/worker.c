#define _POSIX_C_SOURCE 200809L
#include "marshal.h"

#include <ctype.h>
#include <limits.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* Meld T2 worker for the C++ L2 spike pack (spec/t2-protocol.md).
 *
 * JUDGMENT CALL: protocol stdout is strictly one JSON response per request.
 * Region stdout is captured to a file by executing a generated C main(), so
 * puts/printf output stays out of the protocol stream. Compiler diagnostics
 * are redirected to a log and only surfaced as structured error messages. */

#define PROTOCOL "meld-t2/1"
#define LEVEL "L2"

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} Str;

static char *dup_text(const char *text) {
    if (!text) return NULL;
    size_t n = strlen(text);
    char *out = (char *)malloc(n + 1);
    if (out) memcpy(out, text, n + 1);
    return out;
}

static int sb_reserve(Str *b, size_t extra) {
    if (b->len + extra + 1 <= b->cap) return 0;
    size_t next = b->cap ? b->cap : 128;
    while (next < b->len + extra + 1) next *= 2;
    char *grown = (char *)realloc(b->data, next);
    if (!grown) return -1;
    b->data = grown;
    b->cap = next;
    return 0;
}

static int sb_puts(Str *b, const char *text) {
    size_t n = strlen(text);
    if (sb_reserve(b, n) != 0) return -1;
    memcpy(b->data + b->len, text, n);
    b->len += n;
    b->data[b->len] = '\0';
    return 0;
}

static int sb_char(Str *b, char c) {
    if (sb_reserve(b, 1) != 0) return -1;
    b->data[b->len++] = c;
    b->data[b->len] = '\0';
    return 0;
}

static int sb_json_string(Str *b, const char *text) {
    if (sb_char(b, '"') != 0) return -1;
    for (const unsigned char *p = (const unsigned char *)text; *p; p++) {
        if (*p == '"' || *p == '\\') {
            if (sb_char(b, '\\') != 0 || sb_char(b, (char)*p) != 0) return -1;
        } else if (*p == '\b') {
            if (sb_puts(b, "\\b") != 0) return -1;
        } else if (*p == '\f') {
            if (sb_puts(b, "\\f") != 0) return -1;
        } else if (*p == '\n') {
            if (sb_puts(b, "\\n") != 0) return -1;
        } else if (*p == '\r') {
            if (sb_puts(b, "\\r") != 0) return -1;
        } else if (*p == '\t') {
            if (sb_puts(b, "\\t") != 0) return -1;
        } else if (*p < 0x20) {
            char esc[7];
            snprintf(esc, sizeof(esc), "\\u%04x", (unsigned)*p);
            if (sb_puts(b, esc) != 0) return -1;
        } else if (sb_char(b, (char)*p) != 0) {
            return -1;
        }
    }
    return sb_char(b, '"');
}

static char *sb_take(Str *b) {
    char *out = b->data ? b->data : dup_text("");
    b->data = NULL;
    b->len = b->cap = 0;
    return out;
}

static void emit_raw(const char *json) {
    fputs(json, stdout);
    fputc('\n', stdout);
    fflush(stdout);
}

static void emit_result(const char *id, const char *result) {
    Str s = {0};
    sb_puts(&s, "{\"id\":");
    sb_puts(&s, id);
    sb_puts(&s, ",\"result\":");
    sb_puts(&s, result);
    sb_puts(&s, "}");
    char *text = sb_take(&s);
    emit_raw(text);
    free(text);
}

static void emit_error(const char *id, const char *code, const char *message,
                       const char *region_id) {
    Str s = {0};
    sb_puts(&s, "{\"id\":");
    sb_puts(&s, id);
    sb_puts(&s, ",\"error\":{\"code\":");
    sb_json_string(&s, code);
    sb_puts(&s, ",\"message\":");
    sb_json_string(&s, message);
    sb_puts(&s, ",\"source\":{\"lang\":\"cpp\",\"region_id\":");
    sb_json_string(&s, region_id ? region_id : "");
    sb_puts(&s, "}}}");
    char *text = sb_take(&s);
    emit_raw(text);
    free(text);
}

static char *read_file(const char *path) {
    FILE *f = fopen(path, "rb");
    if (!f) return dup_text("");
    if (fseek(f, 0, SEEK_END) != 0) {
        fclose(f);
        return dup_text("");
    }
    long size = ftell(f);
    if (size < 0) size = 0;
    rewind(f);
    char *buf = (char *)malloc((size_t)size + 1);
    if (!buf) {
        fclose(f);
        return dup_text("");
    }
    size_t got = fread(buf, 1, (size_t)size, f);
    buf[got] = '\0';
    fclose(f);
    return buf;
}

static void truncate_file(const char *path) {
    FILE *f = fopen(path, "wb");
    if (f) fclose(f);
}

static int write_file(const char *path, const char *text) {
    FILE *f = fopen(path, "wb");
    if (!f) return -1;
    size_t n = strlen(text);
    int rc = fwrite(text, 1, n, f) == n ? 0 : -1;
    if (fclose(f) != 0) rc = -1;
    return rc;
}

static char *shell_quote(const char *text) {
    Str s = {0};
    sb_char(&s, '\'');
    for (const unsigned char *p = (const unsigned char *)text; *p; p++) {
        if (*p == '\'') sb_puts(&s, "'\\''");
        else sb_char(&s, (char)*p);
    }
    sb_char(&s, '\'');
    return sb_take(&s);
}

static const char *text_of(const MelValue *value) {
    if (!value) return NULL;
    switch (value->kind) {
        case MEL_INT:
        case MEL_FLOAT:
        case MEL_STRING:
        case MEL_BYTES:
        case MEL_FN:
            return value->as.text;
        default:
            return NULL;
    }
}

static MelValue *map_get(MelValue *object, const char *key) {
    if (!object || object->kind != MEL_MAP) return NULL;
    for (size_t i = 0; i < object->as.map.count; i++) {
        if (strcmp(object->as.map.keys[i], key) == 0) {
            return object->as.map.values[i];
        }
    }
    return NULL;
}

static const char *param_text(MelValue *params, const char *key) {
    return text_of(map_get(params, key));
}

static int valid_name(const char *name) {
    if (!name || !*name) return 0;
    if (!(isalpha((unsigned char)name[0]) || name[0] == '_')) return 0;
    for (const unsigned char *p = (const unsigned char *)name + 1; *p; p++) {
        if (!(isalnum(*p) || *p == '_')) return 0;
    }
    return 1;
}

/* ------------------------------- bindings ------------------------------- */

typedef struct {
    char *name;
    MelValue *value;
} Binding;

static Binding *bindings;
static size_t binding_count;
static size_t binding_cap;

static Binding *find_binding(const char *name) {
    for (size_t i = 0; i < binding_count; i++) {
        if (strcmp(bindings[i].name, name) == 0) return &bindings[i];
    }
    return NULL;
}

static int set_binding(const char *name, MelValue *value) {
    Binding *slot = find_binding(name);
    if (!slot) {
        if (binding_count == binding_cap) {
            size_t next = binding_cap ? binding_cap * 2 : 8;
            Binding *grown = (Binding *)realloc(bindings, next * sizeof(*grown));
            if (!grown) return -1;
            bindings = grown;
            binding_cap = next;
        }
        slot = &bindings[binding_count++];
        slot->name = dup_text(name);
        slot->value = NULL;
    }
    meld_free(slot->value);
    slot->value = value;
    return 0;
}

static MelValue *clone_value(const MelValue *value) {
    char *wire = NULL;
    MelValue copy;
    if (meld_encode(value, &wire) != 0) return NULL;
    int rc = meld_decode(wire, &copy);
    free(wire);
    if (rc != 0) return NULL;
    MelValue *result = (MelValue *)malloc(sizeof(*result));
    if (!result) {
        meld_free(&copy);
        return NULL;
    }
    *result = copy;
    return result;
}

/* -------------------------------- exports ------------------------------- */

typedef struct {
    char *name;
    char *wire;
} Export;

static Export *exports;
static size_t export_count;
static size_t export_cap;

static void clear_exports(void) {
    for (size_t i = 0; i < export_count; i++) {
        free(exports[i].name);
        free(exports[i].wire);
    }
    export_count = 0;
}

static int add_export(const char *name, const char *wire) {
    if (export_count == export_cap) {
        size_t next = export_cap ? export_cap * 2 : 8;
        Export *grown = (Export *)realloc(exports, next * sizeof(*grown));
        if (!grown) return -1;
        exports = grown;
        export_cap = next;
    }
    exports[export_count].name = dup_text(name);
    exports[export_count].wire = dup_text(wire);
    if (!exports[export_count].name || !exports[export_count].wire) return -1;
    export_count++;
    return 0;
}

static const char *find_export(const char *name) {
    for (size_t i = 0; i < export_count; i++) {
        if (strcmp(exports[i].name, name) == 0) return exports[i].wire;
    }
    return NULL;
}

static void load_exports(const char *path) {
    clear_exports();
    char *text = read_file(path);
    char *line = strtok(text, "\n");
    while (line) {
        size_t n = strlen(line);
        while (n && (line[n - 1] == '\r' || line[n - 1] == '\n')) line[--n] = '\0';
        char *tab = strchr(line, '\t');
        if (tab && tab != line) {
            *tab = '\0';
            add_export(line, tab + 1);
        }
        line = strtok(NULL, "\n");
    }
    free(text);
}

/* ------------------------------ region run ------------------------------ */

static void path_join(char *out, size_t cap, const char *dir, const char *name) {
    snprintf(out, cap, "%s/%s", dir, name);
}

static int append_json_lines(Str *out, const char *path) {
    char *text = read_file(path);
    int first = 1;
    char *line = strtok(text, "\n");
    while (line) {
        size_t n = strlen(line);
        while (n && (line[n - 1] == '\r' || line[n - 1] == '\n')) line[--n] = '\0';
        if (!first) sb_char(out, ',');
        first = 0;
        sb_json_string(out, line);
        line = strtok(NULL, "\n");
    }
    free(text);
    return 0;
}

static int append_export_objects(Str *out) {
    for (size_t i = 0; i < export_count; i++) {
        if (i) sb_char(out, ',');
        sb_puts(out, "{\"name\":");
        sb_json_string(out, exports[i].name);
        sb_puts(out, ",\"value\":");
        sb_puts(out, exports[i].wire);
        sb_char(out, '}');
    }
    return 0;
}

static int handle_execute(const char *id, MelValue *params, const char *region_id) {
    const char *code = param_text(params, "code");
    if (!code) {
        emit_error(id, "E_PROTOCOL", "execute requires code", region_id);
        return 0;
    }
    const char *work = getenv("MELD_WORK_DIR");
    const char *pack = getenv("MELD_PACK_DIR");
    const char *compiler = getenv("MELD_CC");
    const char *cc_std = getenv("MELD_CC_STD");
    if (!work || !pack) {
        emit_error(id, "InternalError", "worker launch paths are missing", region_id);
        return 0;
    }
    if (!compiler) compiler = "cc";
    if (!cc_std) cc_std = "-std=c11";

    char region_c[PATH_MAX], config_h[PATH_MAX], binary[PATH_MAX];
    char out_path[PATH_MAX], err_path[PATH_MAX], export_path[PATH_MAX];
    char compile_log[PATH_MAX], cmd[PATH_MAX * 4];
    path_join(region_c, sizeof(region_c), work, "region.c");
    path_join(config_h, sizeof(config_h), work, "meld_region_config.h");
    path_join(binary, sizeof(binary), work, "region");
    path_join(out_path, sizeof(out_path), work, "stdout.log");
    path_join(err_path, sizeof(err_path), work, "stderr.log");
    path_join(export_path, sizeof(export_path), work, "exports.log");
    path_join(compile_log, sizeof(compile_log), work, "compile.log");

    Str config = {0};
    sb_puts(&config, "#define MELD_EXPORT_LOG \"");
    for (const char *p = export_path; *p; p++) {
        if (*p == '\\' || *p == '"') sb_char(&config, '\\');
        sb_char(&config, *p);
    }
    sb_puts(&config, "\"\n");
    if (write_file(config_h, config.data ? config.data : "") != 0) {
        free(config.data);
        emit_error(id, "InternalError", "cannot write region config", region_id);
        return 0;
    }
    free(config.data);

    Str source = {0};
    sb_puts(&source,
        "#include <stdio.h>\n"
        "#include <stdlib.h>\n"
        "#include \"marshal.h\"\n"
        "#include \"meld_region_config.h\"\n"
        "#define MELD_PRINT(...) printf(__VA_ARGS__)\n"
        "#define meld_error(msg) do { fprintf(stderr, \"%s\\n\", (const char *)(msg)); exit(7); } while (0)\n"
        "#define MELD_EXPORT(name, value) do { FILE *f_ = fopen(MELD_EXPORT_LOG, \"a\"); "
        "if (f_) { fprintf(f_, \"%s\\t%s\\n\", (const char *)(name), (const char *)(value)); "
        "fclose(f_); } } while (0)\n"
        "int main(void) {\n");
    sb_puts(&source, code);
    sb_puts(&source, "\nreturn 0;\n}\n");
    if (write_file(region_c, source.data ? source.data : "") != 0) {
        free(source.data);
        emit_error(id, "InternalError", "cannot write region source", region_id);
        return 0;
    }
    free(source.data);

    truncate_file(out_path);
    truncate_file(err_path);
    truncate_file(export_path);
    truncate_file(compile_log);

    char marshal_c[PATH_MAX], region_path[PATH_MAX];
    path_join(marshal_c, sizeof(marshal_c), pack, "marshal.c");
    path_join(region_path, sizeof(region_path), work, "region.c");

    char *qcc = shell_quote(compiler);
    char *qpack = shell_quote(pack);
    char *qwork = shell_quote(work);
    char *qmarshal = shell_quote(marshal_c);
    char *qregion = shell_quote(region_path);
    char *qbinary = shell_quote(binary);
    char *qcompile = shell_quote(compile_log);
    snprintf(cmd, sizeof(cmd),
        "%s %s -O2 -I %s -I %s %s %s -o %s > %s 2>&1",
        qcc, cc_std, qpack, qwork, qmarshal, qregion, qbinary, qcompile);
    int rc = system(cmd);
    free(qcc); free(qpack); free(qwork); free(qmarshal); free(qregion);
    free(qbinary); free(qcompile);
    if (rc != 0) {
        char *diagnostics = read_file(compile_log);
        Str msg = {0};
        sb_puts(&msg, "C region failed to compile: ");
        sb_puts(&msg, diagnostics);
        emit_error(id, "CompileError", msg.data ? msg.data : diagnostics, region_id);
        free(msg.data);
        free(diagnostics);
        return 0;
    }

    char *qout = shell_quote(out_path);
    char *qerr = shell_quote(err_path);
    char *qrun = shell_quote(binary);
    snprintf(cmd, sizeof(cmd), "%s > %s 2> %s", qrun, qout, qerr);
    rc = system(cmd);
    free(qrun);
    free(qout);
    free(qerr);
    if (rc != 0) {
        char *stderr_text = read_file(err_path);
        const char *message = stderr_text;
        Str fallback = {0};
        if (!*message) {
            char buf[80];
            snprintf(buf, sizeof(buf), "region exited with status %d", rc);
            sb_puts(&fallback, buf);
            message = fallback.data ? fallback.data : "region failed";
        }
        emit_error(id, "RuntimeError", message, region_id);
        free(fallback.data);
        free(stderr_text);
        return 0;
    }

    load_exports(export_path);
    Str result = {0};
    sb_puts(&result, "{\"stdout\":[");
    append_json_lines(&result, out_path);
    sb_puts(&result, "],\"exports\":[");
    append_export_objects(&result);
    sb_puts(&result, "]}");
    emit_result(id, result.data ? result.data : "{\"stdout\":[],\"exports\":[]}");
    free(result.data);
    return 0;
}

/* --------------------------------- eval --------------------------------- */

static int is_decimal_text(const char *text) {
    if (!text || !*text) return 0;
    if (*text == '+' || *text == '-') text++;
    if (!*text) return 0;
    for (; *text; text++) {
        if (*text < '0' || *text > '9') return 0;
    }
    return 1;
}

static MelValue *eval_expression(const char *code) {
    char *trimmed = dup_text(code);
    if (!trimmed) return NULL;
    while (isspace((unsigned char)*trimmed)) memmove(trimmed, trimmed + 1, strlen(trimmed));
    size_t n = strlen(trimmed);
    while (n && isspace((unsigned char)trimmed[n - 1])) trimmed[--n] = '\0';

    MelValue *result = NULL;
    size_t len = strlen(trimmed);
    Binding *binding = find_binding(trimmed);
    if (binding) {
        result = clone_value(binding->value);
    } else if (is_decimal_text(trimmed)) {
        result = meld_int(trimmed);
    } else if (len >= 2 && trimmed[0] == '"' && trimmed[len - 1] == '"') {
        MelValue parsed;
        if (meld_decode(trimmed, &parsed) == 0) {
            const char *text = text_of(&parsed);
            result = meld_string(text ? text : "");
            meld_free(&parsed);
        }
    } else if (strncmp(trimmed, "meld_bytes(", 11) == 0 && len > 13 &&
               trimmed[len - 1] == ')') {
        char inner[PATH_MAX];
        snprintf(inner, sizeof(inner), "%.*s", (int)(len - 12), trimmed + 11);
        MelValue parsed;
        if (meld_decode(inner, &parsed) == 0) {
            const char *text = text_of(&parsed);
            result = meld_bytes(text ? text : "");
            meld_free(&parsed);
        }
    } else {
        char *end = NULL;
        (void)strtod(trimmed, &end);
        if (end && *end == '\0' && end != trimmed) {
            result = meld_float(trimmed);
        }
    }
    free(trimmed);
    return result;
}

static int handle_eval(const char *id, MelValue *params, const char *region_id) {
    const char *code = param_text(params, "code");
    MelValue *value = code ? eval_expression(code) : NULL;
    if (!value) {
        emit_error(id, "E_EVAL", "cannot evaluate expression as a C Meld value", region_id);
        return 0;
    }
    char *wire = NULL;
    if (meld_encode(value, &wire) != 0) {
        meld_free(value);
        emit_error(id, "InternalError", "cannot encode evaluated value", region_id);
        return 0;
    }
    Str result = {0};
    sb_puts(&result, "{\"value\":");
    sb_puts(&result, wire);
    sb_puts(&result, "}");
    emit_result(id, result.data ? result.data : "{\"value\":null}");
    free(result.data);
    free(wire);
    meld_free(value);
    return 0;
}

/* -------------------------------- dispatch ------------------------------ */

static int handle_request(char *line) {
    MelValue request;
    if (meld_decode(line, &request) != 0) {
        emit_error("0", "E_PROTOCOL", "malformed request JSON", "");
        return 0;
    }
    MelValue *id_value = map_get(&request, "id");
    Str id_buf = {0};
    const char *id_text = text_of(id_value);
    sb_puts(&id_buf, id_text ? id_text : "0");
    char *id = sb_take(&id_buf);

    MelValue *method_value = map_get(&request, "method");
    const char *method = text_of(method_value);
    MelValue *params = map_get(&request, "params");
    const char *region_id = param_text(params, "region_id");
    const char *name = param_text(params, "name");
    Str result = {0};

    if (method && strcmp(method, "initialize") == 0) {
        const char *protocol = param_text(params, "protocol");
        if (!protocol || strcmp(protocol, PROTOCOL) != 0) {
            emit_error(id, "E_PROTOCOL", "expected meld-t2/1", region_id);
        } else {
            sb_puts(&result, "{\"protocol\":\"" PROTOCOL "\",\"level\":\"" LEVEL
                             "\",\"caps\":[\"values\",\"stdout\",\"eval\"]}");
            emit_result(id, result.data);
        }
    } else if (method && strcmp(method, "execute") == 0) {
        handle_execute(id, params, region_id);
    } else if (method && strcmp(method, "eval") == 0) {
        handle_eval(id, params, region_id);
    } else if (method && strcmp(method, "fetch") == 0) {
        Binding *slot = name ? find_binding(name) : NULL;
        if (!slot) {
            emit_error(id, "E_NOT_FOUND", "no binding with that name", region_id);
        } else {
            char *wire = NULL;
            if (meld_encode(slot->value, &wire) != 0) {
                emit_error(id, "InternalError", "cannot encode binding", region_id);
            } else {
                sb_puts(&result, "{\"value\":");
                sb_puts(&result, wire);
                sb_puts(&result, "}");
                emit_result(id, result.data);
                free(wire);
            }
        }
    } else if (method && strcmp(method, "import") == 0) {
        MelValue *value = params ? map_get(params, "value") : NULL;
        if (!name || !valid_name(name)) {
            emit_error(id, "E_PROTOCOL", "invalid binding name", region_id);
        } else if (!value) {
            emit_error(id, "E_PROTOCOL", "import requires a value", region_id);
        } else {
            MelValue *copy = clone_value(value);
            if (!copy || set_binding(name, copy) != 0) {
                meld_free(copy);
                emit_error(id, "InternalError", "cannot store binding", region_id);
            } else {
                emit_result(id, "{\"ok\":true}");
            }
        }
    } else if (method && strcmp(method, "export") == 0) {
        const char *wire = name ? find_export(name) : NULL;
        Binding *slot = wire ? NULL : (name ? find_binding(name) : NULL);
        if (!wire && slot) {
            /* Fall back to imported bindings, as the bash spike worker does. */
            char *owned = NULL;
            if (meld_encode(slot->value, &owned) == 0) {
                wire = owned;
                sb_puts(&result, "{\"value\":");
                sb_puts(&result, wire);
                sb_puts(&result, "}");
                emit_result(id, result.data);
                free(owned);
            } else {
                emit_error(id, "InternalError", "cannot encode binding", region_id);
            }
        } else if (!wire) {
            emit_error(id, "E_NOT_FOUND", "no export with that name", region_id);
        } else {
            sb_puts(&result, "{\"value\":");
            sb_puts(&result, wire);
            sb_puts(&result, "}");
            emit_result(id, result.data);
        }
    } else if (method && strcmp(method, "call") == 0) {
        emit_error(id, "E_NOT_PROVIDED", "call is not part of this spike L2 profile", region_id);
    } else if (method && strcmp(method, "drop") == 0) {
        emit_error(id, "E_NOT_PROVIDED", "drop is not part of this spike L2 profile", region_id);
    } else if (method && strcmp(method, "shutdown") == 0) {
        emit_result(id, "{\"ok\":true}");
        free(result.data);
        free(id);
        meld_free(&request);
        return 1;
    } else {
        emit_error(id, "E_PROTOCOL", "unknown method at level L2", region_id);
    }

    free(result.data);
    free(id);
    meld_free(&request);
    return 0;
}

int main(void) {
    char *line = NULL;
    size_t cap = 0;
    ssize_t read;
    while ((read = getline(&line, &cap, stdin)) != -1) {
        while (read > 0 && (line[read - 1] == '\n' || line[read - 1] == '\r')) {
            line[--read] = '\0';
        }
        if (!*line) continue;
        if (handle_request(line)) break;
    }
    free(line);
    for (size_t i = 0; i < binding_count; i++) {
        free(bindings[i].name);
        meld_free(bindings[i].value);
    }
    free(bindings);
    clear_exports();
    free(exports);
    return 0;
}
