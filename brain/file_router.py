"""
Deterministic, read-only file router for JARVIS.

Handles a small set of file requests in plain Python, BEFORE any memory
lookup or language-model call:

  * "list my files"
  * "read file <name>"
  * "find file <part of name>"
  * "search files for <text>"

Design rules (these are the permission model):

  1. Read-only. Nothing is written, moved, renamed or deleted.
  2. Only files inside approved folders can be seen: the default folder
     below, optionally extended by config/files.json.
  3. The user supplies a file NAME only. Anything containing a path
     separator, "..", a drive letter or a wildcard is refused.
  4. Every file is resolved through realpath and must still sit inside
     an approved folder, so shortcuts and links cannot escape.
  5. Only plain-text extensions are readable, and secret-looking names
     are refused even inside an approved folder.
  6. Anything the router does not recognise returns None, so the normal
     assistant pipeline handles the message exactly as before.
  7. Actions are logged by file NAME only. Contents are never logged.
"""

import json
import os
import re
from datetime import datetime


DEFAULT_FOLDERS = [
    os.path.join(os.path.expanduser("~"), "Documents", "JARVIS_files")
]

ALLOWED_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".log"}

BLOCKED_NAME_PARTS = (
    "password", "passwd", "secret", "token", "credential", "private",
    "id_rsa", "apikey", "api_key",
)

MAX_FILE_BYTES = 1_000_000
MAX_READ_CHARS = 2000
MAX_LIST_ITEMS = 25
MAX_RESULTS = 10
MAX_FILES_SCANNED = 2000
SNIPPET_RADIUS = 40
MAX_SUMMARY_CHARS = 6000


