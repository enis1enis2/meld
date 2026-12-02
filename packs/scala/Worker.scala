import java.io._
import scala.collection.mutable
import scala.sys.process._

object Worker {
  type JMap = mutable.LinkedHashMap[String, Any]

  def obj(): JMap = mutable.LinkedHashMap[String, Any]()

  def quote(s: String): String = {
    val b = new StringBuilder("\"")
    s.foreach {
      case '"' => b.append("\\\"")
      case '\\' => b.append("\\\\")
      case '\n' => b.append("\\n")
      case '\r' => b.append("\\r")
      case '\t' => b.append("\\t")
      case c if c < 0x20 => b.append(f"\\u${c.toInt}%04x")
      case c => b.append(c)
    }
    b.append('"').toString
  }

  def stringify(value: Any): String = value match {
    case null => "null"
    case b: Boolean => b.toString
    case n: Number => n.toString
    case s: String => quote(s)
    case m: scala.collection.Map[_, _] =>
      m.map { case (k, v) => quote(String.valueOf(k)) + ":" + stringify(v) }.mkString("{", ",", "}")
    case xs: scala.collection.Seq[_] => xs.map(stringify).mkString("[", ",", "]")
    case other => quote(String.valueOf(other))
  }

  class Parser(text: String) {
    private var pos = 0
    private def ws(): Unit = while (pos < text.length && text.charAt(pos).isWhitespace) pos += 1
    private def peek(): Char = { ws(); if (pos < text.length) text.charAt(pos) else 0.toChar }
    private def take(): Char = { val c = text.charAt(pos); pos += 1; c }
    private def expect(word: String): Unit = {
      if (!text.startsWith(word, pos)) throw new RuntimeException("invalid JSON token")
      pos += word.length
    }
    def value(): Any = peek() match {
      case '{' => mapValue()
      case '[' => arrayValue()
      case '"' => stringValue()
      case 't' => expect("true"); true
      case 'f' => expect("false"); false
      case 'n' => expect("null"); null
      case _ => numberValue()
    }
    private def mapValue(): JMap = {
      val map = obj()
      take()
      if (peek() == '}') { take(); return map }
      while (true) {
        val key = stringValue()
        if (peek() != ':') throw new RuntimeException("expected ':'")
        take()
        map.put(key, value())
        peek() match {
          case ',' => take()
          case '}' => take(); return map
          case _ => throw new RuntimeException("expected '}'")
        }
      }
      map
    }
    private def arrayValue(): Seq[Any] = {
      val list = mutable.ArrayBuffer[Any]()
      take()
      if (peek() == ']') { take(); return list }
      while (true) {
        list += value()
        peek() match {
          case ',' => take()
          case ']' => take(); return list
          case _ => throw new RuntimeException("expected ']'")
        }
      }
      list
    }
    private def stringValue(): String = {
      if (peek() != '"') throw new RuntimeException("expected string")
      take()
      val b = new StringBuilder
      while (pos < text.length) {
        val c = take()
        if (c == '"') return b.toString
        if (c != '\\') b.append(c)
        else take() match {
          case 'u' => b.append(Integer.parseInt(text.substring(pos, pos + 4), 16).toChar); pos += 4
          case 'n' => b.append('\n')
          case 'r' => b.append('\r')
          case 't' => b.append('\t')
          case 'b' => b.append('\b')
          case 'f' => b.append('\f')
          case e => b.append(e)
        }
      }
      throw new RuntimeException("unterminated string")
    }
    private def numberValue(): Any = {
      val start = pos
      while (pos < text.length && "-+.eE0123456789".indexOf(text.charAt(pos)) >= 0) pos += 1
      text.substring(start, pos).toDouble
    }
  }

  def parse(text: String): Any = {
    val p = new Parser(text)
    val value = p.value()
    value
  }

  class WorkerError(val code: String, message: String) extends Exception(message)

  val namespace = obj()
  val seven = obj()
  seven.put("$int", "7")
  namespace.put("produce", seven)

  def scratchBase(): File = if (new File("/mnt/data").exists) new File("/mnt/data") else new File(System.getProperty("java.io.tmpdir"))

  def capture(command: Seq[String]): (Int, String, String) = {
    val stdout = new ByteArrayOutputStream
    val stderr = new StringBuilder
    val logger = ProcessLogger(_ => (), line => stderr.append(line).append('\n'))
    val exit = command.#>(stdout).!(logger)
    (exit, stdout.toString("UTF-8"), stderr.toString)
  }

