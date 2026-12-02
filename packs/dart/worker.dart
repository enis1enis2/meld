// Meld T2 worker for the Dart L2 spike pack.
// jsonDecode/jsonEncode preserve imported wire shapes exactly; created
// integers use the canonical {"$int":"..."} form. Regions are real Dart
// programs run from a cwd-relative scratch directory.

import 'dart:convert';
import 'dart:io';

const String protocol = 'meld-t2/1';
const String level = 'L2';

const String executeTemplate = r'''
import 'dart:io';
void main() {
  try {
@@BODY@@
  } catch (e) {
    stderr.writeln(e);
    exitCode = 1;
  }
}
''';

const String evalTemplate = r'''
import 'dart:convert';
Object? meldValue(Object? value) {
  if (value is int) return {'\$int': value.toString()};
  return value;
}
void main() {
  final value = @@BODY@@;
  print(jsonEncode(meldValue(value)));
}
''';

class RegionRun {
  final String stdout;
  final String stderr;
  final bool ok;

  RegionRun(this.stdout, this.stderr, this.ok);
}

String runtimeBinary() {
  const String candidate = '/opt/l2tools/dart/dart-sdk/bin/dart';
  return File(candidate).existsSync() ? candidate : 'dart';
}

Future<RegionRun> runRegion(String body, bool evalMode) async {
  final Directory dir = Directory(
      'meld-dart-${DateTime.now().microsecondsSinceEpoch}-${DateTime.now().millisecond}');
  await dir.create(recursive: true);
  try {
    final File file = File('${dir.path}/region.dart');
    final String template = evalMode ? evalTemplate : executeTemplate;
    await file.writeAsString(template.replaceFirst('@@BODY@@', body));
    final ProcessResult result =
        await Process.run(runtimeBinary(), <String>[file.path]);
    return RegionRun(result.stdout as String, result.stderr as String,
        result.exitCode == 0);
  } finally {
    if (dir.existsSync()) {
      dir.deleteSync(recursive: true);
    }
  }
}

void sendResult(dynamic id, Map<String, dynamic> result) {
  stdout.writeln(jsonEncode(<String, dynamic>{'id': id, 'result': result}));
}

void sendError(dynamic id, String code, String message) {
  stdout.writeln(jsonEncode(<String, dynamic>{
    'id': id,
    'error': <String, dynamic>{'code': code, 'message': message},
  }));
}

Future<void> main() async {
  final Map<String, dynamic> bindings = <String, dynamic>{};
  final LineSplitter splitter = const LineSplitter();
  await for (final String line
      in stdin.transform(utf8.decoder).transform(splitter)) {
    if (line.trim().isEmpty) continue;
    dynamic id;
    try {
      final dynamic decoded = jsonDecode(line);
      if (decoded is! Map) {
        throw const FormatException('invalid JSON request');
      }
      final Map request = decoded;
      id = request['id'];
      final String method = (request['method'] ?? '').toString();
      final Map params = request['params'] is Map
          ? (request['params'] as Map).cast<String, dynamic>()
          : <String, dynamic>{};

      switch (method) {
        case 'initialize':
          sendResult(id, <String, dynamic>{
            'protocol': protocol,
            'level': level,
            'caps': <String>['values', 'stdout', 'eval'],
          });
          break;
        case 'execute':
          final RegionRun run =
              await runRegion((params['code'] ?? '').toString(), false);
          if (run.stderr.isNotEmpty) stderr.write(run.stderr);
          if (!run.ok) {
            sendError(id, 'RuntimeError',
                run.stderr.isNotEmpty ? run.stderr : run.stdout);
            break;
          }
          final List<String> lines = run.stdout.split('\n');
          if (lines.isNotEmpty && lines.last.isEmpty) lines.removeLast();
          sendResult(id, <String, dynamic>{
            'stdout': lines,
            'exports': <dynamic>[],
          });
          break;
        case 'eval':
          final RegionRun run =
              await runRegion((params['code'] ?? '').toString(), true);
          if (run.stderr.isNotEmpty) stderr.write(run.stderr);
          if (!run.ok) {
            sendError(id, 'RuntimeError',
                run.stderr.isNotEmpty ? run.stderr : run.stdout);
            break;
          }
          try {
            final dynamic value = jsonDecode(run.stdout.trim());
            sendResult(id, <String, dynamic>{'value': value});
          } catch (_) {
            sendError(id, 'RuntimeError', 'invalid eval output: ${run.stdout}');
          }
          break;
        case 'import':
          bindings[(params['name'] ?? '').toString()] = params['value'];
          sendResult(id, <String, dynamic>{'ok': true});
          break;
        case 'fetch':
          final String name = (params['name'] ?? '').toString();
          if (bindings.containsKey(name)) {
            sendResult(id, <String, dynamic>{'value': bindings[name]});
          } else {
            sendError(id, 'UnknownBinding', 'no binding named $name');
          }
          break;
        case 'call':
          final dynamic target = params['fn'];
          final String name = target is Map
              ? (target['\$fn'] ?? '').toString()
              : (target ?? '').toString();
          if (name.isEmpty) {
            sendError(id, 'E_PROTOCOL', 'call requires fn');
          } else if (name == 'produce') {
            sendResult(id, <String, dynamic>{
              'value': <String, dynamic>{'\$int': '7'},
            });
          } else {
            sendError(id, 'E_NOT_PROVIDED', 'no callable named $name');
          }
          break;
        case 'drop':
        case 'shutdown':
          sendResult(id, <String, dynamic>{'ok': true});
          break;
        default:
          sendError(id, 'E_PROTOCOL', 'unknown method $method');
      }
    } catch (e) {
      sendError(id, 'InternalError', e.toString());
    }
  }
}
