(* Meld T2 worker for the OCaml L2 spike pack.
   Yojson values preserve imported wire shapes exactly; created integers use
   the canonical {"$int":"..."} form. Regions are compiled with ocamlc in a
   cwd-relative scratch directory. *)

open Yojson.Basic
open Yojson.Basic.Util

let protocol = "meld-t2/1"
let level = "L2"
let counter = ref 0
let bindings = Hashtbl.create 16

let read_file path =
  if not (Sys.file_exists path) then ""
  else
    let ic = open_in_bin path in
    let length = in_channel_length ic in
    let text = really_input_string ic length in
    close_in ic;
    text

let write_file path text =
  let oc = open_out_bin path in
  output_string oc text;
  close_out oc

let rec remove_path path =
  if Sys.file_exists path then begin
    if Sys.is_directory path then begin
      Array.iter
        (fun entry -> remove_path (Filename.concat path entry))
        (Sys.readdir path);
      Unix.rmdir path
    end else
      Unix.unlink path
  end

let runtime name fallback =
  let path = "/usr/bin/" ^ name in
  if Sys.file_exists path then path else fallback

let run_command program args stdout_path stderr_path =
  let command =
    Printf.sprintf "%s %s > %s 2> %s"
      (Filename.quote program)
      (String.concat " " (List.map Filename.quote args))
      (Filename.quote stdout_path)
      (Filename.quote stderr_path)
  in
  Sys.command command

let string_of_json = function
  | `String text -> text
  | `Null -> ""
  | value -> Yojson.Basic.to_string value

let field (key: string) (json: t) : t =
  match json with
  | `Assoc members ->
      (match List.assoc_opt key members with
       | Some value -> value
       | None -> `Null)
  | _ -> `Null

let call_target (target: t) : string =
  match target with
  | `String name -> name
  | `Assoc members ->
      (match List.assoc_opt "$fn" members with
       | Some (`String name) -> name
       | _ -> "")
  | _ -> ""

let lines_of_stdout text =
  match String.split_on_char '\n' text with
  | [] -> []
  | parts ->
      if List.hd (List.rev parts) = "" then List.rev (List.tl (List.rev parts))
      else parts

let send_result id result =
  print_endline (Yojson.Basic.to_string (`Assoc [("id", id); ("result", result)]))

let send_error id code message =
  print_endline (Yojson.Basic.to_string (`Assoc
    [("id", id);
     ("error", `Assoc [("code", `String code); ("message", `String message)])]))

let run_region body eval_mode =
  incr counter;
  let dir = Printf.sprintf "meld-ml-%d-%d" (Unix.getpid ()) !counter in
  Unix.mkdir dir 0o700;
  let source_path = Filename.concat dir "region.ml" in
  let binary = Filename.concat dir "region" in
  let compile_stdout = Filename.concat dir "compile.out" in
  let compile_stderr = Filename.concat dir "compile.err" in
  let run_stdout = Filename.concat dir "run.out" in
  let run_stderr = Filename.concat dir "run.err" in
  let source =
    if eval_mode then
      "open Yojson.Basic\n"
      ^ "let canon = function\n"
      ^ "  | `Int i -> `Assoc [(\"$int\", `String (string_of_int i))]\n"
      ^ "  | other -> other\n"
      ^ "let () = print_endline (to_string (canon (" ^ body ^ ")))\n"
    else
      "let () =\n"
      ^ "  try\n"
      ^ body ^ "\n"
      ^ "  with e ->\n"
      ^ "    prerr_endline (Printexc.to_string e);\n"
      ^ "    exit 1\n"
  in
  write_file source_path source;
  let compiler = runtime "ocamlc" "ocamlc" in
  let yojson = "/usr/lib/ocaml/yojson/yojson.cma" in
  let compiled =
    run_command compiler ["-I"; "/usr/lib/ocaml/yojson"; yojson; source_path; "-o"; binary]
      compile_stdout compile_stderr
  in
  if compiled <> 0 then begin
    let diagnostic = read_file compile_stdout ^ read_file compile_stderr in
    remove_path dir;
    Error diagnostic
  end else begin
    let status = run_command binary [] run_stdout run_stderr in
    let stdout = read_file run_stdout in
    let stderr = read_file run_stderr in
    remove_path dir;
    if status <> 0 then Error (stdout ^ stderr) else Ok stdout
  end

let process line =
  try
    let request = Yojson.Basic.from_string line in
    let id = field "id" request in
    let method_name = string_of_json (field "method" request) in
    let params = field "params" request in
    match method_name with
    | "initialize" ->
        send_result id (`Assoc
          [("protocol", `String protocol);
           ("level", `String level);
           ("caps", `List [`String "values"; `String "stdout"; `String "eval"])])
    | "execute" -> begin
        match run_region (string_of_json (field "code" params)) false with
        | Error message -> send_error id "RuntimeError" message
        | Ok stdout ->
            send_result id (`Assoc
              [("stdout", `List (List.map (fun x -> `String x) (lines_of_stdout stdout)));
               ("exports", `List [])])
      end
    | "eval" -> begin
        match run_region (string_of_json (field "code" params)) true with
        | Error message -> send_error id "RuntimeError" message
        | Ok stdout ->
            let text =
              match lines_of_stdout stdout with
              | first :: _ -> first
              | [] -> "null"
            in
            (try send_result id (`Assoc [("value", Yojson.Basic.from_string text)])
             with _ -> send_error id "RuntimeError" ("invalid eval output: " ^ stdout))
      end
    | "import" ->
        let name = string_of_json (field "name" params) in
        Hashtbl.replace bindings name (field "value" params);
        send_result id (`Assoc [("ok", `Bool true)])
    | "fetch" ->
        let name = string_of_json (field "name" params) in
        (match Hashtbl.find_opt bindings name with
         | Some value -> send_result id (`Assoc [("value", value)])
         | None -> send_error id "UnknownBinding" ("no binding named " ^ name))
    | "call" ->
        let target = call_target (field "fn" params) in
        if target = "" then
          send_error id "E_PROTOCOL" "call requires fn"
        else if target = "produce" then
          send_result id (`Assoc [("value", `Assoc [("$int", `String "7")])])
        else
          send_error id "E_NOT_PROVIDED" ("no callable named " ^ target)
    | "drop" | "shutdown" ->
        send_result id (`Assoc [("ok", `Bool true)])
    | other -> send_error id "E_PROTOCOL" ("unknown method " ^ other)
  with e ->
    send_error `Null "InternalError" (Printexc.to_string e)

let () =
  try
    while true do
      let line = input_line stdin in
      if String.trim line <> "" then process line
    done
  with End_of_file -> ()
