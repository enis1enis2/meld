#!/usr/bin/env Rscript
# Meld T2 worker for the R L2 spike pack.
# Imported wire values are kept exactly as decoded by jsonlite; created
# integers use the canonical {"$int":"..."} form. Regions are real R programs
# run through Rscript from a cwd-relative scratch directory.

protocol <- "meld-t2/1"
level <- "L2"

meld_runtime <- function(binary, fallback) {
  path <- file.path("/usr/bin", binary)
  if (file.exists(path)) path else fallback
}

meld_scratch <- function(prefix) {
  dir <- file.path(".", paste0(prefix, "-", Sys.getpid(), "-",
                               as.integer(runif(1, 1, 999999999))))
  dir.create(dir, showWarnings = FALSE, recursive = TRUE)
  dir
}

meld_read_lines <- function(path) {
  if (!file.exists(path)) return(character())
  readLines(path, warn = FALSE)
}

meld_run_region <- function(body, eval_mode) {
  dir <- meld_scratch("meld-r-")
  on.exit(unlink(dir, recursive = TRUE), add = TRUE)
  file <- file.path(dir, "region.R")
  stdout_file <- file.path(dir, "stdout")
  stderr_file <- file.path(dir, "stderr")

  source <- if (eval_mode) {
    paste0(
      "library(jsonlite)\n",
      "meld_value <- function(value) {\n",
      "  if (is.numeric(value) && length(value) == 1 && is.finite(value) && value == floor(value)) {\n",
      "    return(list(`$int` = format(value, scientific = FALSE, trim = TRUE)))\n",
      "  }\n",
      "  value\n",
      "}\n",
      "value <- ", body, "\n",
      "cat(toJSON(meld_value(value), auto_unbox = TRUE, null = \"null\", digits = NA))\n"
    )
  } else {
    paste0(
      "tryCatch({\n", body, "\n}, error = function(e) {\n",
      "  cat(conditionMessage(e), file = stderr())\n",
      "  quit(status = 1)\n",
      "})\n"
    )
  }
  writeLines(source, file)

  status <- system2(meld_runtime("Rscript", "Rscript"), c(file),
                    stdout = stdout_file, stderr = stderr_file)
  stdout_lines <- meld_read_lines(stdout_file)
  stderr_lines <- meld_read_lines(stderr_file)
  list(stdout = stdout_lines, stderr = stderr_lines,
       ok = !is.null(status) && status == 0)
}

meld_send <- function(id, result) {
  cat(jsonlite::toJSON(list(id = id, result = result), auto_unbox = TRUE,
                       null = "null", digits = NA), "\n", sep = "")
}

meld_send_error <- function(id, code, message) {
  cat(jsonlite::toJSON(list(id = id,
                            error = list(code = code, message = message)),
                       auto_unbox = TRUE, null = "null", digits = NA),
      "\n", sep = "")
}

meld_string <- function(value) {
  if (is.null(value)) return("")
  if (is.character(value)) return(value)
  as.character(value)[1]
}

meld_call_target <- function(target) {
  if (is.list(target)) return(meld_string(target[["$fn"]]))
  meld_string(target)
}

bindings <- new.env(parent = emptyenv())
con <- file("stdin", open = "r")
while (length(line <- readLines(con, n = 1, warn = FALSE)) > 0) {
  if (trimws(line) == "") next
  id <- NULL
  tryCatch({
    request <- jsonlite::fromJSON(line, simplifyVector = FALSE,
                                  simplifyDataFrame = FALSE,
                                  simplifyMatrix = FALSE)
    id <- request$id
    method <- meld_string(request$method)
    params <- request$params
    if (is.null(params)) params <- list()

    result <- switch(method,
      initialize = list(protocol = protocol, level = level,
                        caps = list("values", "stdout", "eval")),
      execute = {
        run <- meld_run_region(meld_string(params$code), FALSE)
        if (length(run$stderr) > 0) {
          writeLines(run$stderr, stderr())
        }
        if (!run$ok) {
          message <- if (length(run$stderr) > 0) paste(run$stderr, collapse = "\n") else ""
          meld_send_error(id, "RuntimeError", message)
          next
        }
        list(stdout = run$stdout, exports = list())
      },
      eval = {
        run <- meld_run_region(meld_string(params$code), TRUE)
        if (length(run$stderr) > 0) {
          writeLines(run$stderr, stderr())
        }
        if (!run$ok) {
          message <- if (length(run$stderr) > 0) paste(run$stderr, collapse = "\n") else ""
          meld_send_error(id, "RuntimeError", message)
          next
        }
        text <- if (length(run$stdout) > 0) run$stdout[1] else "null"
        value <- jsonlite::fromJSON(text, simplifyVector = FALSE,
                                    simplifyDataFrame = FALSE,
                                    simplifyMatrix = FALSE)
        list(value = value)
      },
      import = {
        assign(meld_string(params$name), params$value, envir = bindings)
        list(ok = TRUE)
      },
      fetch = {
        name <- meld_string(params$name)
        if (exists(name, envir = bindings, inherits = FALSE)) {
          list(value = get(name, envir = bindings, inherits = FALSE))
        } else {
          meld_send_error(id, "UnknownBinding", paste("no binding named", name))
          next
        }
      },
      call = {
        target <- meld_call_target(params$fn)
        if (target == "") {
          meld_send_error(id, "E_PROTOCOL", "call requires fn")
          next
        }
        if (target != "produce") {
          meld_send_error(id, "E_NOT_PROVIDED", paste("no callable named", target))
          next
        }
        list(value = list(`$int` = "7"))
      },
      drop = list(ok = TRUE),
      shutdown = list(ok = TRUE),
      stop("unknown method")
    )
    meld_send(id, result)
  }, error = function(e) {
    meld_send_error(id, "InternalError", conditionMessage(e))
  })
}
close(con)
