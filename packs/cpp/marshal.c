#include "marshal.h"

#include <ctype.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

/* C++ build of the C-native L2 spike codec. JUDGMENT CALL: hand-written
 * recursive-descent codec for the
 * canonical wire shapes in spec/value-model.md. No third-party JSON code is
 * vendored. Decoded values keep their exact accepted wire text so encode() is
 * lossless for both legacy bare-decimal ints and spec $int ints; values built
 * by the worker carry canonical $int wire text instead. */

static void *xmalloc(size_t n) {
    void *p = malloc(n ? n : 1);
    return p;
}

static char *dup_n(const char *s, size_t n) {
    char *out = (char *)xmalloc(n + 1);
    if (!out) return NULL;
    memcpy(out, s, n);
    out[n] = '\0';
    return out;
}

static char *dup_str(const char *s) {
    return s ? dup_n(s, strlen(s)) : NULL;
}

static int is_decimal(const char *s) {
    if (!s || !*s) return 0;
    if (*s == '-') s++;
    if (!*s) return 0;
    for (; *s; s++) {
        if (*s < '0' || *s > '9') return 0;
    }
    return 1;
}

static void free_value(MelValue *v) {
    if (!v) return;
    switch (v->kind) {
        case MEL_LIST:
            for (size_t i = 0; i < v->as.list.count; i++) free_value(v->as.list.items[i]);
            free(v->as.list.items);
            break;
        case MEL_MAP:
            for (size_t i = 0; i < v->as.map.count; i++) {
                free(v->as.map.keys[i]);
                free_value(v->as.map.values[i]);
            }
            free(v->as.map.keys);
            free(v->as.map.values);
            break;
        case MEL_VARIANT:
            free(v->as.variant.case_name);
            free_value(v->as.variant.value);
            break;
        case MEL_OPTION:
        case MEL_OK:
        case MEL_ERR:
            free_value(v->as.child);
            break;
        case MEL_HANDLE:
            free(v->as.handle.id);
            free(v->as.handle.resource);
            break;
        default:
            break;
    }
    if (v->kind == MEL_INT || v->kind == MEL_FLOAT || v->kind == MEL_STRING ||
        v->kind == MEL_BYTES || v->kind == MEL_FN) {
        free(v->as.text);
    }
    free(v->wire);
    memset(v, 0, sizeof(*v));
}

void meld_free(MelValue *value) { free_value(value); }

/* ------------------------------- parser -------------------------------- */

typedef struct {
    const char *p;
} Parser;

static void skip_ws(Parser *p) {
    while (isspace((unsigned char)*p->p)) p->p++;
}

static int append_byte(char **buf, size_t *len, size_t *cap, unsigned char c) {
    if (*len + 2 > *cap) {
        size_t next = *cap ? *cap * 2 : 16;
        char *grown = (char *)realloc(*buf, next);
        if (!grown) return -1;
        *buf = grown;
        *cap = next;
    }
    (*buf)[(*len)++] = (char)c;
    (*buf)[*len] = '\0';
    return 0;
}

static int hex4(const char *p, uint32_t *out) {
    uint32_t value = 0;
    for (int i = 0; i < 4; i++) {
        unsigned char c = (unsigned char)p[i];
        value <<= 4;
        if (c >= '0' && c <= '9') value |= (uint32_t)(c - '0');
        else if (c >= 'a' && c <= 'f') value |= (uint32_t)(c - 'a' + 10);
        else if (c >= 'A' && c <= 'F') value |= (uint32_t)(c - 'A' + 10);
        else return -1;
    }
    *out = value;
    return 0;
}

