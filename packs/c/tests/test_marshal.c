/* Generated vector table: legacy plan set + spec $int set. */
#include "marshal.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static const char *CASES[] = {
    "null",
    "true",
    "\"42\"",
    "\"123456789012345678901234567890\"",
    "1.5",
    "\"hello\"",
    "{\"$bytes\":\"AAH+\"}",
    "[\"1\",\"2\",\"3\"]",
    "{\"$map\":{\"a\":\"7\",\"b\":\"hello\"}}",
    "{\"$variant\":{\"case\":\"some\",\"value\":\"1\"}}",
    "{\"$some\":\"5\"}",
    "{\"$ok\":\"6\"}",
    "{\"$err\":\"bad\"}",
    "{\"$handle\":{\"id\":\"h1\",\"resource\":\"Db\",\"borrow\":true}}",
    "{\"$fn\":\"r0:produce\"}",
    "null",
    "true",
    "{\"$int\":\"42\"}",
    "{\"$int\":\"123456789012345678901234567890\"}",
    "1.5",
    "\"hello\"",
    "{\"$bytes\":\"AAH+\"}",
    "[{\"$int\":\"1\"},{\"$int\":\"2\"},{\"$int\":\"3\"}]",
    "{\"$map\":{\"a\":{\"$int\":\"7\"},\"b\":\"hello\"}}",
    "{\"$variant\":{\"case\":\"some\",\"value\":{\"$int\":\"1\"}}}",
    "{\"$some\":{\"$int\":\"5\"}}",
    "{\"$ok\":{\"$int\":\"6\"}}",
    "{\"$err\":\"bad\"}",
    "{\"$handle\":{\"id\":\"h1\",\"resource\":\"Db\",\"borrow\":true}}",
    "{\"$fn\":\"r0:produce\"}",
};
static const size_t CASE_COUNT = sizeof(CASES) / sizeof(CASES[0]);

int main(void) {
    for (size_t i = 0; i < CASE_COUNT; i++) {
        MelValue value;
        char *out = NULL;
        if (meld_decode(CASES[i], &value) != 0) {
            fprintf(stderr, "decode failed: %s\n", CASES[i]);
            return 1;
        }
        if (meld_encode(&value, &out) != 0) {
            fprintf(stderr, "encode failed: %s\n", CASES[i]);
            meld_free(&value);
            return 1;
        }
        if (strcmp(out, CASES[i]) != 0) {
            fprintf(stderr, "mismatch\n  want: %s\n  got:  %s\n", CASES[i], out);
            free(out);
            meld_free(&value);
            return 1;
        }
        free(out);
        meld_free(&value);
    }
    printf("marshal: %zu vectors ok\n", CASE_COUNT);
    return 0;
}
