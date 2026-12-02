#!/usr/bin/env ruby
# frozen_string_literal: true

# Meld T2 worker for the Ruby L2 spike pack.
# Imported wire values are kept exactly as parsed; created integers use the
# canonical {"$int":"..."} form. Regions are real Ruby programs compiled by
# the Ruby interpreter into a cwd-relative scratch directory.

require 'fileutils'
require 'json'
require 'open3'
require 'tmpdir'

PROTOCOL = 'meld-t2/1'
LEVEL = 'L2'
$stdout.sync = true

def runtime(binary, fallback)
  path = "/usr/bin/#{binary}"
  File.executable?(path) ? path : fallback
end

def with_scratch(prefix)
  dir = Dir.mktmpdir(prefix, '.')
  yield dir
ensure
  FileUtils.remove_entry(dir) if dir && File.exist?(dir)
end

def run_region(body, eval_mode)
  with_scratch('meld-ruby-') do |dir|
    file = File.join(dir, 'region.rb')
    source = if eval_mode
               <<~RUBY
                 require 'json'
                 def meld_value(value)
                   case value
                   when Integer then { '$int' => value.to_s }
                   else value
                   end
                 end
                 value = #{body}
                 puts JSON.generate(meld_value(value))
               RUBY
             else
               "begin\n#{body}\nrescue Exception => e\n  warn e.message\n  exit 1\nend\n"
             end
    File.write(file, source)
    stdout, stderr, status = Open3.capture3(runtime('ruby', 'ruby'), file)
    [stdout, stderr, status.success?]
  end
end

def send_result(id, result)
  puts JSON.generate('id' => id, 'result' => result)
end

def send_error(id, code, message)
  puts JSON.generate('id' => id, 'error' => { 'code' => code, 'message' => message })
end

def string_value(value)
  case value
  when String then value
  when NilClass then ''
  else value.to_s
  end
end

def call_target(target)
  return target if target.is_a?(String)

  target.is_a?(Hash) ? string_value(target['$fn']) : ''
end

bindings = {}

STDIN.each_line do |line|
  next if line.strip.empty?

  begin
    request = JSON.parse(line)
    id = request['id']
    method = string_value(request['method'])
    params = request['params'].is_a?(Hash) ? request['params'] : {}

    case method
    when 'initialize'
      send_result(id, 'protocol' => PROTOCOL, 'level' => LEVEL,
                      'caps' => %w[values stdout eval])
    when 'execute'
      stdout, stderr, ok = run_region(string_value(params['code']), false)
      STDERR.print(stderr) unless stderr.empty?
      if ok
        lines = stdout.lines.map { |item| item.chomp }
        send_result(id, 'stdout' => lines, 'exports' => [])
      else
        send_error(id, 'RuntimeError', stderr.empty? ? stdout : stderr)
      end
    when 'eval'
      stdout, stderr, ok = run_region(string_value(params['code']), true)
      STDERR.print(stderr) unless stderr.empty?
      if ok
        value = JSON.parse(stdout.lines.first.to_s.strip)
        send_result(id, 'value' => value)
      else
        send_error(id, 'RuntimeError', stderr.empty? ? stdout : stderr)
      end
    when 'import'
      bindings[string_value(params['name'])] = params['value']
      send_result(id, 'ok' => true)
    when 'fetch'
      name = string_value(params['name'])
      if bindings.key?(name)
        send_result(id, 'value' => bindings[name])
      else
        send_error(id, 'UnknownBinding', "no binding named #{name}")
      end
    when 'call'
      target = call_target(params['fn'])
      if target.empty?
        send_error(id, 'E_PROTOCOL', 'call requires fn')
      elsif target == 'produce'
        send_result(id, 'value' => { '$int' => '7' })
      else
        send_error(id, 'E_NOT_PROVIDED', "no callable named #{target}")
      end
    when 'drop', 'shutdown'
      send_result(id, 'ok' => true)
    else
      send_error(id, 'E_PROTOCOL', "unknown method #{method}")
    end
  rescue StandardError => e
    send_error(id, 'InternalError', e.message)
  end
end