static int append_utf8(char **buf, size_t *len, size_t *cap, uint32_t cp) {
    if (cp < 0x80) return append_byte(buf, len, cap, (unsigned char)cp);
    if (cp < 0x800) {
        return append_byte(buf, len, cap, (unsigned char)(0xC0 | (cp >> 6))) ||
               append_byte(buf, len, cap, (unsigned char)(0x80 | (cp & 0x3F)));
    }
    if (cp < 0x10000) {
        return append_byte(buf, len, cap, (unsigned char)(0xE0 | (cp >> 12))) ||
               append_byte(buf, len, cap, (unsigned char)(0x80 | ((cp >> 6) & 0x3F))) ||
               append_byte(buf, len, cap, (unsigned char)(0x80 | (cp & 0x3F)));
    }
    return append_byte(buf, len, cap, (unsigned char)(0xF0 | (cp >> 18))) ||
           append_byte(buf, len, cap, (unsigned char)(0x80 | ((cp >> 12) & 0x3F))) ||
           append_byte(buf, len, cap, (unsigned char)(0x80 | ((cp >> 6) & 0x3F))) ||
           append_byte(buf, len, cap, (unsigned char)(0x80 | (cp & 0x3F)));
}

static char *parse_string(Parser *p) {
    if (*p->p != '"') return NULL;
    p->p++;
    char *buf = NULL;
    size_t len = 0, cap = 0;
    while (*p->p) {
        unsigned char c = (unsigned char)*p->p++;
        if (c == '"') {
            if (!buf) return dup_n("", 0);
            return buf;
        }
        if (c == '\\') {
            char esc = *p->p++;
            switch (esc) {
                case '"': c = '"'; break;
                case '\\': c = '\\'; break;
                case '/': c = '/'; break;
                case 'b': c = '\b'; break;
                case 'f': c = '\f'; break;
                case 'n': c = '\n'; break;
                case 'r': c = '\r'; break;
                case 't': c = '\t'; break;
                case 'u': {
                    uint32_t cp;
                    if (hex4(p->p, &cp) != 0) goto fail;
                    p->p += 4;
                    if (cp >= 0xD800 && cp <= 0xDBFF) {
                        uint32_t low;
                        if (p->p[0] != '\\' || p->p[1] != 'u') goto fail;
                        p->p += 2;
                        if (hex4(p->p, &low) != 0 || low < 0xDC00 || low > 0xDFFF) goto fail;
                        p->p += 4;
                        cp = 0x10000 + ((cp - 0xD800) << 10) + (low - 0xDC00);
                    } else if (cp >= 0xDC00 && cp <= 0xDFFF) {
                        goto fail;
                    }
                    if (append_utf8(&buf, &len, &cap, cp) != 0) goto fail;
                    continue;
                }
                default: goto fail;
            }
        } else if (c < 0x20) {
            goto fail;
        }
        if (append_byte(&buf, &len, &cap, c) != 0) goto fail;
    }
fail:
    free(buf);
    return NULL;
}

static char *parse_number(Parser *p) {
    const char *start = p->p;
    if (*p->p == '-') p->p++;
    if (*p->p == '0') {
        p->p++;
    } else if (*p->p >= '1' && *p->p <= '9') {
        while (*p->p >= '0' && *p->p <= '9') p->p++;
    } else {
        return NULL;
    }
    if (*p->p == '.') {
        p->p++;
        if (*p->p < '0' || *p->p > '9') return NULL;
        while (*p->p >= '0' && *p->p <= '9') p->p++;
    }
    if (*p->p == 'e' || *p->p == 'E') {
        p->p++;
        if (*p->p == '+' || *p->p == '-') p->p++;
        if (*p->p < '0' || *p->p > '9') return NULL;
        while (*p->p >= '0' && *p->p <= '9') p->p++;
    }
    return dup_n(start, (size_t)(p->p - start));
}

static MelValue *new_value(MelKind kind) {
    MelValue *v = (MelValue *)xmalloc(sizeof(*v));
    if (v) memset(v, 0, sizeof(*v));
    if (v) v->kind = kind;
    return v;
}

static MelValue *parse_value(Parser *p);
static MelValue *parse_value_raw(Parser *p);

static int set_wire(MelValue *value, const char *start, const char *end) {
    if (!value || value->wire) return 0;
    while (end > start && isspace((unsigned char)end[-1])) end--;
    value->wire = dup_n(start, (size_t)(end - start));
    return value->wire ? 0 : -1;
}

static int push_item(MelValue *list, MelValue *item) {
    size_t count = list->as.list.count;
    if (count % 8 == 0) {
        MelValue **grown = (MelValue **)realloc(list->as.list.items, (count + 8) * sizeof(*grown));
        if (!grown) return -1;
        list->as.list.items = grown;
    }
    list->as.list.items[count] = item;
    list->as.list.count = count + 1;
    return 0;
}

