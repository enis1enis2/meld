#ifndef MELD_MARSHAL_H
#define MELD_MARSHAL_H

#include <stddef.h>

/* Native Meld value model for the C++ L2 spike. Numeric values stay decimal text
 * so arbitrary-precision ints never pass through a machine integer. */
typedef enum {
    MEL_NULL,
    MEL_BOOL,
    MEL_INT,
    MEL_FLOAT,
    MEL_STRING,
    MEL_BYTES,
    MEL_LIST,
    MEL_MAP,
    MEL_VARIANT,
    MEL_OPTION,
    MEL_OK,
    MEL_ERR,
    MEL_HANDLE,
    MEL_FN
} MelKind;

typedef struct MelValue MelValue;

struct MelValue {
    MelKind kind;
    /* Exact accepted wire text. meld_encode() returns this unchanged so both
     * legacy bare-decimal ints and spec $int ints round-trip byte-for-byte. */
    char *wire;
    union {
        int boolean;
        char *text;                 /* int, float, string, bytes, option/ok/err payload text, fn target */
        struct {
            MelValue **items;
            size_t count;
        } list;
        struct {
            char **keys;
            MelValue **values;
            size_t count;
        } map;
        struct {
            char *case_name;
            MelValue *value;
        } variant;
        MelValue *child;            /* some, ok, err */
        struct {
            char *id;
            char *resource;
            int borrow;
        } handle;
    } as;
};

/* 0 on success, -1 on malformed input. On failure *out is zero-initialized. */
int meld_decode(const char *json, MelValue *out);

/* malloc'd JSON text; caller frees. Preserves the exact decoded wire form. */
int meld_encode(const MelValue *value, char **out_json);

/* malloc'd canonical JSON text ($int form); caller frees. */
int meld_encode_canonical(const MelValue *value, char **out_json);

void meld_free(MelValue *value);

/* Constructors for values created by eval/export (wire == NULL). */
MelValue *meld_null(void);
MelValue *meld_bool(int value);
MelValue *meld_int(const char *digits);
MelValue *meld_float(const char *number);
MelValue *meld_string(const char *text);
MelValue *meld_bytes(const char *b64);
MelValue *meld_some(MelValue *child);
MelValue *meld_ok(MelValue *child);
MelValue *meld_err(MelValue *child);
MelValue *meld_handle(const char *id, const char *resource, int borrow);
MelValue *meld_fn(const char *target);

#endif
