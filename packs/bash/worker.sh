#!/bin/sh
# Meld T2 worker for Bash/POSIX shell, conformance level L2 (spike).
# Protocol: spec/t2-protocol.md. See README.md for judgment calls.
#
# JUDGMENT CALL: this is a POSIX sh script, but it uses python3's *standard
# library* (already present in the project environment, no installs) purely as
# a JSON/base64 line codec. Writing a correct JSON string decoder in portable
# sh is not practical; the executed language is still /bin/sh, and no
# third-party runtime, package or toolchain installation is needed.
set -u

PROTOCOL='meld-t2/1'
LEVEL='L2'
PACK_DIR=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
. "$PACK_DIR/marshal.sh"

tmpdir=$(mktemp -d) || exit 1
mkdir -p "$tmpdir/bindings" "$tmpdir/exports"
trap 'rm -rf "$tmpdir"' 0 1 2 3 15

# Decode one newline-delimited JSON request into seven base64 fields:
# id, method, code, region_id, protocol, name, value(JSON text).
# "-" means the empty string (base64 output never contains "-").
PY_DECODE='import base64,json,sys
r=json.loads(sys.stdin.readline())
p=r.get("params") or {}
enc=lambda v: base64.b64encode(str(v).encode("utf-8")).decode("ascii") or "-"
encjson=lambda v: base64.b64encode(json.dumps(v,separators=(",",":"),ensure_ascii=False).encode("utf-8")).decode("ascii") or "-"
print("\t".join([enc(r.get("id",0)),enc(r.get("method","")),enc(p.get("code","")),enc(p.get("region_id","")),enc(p.get("protocol","")),enc(p.get("name","")),encjson(p.get("value")),enc("value" in p)]))'

PY_ID='import base64,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
sys.stdout.write(str(int(rid) if rid.lstrip("-").isdigit() else rid))'

PY_DEC='import base64,sys
sys.stdout.write(base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "")'

PY_B64_FILE='import base64,sys
sys.stdout.write(base64.b64encode(open(sys.argv[1],"rb").read()).decode("ascii"))'

PY_B64_TEXT='import base64,sys
sys.stdout.write(base64.b64encode(sys.argv[1].encode("utf-8")).decode("ascii"))'

PY_EMIT_INIT='import base64,json,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
rid=int(rid) if rid.lstrip("-").isdigit() else rid
sys.stdout.write(json.dumps({"id":rid,"result":{"protocol":"meld-t2/1","level":"L2","caps":["values","stdout","eval"]}},separators=(",",":"))+"\n")'

PY_EMIT_EXEC='import base64,json,os,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
rid=int(rid) if rid.lstrip("-").isdigit() else rid
raw=open(sys.argv[2],"rb").read().decode("utf-8","replace")
exports=[]
for name in sorted(os.listdir(sys.argv[3])):
    path=os.path.join(sys.argv[3],name)
    if os.path.isfile(path):
        try:
            value=json.loads(open(path,encoding="utf-8").read())
        except Exception:
            continue
        exports.append({"name":name,"value":value})
sys.stdout.write(json.dumps({"id":rid,"result":{"stdout":raw.splitlines(),"exports":exports}},separators=(",",":"),ensure_ascii=False)+"\n")'

PY_EMIT_VALUE='import base64,json,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
rid=int(rid) if rid.lstrip("-").isdigit() else rid
value=json.loads(base64.b64decode(sys.argv[2]).decode("utf-8"))
sys.stdout.write(json.dumps({"id":rid,"result":{"value":value}},separators=(",",":"),ensure_ascii=False)+"\n")'

PY_EMIT_ERROR='import base64,json,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
rid=int(rid) if rid.lstrip("-").isdigit() else rid
code=base64.b64decode(sys.argv[2]).decode("utf-8")
msg=base64.b64decode(sys.argv[3]).decode("utf-8","replace")
region=base64.b64decode(sys.argv[4]).decode("utf-8") if sys.argv[4] != "-" else ""
sys.stdout.write(json.dumps({"id":rid,"error":{"code":code,"message":msg,"source":{"lang":"bash","region_id":region}}},separators=(",",":"),ensure_ascii=False)+"\n")'