static int push_entry(MelValue *map, char *key, MelValue *value) {
    size_t count = map->as.map.count;
    if (count % 8 == 0) {
        char **keys = (char **)realloc(map->as.map.keys, (count + 8) * sizeof(*keys));
        MelValue **values = (MelValue **)realloc(map->as.map.values, (count + 8) * sizeof(*values));
        if (!keys || !values) {
            free(keys);
            free(values);
            return -1;
        }
        map->as.map.keys = keys;
        map->as.map.values = values;
    }
    map->as.map.keys[count] = key;
    map->as.map.values[count] = value;
    map->as.map.count = count + 1;
    return 0;
}

static MelValue *parse_array(Parser *p) {
    p->p++; /* [ */
    MelValue *list = new_value(MEL_LIST);
    if (!list) return NULL;
    skip_ws(p);
    if (*p->p == ']') {
        p->p++;
        return list;
    }
    for (;;) {
        MelValue *item = parse_value(p);
        if (!item || push_item(list, item) != 0) {
            free_value(item);
            free_value(list);
            return NULL;
        }
        skip_ws(p);
        if (*p->p == ',') {
            p->p++;
            skip_ws(p);
            continue;
        }
        if (*p->p == ']') {
            p->p++;
            return list;
        }
        free_value(list);
        return NULL;
    }
}

static size_t find_key(const MelValue *map, const char *key) {
    for (size_t i = 0; i < map->as.map.count; i++) {
        if (strcmp(map->as.map.keys[i], key) == 0) return i;
    }
    return map->as.map.count;
}

static char *steal_text(MelValue *v) {
    char *text = v->as.text;
    v->as.text = NULL;
    return text;
}

static void free_map_container(MelValue *v) {
    for (size_t i = 0; i < v->as.map.count; i++) {
        free(v->as.map.keys[i]);
        free_value(v->as.map.values[i]);
    }
    free(v->as.map.keys);
    free(v->as.map.values);
    memset(&v->as.map, 0, sizeof(v->as.map));
}