  def runScript(body: String): String = {
    // Use a cwd-relative scratch dir: chroot wrappers preserve $PWD, so the
    // compiler and runtime see the same path view as this worker.
    val dir = java.nio.file.Files.createTempDirectory(new File(".").toPath, "meld-scala-").toFile
    try {
      val file = new File(dir, "Region.scala")
      val writer = new PrintWriter(file, "UTF-8")
      writer.write("object Region { def main(args: Array[String]): Unit = {\n" + body + "\n} }\n")
      writer.close()
      // This worker may already run inside the chroot used by the Scala
      // launcher; call absolute binaries there instead of nesting wrappers.
      val scalacCmd = if (new File("/usr/bin/scalac").exists) "/usr/bin/scalac" else "scalac"
      val javaCmd = if (new File("/usr/bin/java").exists) "/usr/bin/java" else "java"
      val compiled = capture(Seq(scalacCmd, "-d", dir.getAbsolutePath, file.getAbsolutePath))
      if (compiled._1 != 0) throw new WorkerError("RuntimeError", (compiled._2 + compiled._3).trim)
      val classpath = dir.getAbsolutePath + ":/usr/share/scala/lib/scala-library.jar"
      val ran = capture(Seq(javaCmd, "-cp", classpath, "Region"))
      if (ran._1 != 0) throw new WorkerError("RuntimeError", (ran._2 + ran._3).trim)
      ran._2
    } finally {
      def delete(f: File): Unit = {
        if (f.isDirectory) Option(f.listFiles).foreach(_.foreach(delete))
        f.delete()
      }
      delete(dir)
    }
  }

  def lines(text: String): Seq[String] = text.split("\\R").filter(_.nonEmpty).toSeq

  def dispatch(method: String, params: JMap): Any = method match {
    case "initialize" =>
      if (params.get("protocol") != Some("meld-t2/1")) throw new WorkerError("E_PROTOCOL", "bad protocol")
      val reply = obj(); reply.put("protocol", "meld-t2/1"); reply.put("level", "L2")
      reply.put("caps", Seq("values", "stdout", "eval")); reply
    case "execute" =>
      val code = String.valueOf(params.getOrElse("code", ""))
      val reply = obj(); reply.put("stdout", lines(runScript(code))); reply.put("exports", Seq.empty[Any]); reply
    case "eval" =>
      val code = String.valueOf(params.getOrElse("code", "null"))
      val script = "val __v: Any = (" + code + ")\n" +
        "def __esc(s: String) = s.replace(\"\\\\\", \"\\\\\\\\\").replace(\"\\\"\", \"\\\\\\\"\")\n" +
        "__v match { case n: Double => print(n); case n: Float => print(n); case n: Number => print(\"{\\\"$int\\\":\\\"\" + n + \"\\\"}\"); case s: String => print(\"\\\"\" + __esc(s) + \"\\\"\"); case other => print(other) }\n"
      val reply = obj(); reply.put("value", parse(runScript(script).trim)); reply
    case "import" =>
      namespace.put(String.valueOf(params.getOrElse("name", "")), params.getOrElse("value", null))
      val reply = obj(); reply.put("ok", true); reply
    case "fetch" =>
      val name = String.valueOf(params.getOrElse("name", ""))
      if (!namespace.contains(name)) throw new WorkerError("UnknownBinding", "no binding named " + name)
      val reply = obj(); reply.put("value", namespace(name)); reply
    case "call" =>
      val target = params.getOrElse("fn", null)
      val name = target match {
        case m: scala.collection.Map[_, _] =>
          val typed = m.asInstanceOf[scala.collection.Map[String, Any]]
          String.valueOf(typed.get("$fn").orNull)
        case other => String.valueOf(other)
      }
      if (!namespace.contains(name)) throw new WorkerError("TypeMismatch", name + " is not callable")
      val reply = obj(); reply.put("value", namespace(name)); reply
    case "drop" => val reply = obj(); reply.put("ok", true); reply
    case "shutdown" => val reply = obj(); reply.put("ok", true); reply
    case other => throw new WorkerError("E_PROTOCOL", "unknown method " + other)
  }

  def main(args: Array[String]): Unit = {
    val reader = new BufferedReader(new InputStreamReader(System.in, "UTF-8"))
    var line = reader.readLine()
    while (line != null) {
      if (line.trim.nonEmpty) {
        var id: Any = 0
        try {
          val request = parse(line).asInstanceOf[JMap]
          id = request.getOrElse("id", 0)
          val params = request.get("params") match {
            case Some(m: JMap) => m
            case _ => obj()
          }
          val reply = obj(); reply.put("id", id); reply.put("result", dispatch(String.valueOf(request.get("method").orNull), params))
          println(stringify(reply))
        } catch {
          case e: WorkerError =>
            val reply = obj(); reply.put("id", id)
            val error = obj(); error.put("code", e.code); error.put("message", e.getMessage)
            reply.put("error", error); println(stringify(reply))
          case e: Exception =>
            val reply = obj(); reply.put("id", id)
            val error = obj(); error.put("code", "InternalError"); error.put("message", String.valueOf(e.getMessage))
            reply.put("error", error); println(stringify(reply))
        }
        System.out.flush()
      }
      line = reader.readLine()
    }
  }
}