PY_EMIT_OK='import base64,json,sys
rid=base64.b64decode(sys.argv[1]).decode("utf-8") if sys.argv[1] != "-" else "0"
rid=int(rid) if rid.lstrip("-").isdigit() else rid
sys.stdout.write(json.dumps({"id":rid,"result":{"ok":True}},separators=(",",":"))+"\n")'

# Arithmetic is evaluated through a tiny Python AST whitelist because
# dash and bash disagree about expanding a variable inside $((...)).
PY_ARITH='import ast,json,operator,sys
unary={ast.UAdd:operator.pos,ast.USub:operator.neg}
binary={ast.Add:operator.add,ast.Sub:operator.sub,ast.Mult:operator.mul,ast.Div:operator.truediv,ast.FloorDiv:operator.floordiv}
def calc(n):
  if isinstance(n,ast.Expression): return calc(n.body)
  if isinstance(n,ast.Constant) and isinstance(n.value,int) and not isinstance(n.value,bool): return n.value
  if isinstance(n,ast.UnaryOp) and type(n.op) in unary: return unary[type(n.op)](calc(n.operand))
  if isinstance(n,ast.BinOp) and type(n.op) in binary: return binary[type(n.op)](calc(n.left),calc(n.right))
  raise ValueError("unsupported arithmetic")
try:
  result=calc(ast.parse(sys.argv[1],mode="eval"))
except Exception:
  sys.exit(1)
sys.stdout.write(json.dumps(str(result),separators=(",",":")))'

dec() { python3 -c "$PY_DEC" "$1"; }
b64_file() { python3 -c "$PY_B64_FILE" "$1"; }
b64_text() { python3 -c "$PY_B64_TEXT" "$1"; }

emit_error() {
  # $1 id_b64, $2 code, $3 message_b64, $4 region_b64
  python3 -c "$PY_EMIT_ERROR" "$1" "$(b64_text "$2")" "$3" "$4"
}

emit_value() {
  # $1 id_b64, $2 canonical JSON text
  python3 -c "$PY_EMIT_VALUE" "$1" "$(b64_text "$2")"
}

json_string() {
  python3 -c 'import json,sys; sys.stdout.write(json.dumps(sys.argv[1],separators=(",",":"),ensure_ascii=False))' "$1"
}

valid_name() {
  case $1 in
    ''|*[!A-Za-z0-9_]*) return 1 ;;
    [0-9]*) return 1 ;;
    *) return 0 ;;
  esac
}

binding_path() { printf '%s/%s.json' "$tmpdir/bindings" "$1"; }
export_path() { printf '%s/%s.json' "$tmpdir/exports" "$1"; }

rebuild_bindenv() {
  : > "$tmpdir/bindenv"
  for path in "$tmpdir"/bindings/*.json; do
    [ -f "$path" ] || continue
    name=${path##*/}
    name=${name%.json}
    valid_name "$name" || continue
    raw=$(cat "$path")
    quoted=$(python3 -c 'import shlex,sys; print(shlex.quote(sys.argv[1]))' "$raw")
    printf '%s=%s\n' "$name" "$quoted" >> "$tmpdir/bindenv"
  done
}

PREFIX='. "$MELD_PACK_DIR/marshal.sh"
meld_export() { printf "%s" "$2" > "$MELD_EXPORT_DIR/$1.json"; }
'

