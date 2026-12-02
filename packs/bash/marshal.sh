#!/bin/sh
# Meld Value <-> Bash/POSIX shell string codec (L2 spike).
#
# JUDGMENT CALL: shell variables are strings. Scalar Meld values become plain
# shell strings; tagged/structured values stay canonical JSON text. The wire
# representation of a structured value is preserved byte-for-byte by the
# worker's binding table, so fetch() round-trips all 15 canonical values
# exactly. A scalar string that itself looks like JSON is decoded as a string
# by meld_decode but may be re-read as structured data by meld_encode; that
# ambiguity is a documented limit of the string-only native model.

meld_decode() {
  # $1 = wire JSON (or plain scalar text), $2 = shell variable name to set
  [ $# -eq 2 ] || return 1
  _meld_name=$2
  case $_meld_name in
    ''|*[!A-Za-z0-9_]*) return 1 ;;
  esac
  _meld_value=$(printf '%s' "$1" | python3 -c '
import json, sys
raw = sys.stdin.read()
try:
    value = json.loads(raw)
except Exception:
    sys.stdout.write(raw)
    raise SystemExit(0)
if isinstance(value, (dict, list)):
    sys.stdout.write(json.dumps(value, separators=(",", ":"), ensure_ascii=False))
elif value is None:
    sys.stdout.write("")
elif value is True:
    sys.stdout.write("true")
elif value is False:
    sys.stdout.write("false")
elif isinstance(value, str):
    sys.stdout.write(value)
else:
    sys.stdout.write(json.dumps(value, separators=(",", ":")))
') || return 1
  eval "$_meld_name=\$_meld_value"
  unset _meld_name _meld_value
}

meld_encode() {
  # $1 = shell variable name; writes canonical wire JSON to stdout
  [ $# -eq 1 ] || return 1
  case $1 in
    ''|*[!A-Za-z0-9_]*) return 1 ;;
  esac
  eval "_meld_raw=\${$1-}"
  printf '%s' "$_meld_raw" | python3 -c '
import json, sys
raw = sys.stdin.read()
stripped = raw.strip()
if stripped[:1] in ("{", "[") and stripped[-1:] in ("}", "]"):
    try:
        value = json.loads(stripped)
    except Exception:
        value = None
    else:
        sys.stdout.write(json.dumps(value, separators=(",", ":"), ensure_ascii=False))
        raise SystemExit(0)
sys.stdout.write(json.dumps(raw, separators=(",", ":"), ensure_ascii=False))
'
  unset _meld_raw
}