static MelValue *parse_object(Parser *p) {
    p->p++; /* { */
    MelValue *map = new_value(MEL_MAP);
    if (!map) return NULL;
    skip_ws(p);
    if (*p->p == '}') {
        p->p++;
        return map;
    }
    for (;;) {
        char *key = parse_string(p);
        if (!key) goto fail;
        skip_ws(p);
        if (*p->p != ':') {
            free(key);
            goto fail;
        }
        p->p++;
        skip_ws(p);
        MelValue *value = parse_value(p);
        if (!value || push_entry(map, key, value) != 0) {
            free(key);
            free_value(value);
            goto fail;
        }
        skip_ws(p);
        if (*p->p == ',') {
            p->p++;
            skip_ws(p);
            continue;
        }
        if (*p->p == '}') {
            p->p++;
            break;
        }
        goto fail;
    }

    if (map->as.map.count == 1) {
        const char *tag = map->as.map.keys[0];
        MelValue *child = map->as.map.values[0];
        if (strcmp(tag, "$bytes") == 0 && child->kind == MEL_STRING) {
            char *text = steal_text(child);
            free_value(child);
            free(map->as.map.keys[0]);
            free(map->as.map.keys);
            free(map->as.map.values);
            map->as.text = text;
            map->kind = MEL_BYTES;
            return map;
        }
        if (strcmp(tag, "$int") == 0 && child->kind == MEL_STRING && is_decimal(child->as.text)) {
            char *text = steal_text(child);
            free_value(child);
            free(map->as.map.keys[0]);
            free(map->as.map.keys);
            free(map->as.map.values);
            map->as.text = text;
            map->kind = MEL_INT;
            return map;
        }
        if (strcmp(tag, "$map") == 0 && child->kind == MEL_MAP) {
            char **saved_keys = child->as.map.keys;
            MelValue **saved_values = child->as.map.values;
            size_t saved_count = child->as.map.count;
            memset(&child->as.map, 0, sizeof(child->as.map));
            free(map->as.map.keys[0]);
            free(map->as.map.keys);
            free(map->as.map.values);
            map->as.map.keys = saved_keys;
            map->as.map.values = saved_values;
            map->as.map.count = saved_count;
            free_value(child);
            return map;
        }
        if (strcmp(tag, "$some") == 0 || strcmp(tag, "$ok") == 0 ||
            strcmp(tag, "$err") == 0) {
            map->as.map.values[0] = NULL; /* detach; child becomes as.child */
            free(map->as.map.keys[0]);
            free(map->as.map.keys);
            free(map->as.map.values);
            map->kind = strcmp(tag, "$some") == 0 ? MEL_OPTION
                      : strcmp(tag, "$ok") == 0 ? MEL_OK : MEL_ERR;
            map->as.child = child;
            return map;
        }
        if (strcmp(tag, "$fn") == 0 && child->kind == MEL_STRING) {
            char *text = steal_text(child);
            free_value(child);
            free(map->as.map.keys[0]);
            free(map->as.map.keys);
            free(map->as.map.values);
            map->as.text = text;
            map->kind = MEL_FN;
            return map;
        }
        if (strcmp(tag, "$variant") == 0 && child->kind == MEL_MAP) {
            size_t case_i = find_key(child, "case");
            size_t value_i = find_key(child, "value");
            if (case_i < child->as.map.count && value_i < child->as.map.count &&
                child->as.map.values[case_i]->kind == MEL_STRING) {
                char *case_name = steal_text(child->as.map.values[case_i]);
                MelValue *payload = child->as.map.values[value_i];
                child->as.map.values[value_i] = NULL;
                free_map_container(child);
                free_value(child);
                free(map->as.map.keys[0]);
                free(map->as.map.keys);
                free(map->as.map.values);
                map->kind = MEL_VARIANT;
                map->as.variant.case_name = case_name;
                map->as.variant.value = payload;
                return map;
            }
        }
        if (strcmp(tag, "$handle") == 0 && child->kind == MEL_MAP) {
            size_t id_i = find_key(child, "id");
            size_t resource_i = find_key(child, "resource");
            size_t borrow_i = find_key(child, "borrow");
            if (id_i < child->as.map.count && resource_i < child->as.map.count &&
                child->as.map.values[id_i]->kind == MEL_STRING &&
                child->as.map.values[resource_i]->kind == MEL_STRING) {
                char *id = steal_text(child->as.map.values[id_i]);
                char *resource = steal_text(child->as.map.values[resource_i]);
                int borrow = borrow_i < child->as.map.count &&
                             child->as.map.values[borrow_i]->kind == MEL_BOOL &&
                             child->as.map.values[borrow_i]->as.boolean;
                free_map_container(child);
                free_value(child);
                free(map->as.map.keys[0]);
                free(map->as.map.keys);
                free(map->as.map.values);
                map->kind = MEL_HANDLE;
                map->as.handle.id = id;
                map->as.handle.resource = resource;
                map->as.handle.borrow = borrow;
                return map;
            }
        }
    }
    return map;

fail:
    free_map_container(map);
    free_value(map);
    return NULL;
}

static MelValue *parse_value_raw(Parser *p) {
    unsigned char c = (unsigned char)*p->p;
    if (c == '{') return parse_object(p);
    if (c == '[') return parse_array(p);
    if (c == '"') {
        char *text = parse_string(p);
        if (!text) return NULL;
        MelValue *v = new_value(is_decimal(text) ? MEL_INT : MEL_STRING);
        if (!v) {
            free(text);
            return NULL;
        }
        v->as.text = text;
        return v;
    }
    if (c == 't' && strncmp(p->p, "true", 4) == 0) {
        p->p += 4;
        MelValue *v = new_value(MEL_BOOL);
        if (v) v->as.boolean = 1;
        return v;
    }
    if (c == 'f' && strncmp(p->p, "false", 5) == 0) {
        p->p += 5;
        return new_value(MEL_BOOL);
    }
    if (c == 'n' && strncmp(p->p, "null", 4) == 0) {
        p->p += 4;
        return new_value(MEL_NULL);
    }
    if (c == '-' || (c >= '0' && c <= '9')) {
        char *text = parse_number(p);
        if (!text) return NULL;
        MelValue *v = new_value(MEL_FLOAT);
        if (!v) {
            free(text);
            return NULL;
        }
        v->as.text = text;
        return v;
    }
    return NULL;
}

