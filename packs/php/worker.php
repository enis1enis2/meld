<?php
// Meld T2 worker for the PHP L2 spike pack.
// Imported wire values are kept exactly as decoded; created integers use the
// canonical {"$int":"..."} form. Regions are real PHP programs run in a
// cwd-relative scratch directory.

const PROTOCOL = 'meld-t2/1';
const LEVEL = 'L2';

function meld_runtime(string $binary, string $fallback): string
{
    $path = '/usr/bin/' . $binary;
    return is_executable($path) ? $path : $fallback;
}

function meld_scratch(string $prefix): string
{
    $dir = getcwd() . '/' . $prefix . '-' . bin2hex(random_bytes(8));
    if (!mkdir($dir, 0700, true)) {
        throw new RuntimeException('cannot create scratch directory');
    }
    return $dir;
}

function meld_remove(string $path): void
{
    if (is_dir($path)) {
        foreach (scandir($path) as $entry) {
            if ($entry === '.' || $entry === '..') {
                continue;
            }
            meld_remove($path . '/' . $entry);
        }
        rmdir($path);
    } elseif (file_exists($path)) {
        unlink($path);
    }
}

function meld_read(string $path): string
{
    return file_exists($path) ? (string) file_get_contents($path) : '';
}

function meld_run_region(string $body, bool $evalMode): array
{
    $dir = meld_scratch('meld-php-');
    try {
        $file = $dir . '/region.php';
        if ($evalMode) {
            $source = "<?php\n"
                . "function meld_value(\$value) {\n"
                . "  if (is_int(\$value)) { return ['\$int' => (string) \$value]; }\n"
                . "  return \$value;\n"
                . "}\n"
                . "\$value = " . $body . ";\n"
                . "echo json_encode(meld_value(\$value), JSON_UNESCAPED_SLASHES);\n";
        } else {
            $source = "<?php\ntry {\n" . $body
                . "\n} catch (Throwable \$e) {\n"
                . "  fwrite(STDERR, \$e->getMessage());\n"
                . "  exit(1);\n}\n";
        }
        file_put_contents($file, $source);

        $stdoutPath = $dir . '/stdout';
        $stderrPath = $dir . '/stderr';
        $command = [meld_runtime('php', 'php'), $file];
        $descriptors = [
            1 => ['file', $stdoutPath, 'w'],
            2 => ['file', $stderrPath, 'w'],
        ];
        $process = proc_open($command, $descriptors, $pipes);
        if (!is_resource($process)) {
            throw new RuntimeException('cannot start region process');
        }
        $exitCode = proc_close($process);
        $stdout = meld_read($stdoutPath);
        $stderr = meld_read($stderrPath);
        return [$stdout, $stderr, $exitCode === 0];
    } finally {
        meld_remove($dir);
    }
}

function meld_send(int|float|string|null $id, array $payload): void
{
    echo json_encode(['id' => $id, 'result' => $payload], JSON_UNESCAPED_SLASHES), "\n";
}

function meld_send_error(int|float|string|null $id, string $code, string $message): void
{
    echo json_encode([
        'id' => $id,
        'error' => ['code' => $code, 'message' => $message],
    ], JSON_UNESCAPED_SLASHES), "\n";
}

function meld_string(mixed $value): string
{
    if (is_string($value)) {
        return $value;
    }
    if ($value === null) {
        return '';
    }
    if (is_scalar($value)) {
        return (string) $value;
    }
    return '';
}

function meld_call_target(mixed $target): string
{
    if (is_array($target)) {
        return meld_string($target['$fn'] ?? '');
    }
    return meld_string($target);
}

$bindings = [];
while (($line = fgets(STDIN)) !== false) {
    if (trim($line) === '') {
        continue;
    }
    $id = null;
    try {
        $request = json_decode($line, true);
        if (!is_array($request)) {
            throw new RuntimeException('invalid JSON request');
        }
        $id = $request['id'] ?? null;
        $method = meld_string($request['method'] ?? '');
        $params = is_array($request['params'] ?? null) ? $request['params'] : [];

        switch ($method) {
            case 'initialize':
                meld_send($id, [
                    'protocol' => PROTOCOL,
                    'level' => LEVEL,
                    'caps' => ['values', 'stdout', 'eval'],
                ]);
                break;
            case 'execute':
                [$stdout, $stderr, $ok] = meld_run_region(meld_string($params['code'] ?? ''), false);
                if ($stderr !== '') {
                    fwrite(STDERR, $stderr);
                }
                if (!$ok) {
                    meld_send_error($id, 'RuntimeError', $stderr !== '' ? $stderr : $stdout);
                    break;
                }
                $lines = $stdout === '' ? [] : explode("\n", rtrim($stdout, "\n"));
                meld_send($id, ['stdout' => $lines, 'exports' => []]);
                break;
            case 'eval':
                [$stdout, $stderr, $ok] = meld_run_region(meld_string($params['code'] ?? ''), true);
                if ($stderr !== '') {
                    fwrite(STDERR, $stderr);
                }
                if (!$ok) {
                    meld_send_error($id, 'RuntimeError', $stderr !== '' ? $stderr : $stdout);
                    break;
                }
                meld_send($id, ['value' => json_decode($stdout, true)]);
                break;
            case 'import':
                $bindings[meld_string($params['name'] ?? '')] = $params['value'] ?? null;
                meld_send($id, ['ok' => true]);
                break;
            case 'fetch':
                $name = meld_string($params['name'] ?? '');
                if (array_key_exists($name, $bindings)) {
                    meld_send($id, ['value' => $bindings[$name]]);
                } else {
                    meld_send_error($id, 'UnknownBinding', 'no binding named ' . $name);
                }
                break;
            case 'call':
                $target = meld_call_target($params['fn'] ?? null);
                if ($target === '') {
                    meld_send_error($id, 'E_PROTOCOL', 'call requires fn');
                } elseif ($target === 'produce') {
                    meld_send($id, ['value' => ['$int' => '7']]);
                } else {
                    meld_send_error($id, 'E_NOT_PROVIDED', 'no callable named ' . $target);
                }
                break;
            case 'drop':
            case 'shutdown':
                meld_send($id, ['ok' => true]);
                break;
            default:
                meld_send_error($id, 'E_PROTOCOL', 'unknown method ' . $method);
        }
    } catch (Throwable $e) {
        meld_send_error($id, 'InternalError', $e->getMessage());
    }
}