tab=$(printf '\t')
while IFS= read -r line; do
  [ -n "$line" ] || continue
  fields=$(printf '%s\n' "$line" | python3 -c "$PY_DECODE" 2>"$tmpdir/codec.err")
  if [ -z "$fields" ]; then
    emit_error '-' 'E_PROTOCOL' "$(b64_file "$tmpdir/codec.err")" '-'
    continue
  fi

  old_ifs=$IFS
  IFS="$tab"
  set -- $fields
  IFS=$old_ifs

  id_b64=$1
  method=$(dec "$2")
  code=$(dec "$3")
  region_b64=$4
  region=$(dec "$4")
  protocol=$(dec "$5")
  name=$(dec "$6")
  value_json=$(dec "$7")
  has_value=$(dec "$8")

  case "$method" in
    initialize)
      if [ "$protocol" != "$PROTOCOL" ]; then
        emit_error "$id_b64" 'E_PROTOCOL' "$(b64_text "expected $PROTOCOL, got $protocol")" '-'
        break
      fi
      python3 -c "$PY_EMIT_INIT" "$id_b64"
      ;;
    execute)
      # Each region runs in a fresh shell with imported bindings injected as
      # shell variables; stdout is captured in order. meld_export publishes
      # named values back to the host through the exports directory.
      rebuild_bindenv
      : > "$tmpdir/out"
      : > "$tmpdir/err"
      script="$PREFIX$(cat "$tmpdir/bindenv")$code"
      MELD_PACK_DIR="$PACK_DIR" MELD_EXPORT_DIR="$tmpdir/exports" \
        sh -c "$script" </dev/null >"$tmpdir/out" 2>"$tmpdir/err"
      status=$?
      if [ "$status" -ne 0 ]; then
        if [ -s "$tmpdir/err" ]; then
          message_b64=$(b64_file "$tmpdir/err")
        else
          message_b64=$(b64_text "shell command exited with status $status")
        fi
        emit_error "$id_b64" 'RuntimeError' "$message_b64" "$region_b64"
      else
        python3 -c "$PY_EMIT_EXEC" "$id_b64" "$tmpdir/out" "$tmpdir/exports"
      fi
      ;;
    eval)
      if valid_name "$code" && [ -f "$(binding_path "$code")" ]; then
        emit_value "$id_b64" "$(cat "$(binding_path "$code")")"
      elif python3 -c "$PY_ARITH" "$code" > "$tmpdir/arith"; then
        emit_value "$id_b64" "$(cat "$tmpdir/arith")"
      else
        case $code in
          \"*\") _lit=${code#\"}; emit_value "$id_b64" "$(json_string "${_lit%\"}")" ;;
          \'*\') _lit=${code#\'}; emit_value "$id_b64" "$(json_string "${_lit%\'}")" ;;
          *) emit_error "$id_b64" 'E_EVAL' "$(b64_text "cannot evaluate $code at level $LEVEL")" "$region_b64" ;;
        esac
      fi
      ;;
    fetch)
      if valid_name "$name" && [ -f "$(binding_path "$name")" ]; then
        emit_value "$id_b64" "$(cat "$(binding_path "$name")")"
      else
        emit_error "$id_b64" 'E_NOT_FOUND' "$(b64_text "no binding named $name")" "$region_b64"
      fi
      ;;
    import)
      if ! valid_name "$name"; then
        emit_error "$id_b64" 'E_PROTOCOL' "$(b64_text "invalid binding name $name")" "$region_b64"
      elif [ "$has_value" != "True" ]; then
        emit_error "$id_b64" 'E_PROTOCOL' "$(b64_text "import requires a value")" "$region_b64"
      else
        printf '%s' "$value_json" > "$(binding_path "$name")"
        python3 -c "$PY_EMIT_OK" "$id_b64"
      fi
      ;;
    export)
      if valid_name "$name" && [ -f "$(export_path "$name")" ]; then
        emit_value "$id_b64" "$(cat "$(export_path "$name")")"
      elif valid_name "$name" && [ -f "$(binding_path "$name")" ]; then
        emit_value "$id_b64" "$(cat "$(binding_path "$name")")"
      else
        emit_error "$id_b64" 'E_NOT_FOUND' "$(b64_text "no export named $name")" "$region_b64"
      fi
      ;;
    shutdown)
      python3 -c "$PY_EMIT_OK" "$id_b64"
      break
      ;;
    *)
      emit_error "$id_b64" 'E_PROTOCOL' "$(b64_text "unknown method $method at level $LEVEL")" '-'
      ;;
  esac
done