static MelValue *parse_value(Parser *p) {
    skip_ws(p);
    const char *start = p->p;
    MelValue *value = parse_value_raw(p);
    if (value && set_wire(value, start, p->p) != 0) {
        free_value(value);
        return NULL;
    }
    return value;
}

int meld_decode(const char *json, MelValue *out) {
    if (!json || !out) return -1;
    memset(out, 0, sizeof(*out));
    Parser p = {json};
    skip_ws(&p);
    MelValue *parsed = parse_value(&p);
    if (!parsed) return -1;
    skip_ws(&p);
    if (*p.p) {
        free_value(parsed);
        return -1;
    }
    *out = *parsed;
    free(parsed);
    return 0;
}

/* ------------------------------- encoder -------------------------------- */

typedef struct {
    char *data;
    size_t len;
    size_t cap;
} Buffer;

static int buf_byte(Buffer *b, unsigned char c) {
    return append_byte(&b->data, &b->len, &b->cap, c);
}

static int buf_text(Buffer *b, const char *s) {
    for (; *s; s++) {
        if (buf_byte(b, (unsigned char)*s) != 0) return -1;
    }
    return 0;
}

static int buf_json_string(Buffer *b, const char *s) {
    if (buf_byte(b, '"') != 0) return -1;
    for (; *s; s++) {
        unsigned char c = (unsigned char)*s;
        if (c == '"' || c == '\\') {
            if (buf_byte(b, '\\') != 0 || buf_byte(b, c) != 0) return -1;
        } else if (c < 0x20) {
            const char *esc = c == '\b' ? "\\b" : c == '\f' ? "\\f" : c == '\n' ? "\\n"
                            : c == '\r' ? "\\r" : "\\t";
            if (buf_text(b, esc) != 0) return -1;
        } else if (buf_byte(b, c) != 0) {
            return -1;
        }
    }
    return buf_byte(b, '"');
}

static int encode_into(Buffer *b, const MelValue *v) {
    switch (v->kind) {
        case MEL_NULL: return buf_text(b, "null");
        case MEL_BOOL: return buf_text(b, v->as.boolean ? "true" : "false");
        case MEL_INT:
            if (buf_text(b, "{\"$int\":") != 0 || buf_json_string(b, v->as.text) != 0)
                return -1;
            return buf_byte(b, '}');
        case MEL_FLOAT: return buf_text(b, v->as.text);
        case MEL_STRING: return buf_json_string(b, v->as.text);
        case MEL_BYTES:
            if (buf_text(b, "{\"$bytes\":") != 0 || buf_json_string(b, v->as.text) != 0)
                return -1;
            return buf_byte(b, '}');
        case MEL_LIST:
            if (buf_byte(b, '[') != 0) return -1;
            for (size_t i = 0; i < v->as.list.count; i++) {
                if (i && buf_byte(b, ',') != 0) return -1;
                if (encode_into(b, v->as.list.items[i]) != 0) return -1;
            }
            return buf_byte(b, ']');
        case MEL_MAP:
            if (buf_text(b, "{\"$map\":{") != 0) return -1;
            for (size_t i = 0; i < v->as.map.count; i++) {
                if (i && buf_byte(b, ',') != 0) return -1;
                if (buf_json_string(b, v->as.map.keys[i]) != 0) return -1;
                if (buf_byte(b, ':') != 0) return -1;
                if (encode_into(b, v->as.map.values[i]) != 0) return -1;
            }
            return buf_text(b, "}}");
        case MEL_VARIANT:
            if (buf_text(b, "{\"$variant\":{") != 0) return -1;
            if (buf_text(b, "\"case\":") != 0 || buf_json_string(b, v->as.variant.case_name) != 0)
                return -1;
            if (buf_text(b, ",\"value\":") != 0) return -1;
            if (encode_into(b, v->as.variant.value) != 0) return -1;
            return buf_text(b, "}}");
        case MEL_OPTION:
        case MEL_OK:
        case MEL_ERR:
            if (buf_text(b, v->kind == MEL_OPTION ? "{\"$some\":" :
                         v->kind == MEL_OK ? "{\"$ok\":" : "{\"$err\":") != 0) return -1;
            if (encode_into(b, v->as.child) != 0) return -1;
            return buf_byte(b, '}');
        case MEL_HANDLE:
            if (buf_text(b, "{\"$handle\":{") != 0) return -1;
            if (buf_text(b, "\"id\":") != 0 || buf_json_string(b, v->as.handle.id) != 0) return -1;
            if (buf_text(b, ",\"resource\":") != 0 || buf_json_string(b, v->as.handle.resource) != 0)
                return -1;
            if (buf_text(b, ",\"borrow\":") != 0)
                return -1;
            if (buf_text(b, v->as.handle.borrow ? "true" : "false") != 0) return -1;
            return buf_text(b, "}}");
        case MEL_FN:
            if (buf_text(b, "{\"$fn\":") != 0 || buf_json_string(b, v->as.text) != 0)
                return -1;
            return buf_byte(b, '}');
    }
    return -1;
}