class FileRouter:

    _LIST = re.compile(
        r"(?:list|show)(?: me)?(?: all)?(?: my| the)? files",
        re.IGNORECASE,
    )
    _READ = re.compile(
        r"(?:read|show)(?: me)?(?: the)? file (.+)", re.IGNORECASE
    )
    _FIND = re.compile(
        r"find(?: me)?(?: the)? files? (?:named |called )?(.+)",
        re.IGNORECASE,
    )
    _SEARCH = re.compile(
        r"search(?: through| in)?(?: my| the)? files? for (.+)",
        re.IGNORECASE,
    )

    _SUMMARY = re.compile(
        r"(?:summari[sz]e|sum up|give me a summary of|summary of)"
        r"(?: me)?(?: the)? file (.+)",
        re.IGNORECASE,
    )

    def __init__(
        self,
        config_path="config/files.json",
        log_path="command_log.txt",
        folders=None,
        clock=None
    ):

        self.log_path = log_path
        self._clock = clock or datetime.now
        self.config_warnings = []

        self.folders = list(
            folders if folders is not None else DEFAULT_FOLDERS
        )

        if folders is None:
            self._load_config(config_path)

    # =====================================================
    # CONFIG
    # =====================================================

    def _load_config(self, config_path):

        if not config_path or not os.path.exists(config_path):
            return

        try:
            with open(config_path, "r", encoding="utf-8") as f:
                config = json.load(f)
        except (OSError, ValueError) as error:
            self.config_warnings.append(
                f"Could not read {config_path}: {error}"
            )
            return

        if not isinstance(config, dict):
            self.config_warnings.append(
                f"{config_path} must contain a JSON object."
            )
            return

        extra = config.get("folders")

        if not isinstance(extra, list):
            return

        for folder in extra:

            if isinstance(folder, str) and folder.strip():
                self.folders.append(folder.strip())
            else:
                self.config_warnings.append(
                    f"Ignored invalid folder entry: {folder!r}"
                )

    # =====================================================
    # ENTRY POINT
    # =====================================================

    def handle(self, text):

        if not isinstance(text, str):
            return None

        cleaned = self._clean(text)

        if not cleaned:
            return None

        handlers = (
            self._handle_list,
            self._handle_read,
            self._handle_find,
            self._handle_search,
        )

        try:
            for handler in handlers:

                response = handler(cleaned)

                if response is not None:
                    return response

        except Exception as error:
            # A file command must never crash JARVIS.
            self._log("error", f"{type(error).__name__}: {error}")
            return "I ran into a problem reading that, Sir."

        return None

    def _clean(self, text):

        text = text.strip().replace("\u2019", "'")
        text = re.sub(r"[?!.,;:\s]+$", "", text)
        text = re.sub(
            r"^jarvis[\s,:]+", "", text, flags=re.IGNORECASE
        )
        text = re.sub(r"^(?:please|can you|could you)\s+", "", text,
                      flags=re.IGNORECASE)
        return text.strip()

    def _log(self, action, detail=""):

        try:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(
                    f"{self._clock():%Y-%m-%d %H:%M:%S} | "
                    f"file {action} | {detail}\n"
                )
        except OSError:
            pass

    # =====================================================
    # SAFE FILE DISCOVERY
    # =====================================================

    def _is_blocked_name(self, name):

        lowered = name.lower()

        if lowered.startswith("."):
            return True

        return any(part in lowered for part in BLOCKED_NAME_PARTS)

    def _readable_files(self):
        """
        Returns (files, any_folder_found). Each file is a tuple of
        (display_name, real_path). Only allowed, non-blocked files
        whose real path stays inside the approved folder are kept.
        """

        files = []
        any_found = False
        scanned = 0

        for folder in self.folders:

            if not os.path.isdir(folder):
                continue

            any_found = True
            root_real = os.path.realpath(folder)

            for current, dirs, names in os.walk(root_real):

                dirs[:] = [d for d in dirs if not d.startswith(".")]

                for name in sorted(names):

                    scanned += 1

                    if scanned > MAX_FILES_SCANNED:
                        return files, any_found

                    if self._is_blocked_name(name):
                        continue

                    if os.path.splitext(name)[1].lower() \
                            not in ALLOWED_EXTENSIONS:
                        continue

                    real = os.path.realpath(os.path.join(current, name))

                    if os.path.commonpath([root_real, real]) != root_real:
                        continue

                    files.append((name, real))

        return files, any_found

    def _no_folder_message(self):

        return (
            "I can't find an approved folder for files, Sir. "
            "Please create it first."
        )

    # =====================================================
    # LIST
    # =====================================================

    def _handle_list(self, text):

        if not self._LIST.fullmatch(text):
            return None

        files, found = self._readable_files()

        if not found:
            return self._no_folder_message()

        self._log("list", f"{len(files)} files")

        if not files:
            return "There are no readable files in your folder, Sir."

        shown = files[:MAX_LIST_ITEMS]
        lines = [f"- {name}" for name, _ in shown]

        header = f"I can see {len(files)} file(s), Sir:"

        if len(files) > MAX_LIST_ITEMS:
            lines.append(f"...and {len(files) - MAX_LIST_ITEMS} more.")

        return header + "\n" + "\n".join(lines)

    # =====================================================
    # READ
    # =====================================================

    def _valid_name(self, name):

        if not name or any(c in name for c in '/\\:*?"<>|'):
            return False

        return ".." not in name

    def _open_named_file(self, name, limit):
        """
        The ONE place where a requested file name is checked and opened.
        Used by "read file" and "summarise file", so both follow exactly
        the same safety rules.

        Returns (display_name, content, truncated, error_message).
        error_message is None on success.
        """

        if not self._valid_name(name):
            self._log("refused", "invalid name")
            return None, None, False, (
                "I can only read files by name from your approved "
                "folder, Sir."
            )

        if self._is_blocked_name(name):
            self._log("refused", name)
            return None, None, False, (
                "I'm not permitted to read that file, Sir."
            )

        extension = os.path.splitext(name)[1].lower()

        if extension and extension not in ALLOWED_EXTENSIONS:
            self._log("refused", name)
            return None, None, False, (
                "I can only read .txt, .md, .csv, .json and .log "
                "files, Sir."
            )

        files, found = self._readable_files()

        if not found:
            return None, None, False, self._no_folder_message()

        target = name.lower()

        matches = [
            (n, p) for n, p in files
            if n.lower() == target
            or (not extension
                and os.path.splitext(n)[0].lower() == target)
        ]

        if not matches:
            self._log("read-missing", name)
            return None, None, False, (
                f"I can't find a file called {name}, Sir."
            )

        if len(matches) > 1:
            names = ", ".join(n for n, _ in matches)
            return None, None, False, (
                f"More than one file matches, Sir: {names}. "
                "Please give the full name."
            )

        display, path = matches[0]

        try:
            size = os.path.getsize(path)
        except OSError:
            return None, None, False, f"I can't open {display}, Sir."

        if size > MAX_FILE_BYTES:
            self._log("refused", f"{display} too large")
            return None, None, False, (
                f"{display} is too large for me to read, Sir."
            )

        with open(path, "r", encoding="utf-8", errors="replace") as f:
            content = f.read(limit + 1)

        truncated = len(content) > limit

        return display, content[:limit], truncated, None

    def _handle_read(self, text):

        match = self._READ.fullmatch(text)

        if not match:
            return None

        name = match.group(1).strip().strip("\"'")

        display, content, truncated, error = self._open_named_file(
            name, MAX_READ_CHARS
        )

        if error:
            return error

        self._log("read", display)

        content = content.strip()

        if not content:
            return f"{display} is empty, Sir."

        reply = f"{display}:\n{content}"

        if truncated:
            reply += "\n...(shortened, the file continues)"

        return reply

    # =====================================================
    # SUMMARISE (preparation only)
    #
    # This method never talks to a language model. It validates the
    # request with the same rules as "read file" and hands the text
    # back, so the caller can ask the model to word the summary.
    # Returns None when the message is not a summarise request.
    # =====================================================

    def prepare_summary(self, text):

        if not isinstance(text, str):
            return None

        match = self._SUMMARY.fullmatch(self._clean(text))

        if not match:
            return None

        name = match.group(1).strip().strip("\"'")

        try:

            display, content, truncated, error = self._open_named_file(
                name, MAX_SUMMARY_CHARS
            )

        except Exception as error_:

            self._log("error", f"{type(error_).__name__}: {error_}")

            return {
                "ok": False,
                "message": "I ran into a problem reading that, Sir.",
            }

        if error:
            return {"ok": False, "message": error}

        content = content.strip()

        if not content:
            return {"ok": False, "message": f"{display} is empty, Sir."}

        self._log("summarise", display)

        return {
            "ok": True,
            "name": display,
            "content": content,
            "truncated": truncated,
        }

    # =====================================================
    # FIND BY NAME
    # =====================================================

    def _handle_find(self, text):

        match = self._FIND.fullmatch(text)

        if not match:
            return None

        query = match.group(1).strip().strip("\"'").lower()

        if not query or not self._valid_name(query):
            return None

        files, found = self._readable_files()

        if not found:
            return self._no_folder_message()

        hits = [n for n, _ in files if query in n.lower()]

        self._log("find", f"{query} -> {len(hits)}")

        if not hits:
            return f"I found no file named like {query}, Sir."

        lines = [f"- {n}" for n in hits[:MAX_RESULTS]]

        return f"I found {len(hits)} file(s), Sir:\n" + "\n".join(lines)

    # =====================================================
    # SEARCH CONTENTS
    # =====================================================

    def _handle_search(self, text):

        match = self._SEARCH.fullmatch(text)

        if not match:
            return None

        query = match.group(1).strip().strip("\"'")

        if len(query) < 2:
            return "Please give me at least two characters to search for, Sir."

        files, found = self._readable_files()

        if not found:
            return self._no_folder_message()

        needle = query.lower()
        results = []

        for name, path in files:

            try:
                if os.path.getsize(path) > MAX_FILE_BYTES:
                    continue

                with open(path, "r", encoding="utf-8",
                          errors="replace") as f:
                    content = f.read()

            except OSError:
                continue

            position = content.lower().find(needle)

            if position < 0:
                continue

            start = max(0, position - SNIPPET_RADIUS)
            end = position + len(needle) + SNIPPET_RADIUS
            snippet = " ".join(content[start:end].split())

            results.append((name, snippet))

            if len(results) >= MAX_RESULTS:
                break

        self._log("search", f"{query} -> {len(results)}")

        if not results:
            return f"I found no files containing {query}, Sir."

        lines = [f"- {n}: ...{s}..." for n, s in results]

        return (
            f"{len(results)} file(s) mention {query}, Sir:\n"
            + "\n".join(lines)
        )