static int encode_result(const MelValue *value, char **out_json) {
    if (!value || !out_json) return -1;
    Buffer b = {0};
    if (encode_into(&b, value) != 0) {
        free(b.data);
        return -1;
    }
    *out_json = b.data;
    return 0;
}

int meld_encode(const MelValue *value, char **out_json) {
    if (!value || !out_json) return -1;
    if (value->wire) {
        *out_json = dup_str(value->wire);
        return *out_json ? 0 : -1;
    }
    return encode_result(value, out_json);
}

int meld_encode_canonical(const MelValue *value, char **out_json) {
    return encode_result(value, out_json);
}

/* ----------------------------- constructors ----------------------------- */

static MelValue *with_wire(MelValue *v) {
    if (!v) return NULL;
    Buffer b = {0};
    if (encode_into(&b, v) != 0) {
        free(b.data);
        free_value(v);
        return NULL;
    }
    v->wire = b.data;
    return v;
}

MelValue *meld_null(void) { return with_wire(new_value(MEL_NULL)); }
MelValue *meld_bool(int value) {
    MelValue *v = new_value(MEL_BOOL);
    if (v) v->as.boolean = value ? 1 : 0;
    return with_wire(v);
}
MelValue *meld_int(const char *digits) {
    MelValue *v = new_value(MEL_INT);
    if (v) v->as.text = dup_str(digits ? digits : "0");
    return with_wire(v);
}
MelValue *meld_float(const char *number) {
    MelValue *v = new_value(MEL_FLOAT);
    if (v) v->as.text = dup_str(number ? number : "0");
    return with_wire(v);
}
MelValue *meld_string(const char *text) {
    MelValue *v = new_value(MEL_STRING);
    if (v) v->as.text = dup_str(text ? text : "");
    return with_wire(v);
}
MelValue *meld_bytes(const char *b64) {
    MelValue *v = new_value(MEL_BYTES);
    if (v) v->as.text = dup_str(b64 ? b64 : "");
    return with_wire(v);
}
MelValue *meld_some(MelValue *child) {
    MelValue *v = new_value(MEL_OPTION);
    if (v) v->as.child = child;
    return with_wire(v);
}
MelValue *meld_ok(MelValue *child) {
    MelValue *v = new_value(MEL_OK);
    if (v) v->as.child = child;
    return with_wire(v);
}
MelValue *meld_err(MelValue *child) {
    MelValue *v = new_value(MEL_ERR);
    if (v) v->as.child = child;
    return with_wire(v);
}
MelValue *meld_handle(const char *id, const char *resource, int borrow) {
    MelValue *v = new_value(MEL_HANDLE);
    if (v) {
        v->as.handle.id = dup_str(id ? id : "");
        v->as.handle.resource = dup_str(resource ? resource : "");
        v->as.handle.borrow = borrow ? 1 : 0;
    }
    return with_wire(v);
}
MelValue *meld_fn(const char *target) {
    MelValue *v = new_value(MEL_FN);
    if (v) v->as.text = dup_str(target ? target : "");
    return with_wire(v);
}
