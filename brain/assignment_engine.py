"""
Assignment engine for JARVIS: essays, reports, presentations and small
code projects, produced by a fixed pipeline of small steps.

Why a pipeline: a small local model writes better when each call is
small and focused, and Python (not the model) does everything that can
be checked exactly. Python decides the order of steps, validates every
result, counts words, scrubs invented citations, checks code syntax and
decides when to ask you something. The model only writes text.

Pipeline:  understand brief -> plan -> write section by section ->
           check (word counts, citations, repeats, code syntax, rules)
           -> fix once -> show summary -> ASK before saving.

Permission rules:
  * Nothing is written to disk until the user answers "yes" to a
    question that shows the exact path.
  * Files go only to the assignments folder, always as NEW files
    (_v1, _v2, ...). Nothing is ever overwritten.
  * Generated code is never run. Python files are only syntax-checked.
  * Facts, statistics and citations are never invented: author-year
    citations are replaced by "[add source]" unless the user supplied
    sources, and percentage figures are flagged for checking.
"""

import ast
import json
import os
import re
from datetime import datetime, timedelta

from brain import doc_writers


DEFAULT_WORDS = 1000
DEFAULT_SLIDES = 10
DEFAULT_LEVEL = "undergraduate"
MIN_SECTION_WORDS = 80
EXPIRY_SECONDS = 900
SHOW_LIMIT = 4000

KIND_LABEL = {
    "essay": "essay",
    "report": "report",
    "presentation": "presentation",
    "project": "code project",
}

LANGUAGES = {
    "python": ".py", "java": ".java", "javascript": ".js",
    "c++": ".cpp", "c#": ".cs", "html": ".html", "c": ".c",
}

ALLOWED_PROJECT_EXTENSIONS = {
    ".py", ".md", ".txt", ".js", ".html", ".css", ".java", ".c",
    ".cpp", ".cs", ".json",
}

FALLBACK_OUTLINES = {
    "essay": ["Introduction", "Background", "Main Discussion",
              "Counterarguments", "Conclusion"],
    "report": ["Executive Summary", "Introduction", "Findings",
               "Discussion", "Recommendations", "Conclusion"],
}

WRITER_SYSTEM = (
    "You are an academic writing assistant. Write in clear, formal "
    "English. Use plain paragraphs. Do not invent statistics, quotes, "
    "studies or citations. If a claim needs a reference, write "
    "[add source] instead of inventing one. Reply with the requested "
    "text only: no preface, no headings, no comments about the task."
)

CODE_SYSTEM = (
    "You are a careful programmer. Reply with ONLY the requested file "
    "content. No explanations before or after. No markdown fences."
)

PLAN_SYSTEM = (
    "You are a planning assistant. Reply with ONLY the requested list, "
    "one item per line, with no extra commentary."
)

CHECK_SYSTEM = "Answer with a single word: YES or NO."


# =========================================================
# SMALL PURE HELPERS (tested directly)
# =========================================================

def article(label):

    return "an" if label[:1].lower() in "aeiou" else "a"


def project_title(topic):
    """'that tracks expenses' -> 'Tracks expenses';
    'called budget buddy' -> 'Budget buddy'."""

    title = re.sub(r"^(?:called|named)\s+", "", topic.strip(),
                   flags=re.IGNORECASE)
    title = re.sub(r"^(?:that|which|to|for|about)\s+", "", title,
                   flags=re.IGNORECASE)

    return (title[:1].upper() + title[1:]) if title else topic


def count_words(text):

    return len(re.findall(r"[\w'\u2019-]+", text or ""))


def slugify(text, limit=40):

    slug = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")

    return slug[:limit].strip("-") or "assignment"


_CITATION = re.compile(
    r"\(\s*[A-Z][\w'\-]+(?:\s+et\s+al\.?)?"
    r"(?:\s*(?:,|and|&)\s*[A-Z][\w'\-]+)*"
    r"\s*,?\s*(?:19|20)\d{2}[a-z]?"
    r"(?:\s*,\s*pp?\.\s*\d+(?:\s*-\s*\d+)?)?\s*\)"
)


def scrub_citations(text):
    """Replaces author-year citations with [add source]. Returns
    (new_text, number_replaced)."""

    return _CITATION.subn(doc_writers.PLACEHOLDER, text or "")


def clean_generated(text, heading=None, code=False):
    """Removes chat-style fluff and stray markdown from model output."""

    text = (text or "").replace("\r\n", "\n").strip()

    text = re.sub(r"^```[a-zA-Z]*\n|\n```\s*$", "", text)

    lines = text.split("\n")

    while lines and re.match(
        r"^\s*(?:sure|certainly|of course|here(?: is|'s| are)|okay)\b.*"
        r"(?::|\.|!)\s*$",
        lines[0],
        re.IGNORECASE,
    ):
        lines.pop(0)

    if lines and heading:

        first = re.sub(r"[#*_:\s]+", " ", lines[0]).strip().lower()

        if first == heading.strip().lower():
            lines.pop(0)

    if code:
        # Code must stay exactly as written: no markdown cleaning.
        return re.sub(r"\n{4,}", "\n\n\n", "\n".join(lines)).strip()

    lines = [
        re.sub(r"^\s*#{1,6}\s*", "", line) for line in lines
        if not re.match(r"^\s*\(?word count[^\n]*$", line, re.IGNORECASE)
    ]

    text = "\n".join(lines)
    text = text.replace("**", "").replace("__", "")
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def parse_numbered_list(text, minimum, maximum):
    """Parses '1. Heading' lines. Returns a list or None."""

    items = []

    for line in (text or "").split("\n"):

        match = re.match(r"^\s*\d{1,2}\s*[.)]\s*(.+?)\s*$", line)

        if not match:
            continue

        heading = re.sub(r"[*_#`]+", "", match.group(1))
        heading = re.sub(r"\s*[:\-\u2013].*$", "", heading) \
            if len(heading) > 70 else heading
        heading = heading.strip(" .:")[:70]

        if heading:
            items.append(heading)

    if minimum <= len(items) <= maximum:
        return items

    return None


def parse_file_plan(text, language):
    """Parses 'path | purpose' lines into [(path, purpose)] or None."""

    files = []
    seen = set()

    for line in (text or "").split("\n"):

        line = line.strip().lstrip("-*0123456789.) ").strip("`")

        if "|" not in line:
            continue

        parts = [part.strip(" `") for part in line.split("|")]
        path = parts[0]
        purpose = parts[1] if len(parts) > 1 else ""

        if not re.fullmatch(
            r"[A-Za-z0-9_\-]+(?:/[A-Za-z0-9_\-]+)?\.[A-Za-z0-9]{1,4}", path
        ):
            continue

        # One safe folder level (pkg/main.py) is flattened so that
        # every file sits in the same folder.
        path = path.split("/")[-1]

        if os.path.splitext(path)[1].lower() not in ALLOWED_PROJECT_EXTENSIONS:
            continue

        if path.lower() in seen:
            continue

        seen.add(path.lower())
        files.append((path, purpose[:120]))

    if 2 <= len(files) <= 6:
        return files

    return None


def _top_level_names(tree):

    names = set()

    for node in tree.body:

        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                             ast.ClassDef)):
            names.add(node.name)

        elif isinstance(node, ast.Assign):

            for target in node.targets:

                if isinstance(target, ast.Name):
                    names.add(target.id)

        elif isinstance(node, (ast.Import, ast.ImportFrom)):

            for alias in node.names:
                names.add((alias.asname or alias.name).split(".")[0])

    return names


def cross_check(files):
    """
    Compares the Python files of a project with each other.
    Returns {path: [problem, ...]} (empty when everything fits).
    Finds: calls to functions or classes that do not exist in another
    project file, imports of missing names, methods named "init" and
    comparisons of "name" with "main" (damaged dunder names).
    """

    modules = {}
    parsed = {}

    for path, content in files:

        if not path.endswith(".py") or "/" in path:
            continue

        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        module = path[:-3]
        modules[module] = _top_level_names(tree)
        parsed[path] = (module, tree)

    problems = {}

    for path, (module, tree) in parsed.items():

        found = []
        aliases = {}

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    if alias.name in modules and alias.name != module:
                        aliases[alias.asname or alias.name] = alias.name

            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module in modules
                and node.module != module
            ):

                for alias in node.names:

                    if alias.name != "*" and alias.name not in modules[node.module]:
                        found.append(
                            f"imports {alias.name} from {node.module}, but "
                            f"{node.module}.py does not define it"
                        )

            elif isinstance(node, ast.ClassDef):

                for item in node.body:

                    if (
                        isinstance(item, ast.FunctionDef)
                        and item.name in ("init", "str", "repr")
                    ):
                        found.append(
                            f"class {node.name} has a method named "
                            f"{item.name} (should it be __{item.name}__?)"
                        )

            elif isinstance(node, ast.Compare):

                if (
                    isinstance(node.left, ast.Name)
                    and node.left.id == "name"
                    and any(
                        isinstance(c, ast.Constant) and c.value == "main"
                        for c in node.comparators
                    )
                ):
                    found.append(
                        "compares name with \"main\" (should be "
                        "__name__ == \"__main__\")"
                    )

        for node in ast.walk(tree):

            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in aliases
            ):

                target = aliases[node.value.id]

                if node.attr not in modules[target]:
                    found.append(
                        f"uses {node.value.id}.{node.attr}, but "
                        f"{target}.py does not define {node.attr}"
                    )

        unique = list(dict.fromkeys(found))

        if unique:
            problems[path] = unique

    return problems


def describe_interfaces(files):
    """One line per Python file listing what it really provides."""

    lines = []

    for path, content in files:

        if not path.endswith(".py"):
            continue

        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        parts = []

        for node in tree.body:

            if isinstance(node, ast.ClassDef):

                methods = ", ".join(
                    item.name for item in node.body
                    if isinstance(item, ast.FunctionDef)
                )
                parts.append(f"class {node.name} (methods: {methods})")

            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):

                args = ", ".join(a.arg for a in node.args.args)
                parts.append(f"function {node.name}({args})")

        lines.append(f"{path}: " + ("; ".join(parts) or "nothing defined"))

    return "\n".join(lines)


def parse_contract(text, paths):
    """
    Reads the optional third column of the plan ("exposes: run_ui(),
    Expense"). Returns {path: [(name, signature), ...]} for the given
    paths. Only clean identifiers are accepted, so free text such as
    "exposes: some helper functions" is ignored.
    """

    contract = {}

    for line in (text or "").split("\n"):

        line = line.strip().lstrip("-*0123456789.) ").strip("`")

        parts = [part.strip(" `") for part in line.split("|")]

        flat = parts[0].split("/")[-1]

        if len(parts) < 3 or flat not in paths:
            continue

        match = re.match(r"exposes?\s*:\s*(.*)$", parts[2], re.IGNORECASE)

        if not match:
            continue

        names = []

        for item in re.split(r",\s*(?![^()]*\))", match.group(1)):

            item = item.strip()

            found = re.fullmatch(r"([A-Za-z_]\w*)\s*(\([^)]*\))?", item)

            if not found:
                continue

            if found.group(1).lower() in ("none", "nothing"):
                continue

            if found.group(1).startswith("__"):
                continue

            names.append((found.group(1), found.group(2) or ""))

        if names:
            contract[flat] = names[:8]

    return contract


def describe_contract(contract):

    return "\n".join(
        f"- {path} must define: "
        + ", ".join(f"{name}{signature}" for name, signature in names)
        for path, names in contract.items()
    )


def format_contract(contract):

    if not contract:
        return ""

    return (
        "Agreed interface between the files (follow it exactly; every "
        "name another file calls must exist):\n"
        + describe_contract(contract) + "\n"
    )


def contract_check(files, contract):
    """Returns {path: [problem]} for files that do not define the
    names the plan promised."""

    defined = {}

    for path, content in files:

        if path.endswith(".py"):

            try:
                defined[path] = _top_level_names(ast.parse(content))
            except SyntaxError:
                pass

    problems = {}

    for path, names in contract.items():

        if path not in defined:
            continue

        missing = [n for n, _ in names if n not in defined[path]]

        if missing:
            problems[path] = [
                f"does not define {', '.join(missing)}, which other "
                "files rely on"
            ]

    return problems


def merge_problems(first, second):

    merged = {path: list(items) for path, items in first.items()}

    for path, items in second.items():
        merged.setdefault(path, []).extend(items)

    return merged


def is_entry_file(path):
    """main.py, app.py, run.py, index.js ... : where the program starts."""

    stem = os.path.splitext(os.path.basename(path))[0].lower()

    return stem in ("main", "app", "run", "index", "__main__")


def _call_argument_count(call):
    """Number of arguments in a call, or None when it uses * or **."""

    if any(isinstance(a, ast.Starred) for a in call.args):
        return None

    if any(k.arg is None for k in call.keywords):
        return None

    return len(call.args) + len(call.keywords)


def collect_demands(files, target):
    """
    Reads the Python files already written and returns what they expect
    the file `target` to define: {name: [argument counts it is called
    with]}. A name used without being called has an empty list.
    """

    if not target.endswith(".py") or "/" in target:
        return {}

    module = target[:-3]
    demands = {}

    for path, content in files:

        if path == target or not path.endswith(".py"):
            continue

        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        aliases = set()
        imported = {}

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    if alias.name == module:
                        aliases.add(alias.asname or alias.name)

            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module == module
            ):

                for alias in node.names:

                    if alias.name != "*":
                        imported[alias.asname or alias.name] = alias.name
                        demands.setdefault(alias.name, set())

        for node in ast.walk(tree):

            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in aliases
            ):
                demands.setdefault(node.attr, set())

            elif isinstance(node, ast.Call):

                count = _call_argument_count(node)

                if count is None:
                    continue

                func = node.func

                if (
                    isinstance(func, ast.Attribute)
                    and isinstance(func.value, ast.Name)
                    and func.value.id in aliases
                ):
                    demands.setdefault(func.attr, set()).add(count)

                elif isinstance(func, ast.Name) and func.id in imported:
                    demands.setdefault(imported[func.id], set()).add(count)

    return {name: sorted(counts) for name, counts in demands.items()}


def format_demands(demands):

    if not demands:
        return ""

    lines = []

    for name, counts in demands.items():

        if not counts:
            lines.append(f"- {name}")
        elif len(counts) == 1:
            lines.append(
                f"- {name} (called with {counts[0]} "
                f"argument{'s' if counts[0] != 1 else ''})"
            )
        else:
            joined = " or ".join(str(c) for c in counts)
            lines.append(f"- {name} (called with {joined} arguments)")

    return (
        "Other files that are already written rely on this one. It must "
        "define these names and they must work exactly like this:\n"
        + "\n".join(lines) + "\n"
    )


def arity_check(files):
    """
    Compares calls to project functions with their real definitions.
    Returns {path: [problem]}.
    """

    signatures = {}
    parsed = {}

    for path, content in files:

        if not path.endswith(".py") or "/" in path:
            continue

        try:
            tree = ast.parse(content)
        except SyntaxError:
            continue

        module = path[:-3]
        found = {}

        for node in tree.body:

            if isinstance(node, ast.FunctionDef):

                arguments = node.args
                params = [a.arg for a in arguments.posonlyargs + arguments.args]
                required = len(params) - len(arguments.defaults)

                if arguments.vararg or arguments.kwarg:
                    maximum = None
                else:
                    maximum = len(params) + len(arguments.kwonlyargs)

                found[node.name] = (required, maximum, params)

        signatures[module] = found
        parsed[path] = (module, tree)

    problems = {}

    for path, (module, tree) in parsed.items():

        aliases = {}
        imported = {}

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    if alias.name in signatures and alias.name != module:
                        aliases[alias.asname or alias.name] = alias.name

            elif (
                isinstance(node, ast.ImportFrom)
                and node.level == 0
                and node.module in signatures
                and node.module != module
            ):

                for alias in node.names:
                    imported[alias.asname or alias.name] = (
                        node.module, alias.name
                    )

        found = []

        for node in ast.walk(tree):

            if not isinstance(node, ast.Call):
                continue

            count = _call_argument_count(node)

            if count is None:
                continue

            func = node.func
            target = None

            if (
                isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Name)
                and func.value.id in aliases
            ):
                target = (aliases[func.value.id], func.attr,
                          f"{func.value.id}.{func.attr}")

            elif isinstance(func, ast.Name) and func.id in imported:
                target = (*imported[func.id], func.id)

            if target is None:
                continue

            target_module, name, label = target
            signature = signatures[target_module].get(name)

            if signature is None:
                continue

            required, maximum, params = signature

            if count < required or (maximum is not None and count > maximum):

                if maximum is None:
                    takes = f"at least {required}"
                elif maximum == required:
                    takes = str(required)
                else:
                    takes = f"{required} to {maximum}"

                found.append(
                    f"calls {label} with {count} "
                    f"argument{'s' if count != 1 else ''}, but it takes "
                    f"{takes} ({', '.join(params)})"
                )

        for node in ast.walk(tree):

            if (
                isinstance(node, ast.Attribute)
                and isinstance(node.value, ast.Name)
                and node.value.id in imported
            ):

                source_module, source_name = imported[node.value.id]

                if source_name in signatures[source_module]:
                    found.append(
                        f"uses {node.value.id}.{node.attr}, but "
                        f"{node.value.id} is a function (from "
                        f"{source_module}.py) and has no attributes"
                    )

        unique = list(dict.fromkeys(found))

        if unique:
            problems[path] = unique

    return problems


def trim_bullet(text, limit=14):

    text = re.sub(r"^[\-\u2022*\s]+", "", text.strip())
    text = text.replace("**", "")

    words = text.split()

    if len(words) > limit:
        text = " ".join(words[:limit]).rstrip(",;:")

    return text.rstrip(".") if len(text.split()) > 3 else text


# =========================================================
# ENGINE
# =========================================================

class AssignmentEngine:

    _START = (
        ("essay", re.compile(
            r"(?:write|create|draft|make|prepare|generate)(?: me)?"
            r"(?: an?| the)?(?: [\w-]+){0,2}? essay "
            r"(?:on|about|for|regarding) (.+)", re.IGNORECASE)),
        ("report", re.compile(
            r"(?:write|create|draft|make|prepare|generate)(?: me)?"
            r"(?: an?| the)?(?: [\w-]+){0,2}? report "
            r"(?:on|about|for|regarding) (.+)", re.IGNORECASE)),
        ("presentation", re.compile(
            r"(?:write|create|draft|make|prepare|build|generate)(?: me)?"
            r"(?: an?| the)?(?: [\w-]+){0,2}? "
            r"(?:presentation|slide ?deck|powerpoint|slides) "
            r"(?:on|about|for|regarding) (.+)", re.IGNORECASE)),
        ("project", re.compile(
            r"(?:build|create|make|write|develop|start)(?: me)?"
            r"(?: an?| the)?(?: (python|java|javascript|c\+\+|c#|html|c))? "
            r"(?:project|program|app|application|script) "
            r"((?:for|that|to|which|called|about) .+)", re.IGNORECASE)),
    )

    _ASSIGNMENT = re.compile(
        r"(?:help me with|do|write|create|prepare)(?: me)?"
        r"(?: my| an?| the)? (?:[\w-]+ )?assignment "
        r"(?:on|about|for|regarding) (.+)",
        re.IGNORECASE,
    )

    _CANCEL = re.compile(
        r"(?:cancel|stop|never ?mind|forget it|abort)(?: it| that)?",
        re.IGNORECASE,
    )
    _YES = re.compile(
        r"(?:yes|yeah|yep|yup|sure|ok|okay|confirm|save|save it|go ahead|"
        r"do it)(?: please)?",
        re.IGNORECASE,
    )
    _NO = re.compile(
        r"(?:no|nope|discard|delete it|don'?t save|do not save)",
        re.IGNORECASE,
    )
    _SHOW = re.compile(
        r"(?:show|read|display|let me (?:see|read))"
        r"(?: me)?(?: the| it| my)?(?: draft| it)?",
        re.IGNORECASE,
    )

    def __init__(
        self,
        llm,
        output_root=None,
        clock=None,
        progress=None,
        log_path="command_log.txt",
        expiry_seconds=EXPIRY_SECONDS
    ):

        self._llm = llm
        self.output_root = output_root or os.path.join(
            os.path.expanduser("~"), "Documents", "JARVIS_files",
            "assignments"
        )
        self._clock = clock or datetime.now
        self._progress = progress or (
            lambda message: print(f"\nJARVIS: {message}", flush=True)
        )
        self.log_path = log_path
        self.expiry_seconds = expiry_seconds

        self._state = None

    # -----------------------------------------------------
    # ENTRY POINT
    # -----------------------------------------------------

    def handle(self, text):
        """Returns a reply string, or None when the message is not
        part of an assignment conversation."""

        if not isinstance(text, str):
            return None

        cleaned = self._clean(text)

        if not cleaned:
            return None

        try:

            if self._state is not None:

                if self._clock() > self._state["expires"]:
                    self._state = None
                else:
                    reply = self._continue(cleaned, text.strip())

                    if reply is not None:
                        return reply

            return self._match_start(cleaned)

        except doc_writers.MissingPackage as error:

            return self._missing_package_message(error.package)

        except _ModelUnavailable:

            self._state = None

            return (
                "I couldn't reach the language model to write that, Sir."
            )

        except Exception as error:

            self._log("error", f"{type(error).__name__}: {error}")
            self._state = None

            return "I ran into a problem with that assignment, Sir."

    def _clean(self, text):

        text = text.strip().replace("\u2019", "'")
        text = re.sub(r"[?!.,;:\s]+$", "", text)
        text = re.sub(r"^jarvis[\s,:]+", "", text, flags=re.IGNORECASE)
        text = re.sub(
            r"^(?:please|can you|could you|would you)\s+", "", text,
            flags=re.IGNORECASE,
        )

        return text.strip()

    def _log(self, action, detail=""):

        try:

            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(
                    f"{self._clock():%Y-%m-%d %H:%M:%S} | "
                    f"assignment {action} | {detail}\n"
                )

        except OSError:
            pass

    def _touch(self):

        self._state["expires"] = (
            self._clock() + timedelta(seconds=self.expiry_seconds)
        )

    # -----------------------------------------------------
    # STARTING
    # -----------------------------------------------------

    def _match_start(self, text):

        for kind, pattern in self._START:

            match = pattern.fullmatch(text)

            if not match:
                continue

            if kind == "project":
                language = (match.group(1) or "").lower() or None
                topic = match.group(2).strip()
            else:
                language = None
                topic = match.group(1).strip()

            if not topic or len(topic) > 200:
                return None

            self._state = {
                "stage": "details", "kind": kind, "topic": topic,
                "language": language,
            }
            self._touch()
            self._log("start", f"{kind}")

            return self._details_question()

        match = self._ASSIGNMENT.fullmatch(text)

        if match and len(match.group(1)) <= 200:

            self._state = {
                "stage": "type", "kind": None,
                "topic": match.group(1).strip(), "language": None,
            }
            self._touch()

            return (
                "Which kind of assignment is it, Sir?\n"
                "1. Essay\n2. Report\n3. Presentation\n4. Code project\n"
                "Reply with the number or the name, or say cancel."
            )

        return None

    def _details_question(self):

        kind = self._state["kind"]

        if kind in ("essay", "report"):

            return (
                f"Understood, Sir. {article(KIND_LABEL[kind]).capitalize()} "
                f"{KIND_LABEL[kind]} on "
                f"\"{self._state['topic']}\".\n"
                "Tell me in one message: the length (for example "
                "1200 words), the level (school, undergraduate or "
                "master), any rules (structure, referencing style, "
                "points that must be included) and any sources, written "
                "as \"sources: ...\".\n"
                f"Say \"default\" for {DEFAULT_WORDS} words at "
                f"{DEFAULT_LEVEL} level, or cancel to stop."
            )

        if kind == "presentation":

            return (
                f"Understood, Sir. A presentation on "
                f"\"{self._state['topic']}\".\n"
                "Tell me in one message: the number of slides, the "
                "audience, and any rules or points to include.\n"
                f"Say \"default\" for {DEFAULT_SLIDES} slides, or cancel "
                "to stop."
            )

        return (
            f"Understood, Sir. A code project: "
            f"\"{self._state['topic']}\".\n"
            "Tell me in one message: the language (python, java, "
            "javascript, c++, c#, html or c), the features it must "
            "have, and any rules (tests, comments, structure).\n"
            "Say \"default\" for Python with a sensible structure, or "
            "cancel to stop."
        )

    # -----------------------------------------------------
    # CONTINUING A CONVERSATION
    # -----------------------------------------------------

    def _continue(self, text, raw=""):

        stage = self._state["stage"]
        lowered = text.lower().strip()

        if stage == "type":

            if self._CANCEL.fullmatch(lowered) or self._NO.fullmatch(lowered):
                return self._cancel()

            kind = self._pick_kind(lowered)

            if kind is None:
                return (
                    "Please say essay, report, presentation or code "
                    "project (or 1 to 4), Sir, or cancel."
                )

            self._state.update(kind=kind, stage="details")
            self._touch()

            return self._details_question()

        if stage == "details":

            if self._CANCEL.fullmatch(lowered) or self._NO.fullmatch(lowered):
                return self._cancel()

            # A side question is not the brief. Let normal chat answer
            # it and keep waiting for the details.
            if raw.endswith("?"):
                return None

            return self._generate(text)

        if stage == "save":

            if self._CANCEL.fullmatch(lowered) or self._NO.fullmatch(lowered):

                self._state = None
                self._log("discard", "")

                return "Very good, Sir. I have discarded the draft."

            if self._YES.fullmatch(lowered):
                return self._save()

            if self._SHOW.fullmatch(lowered):
                return self._show()

            return None

        return None

    def _cancel(self):

        self._state = None

        return "Very good, Sir. I have cancelled that."

    @staticmethod
    def _pick_kind(lowered):

        lowered = re.sub(r"^(?:the|a|an|option|number)\s+", "", lowered)

        table = {
            "1": "essay", "essay": "essay",
            "2": "report", "report": "report",
            "3": "presentation", "presentation": "presentation",
            "slides": "presentation", "powerpoint": "presentation",
            "4": "project", "project": "project",
            "code project": "project", "code": "project",
            "program": "project",
        }

        return table.get(lowered)

    # -----------------------------------------------------
    # BRIEF PARSING
    # -----------------------------------------------------

    def _parse_details(self, text):

        kind = self._state["kind"]
        lowered = text.lower()

        brief = {
            "words": DEFAULT_WORDS,
            "slides": DEFAULT_SLIDES,
            "level": DEFAULT_LEVEL,
            "language": self._state.get("language") or "python",
            "rules": [],
            "sources": [],
        }

        if re.fullmatch(r"\s*(?:default|defaults|skip|go|go ahead)\s*", lowered):
            return brief

        remainder = text

        match = re.search(r"sources?\s*:\s*(.+)", remainder,
                          re.IGNORECASE | re.DOTALL)

        if match:

            brief["sources"] = [
                s.strip() for s in re.split(r"[;\n]", match.group(1))
                if s.strip()
            ][:20]

            remainder = remainder[:match.start()]

        match = re.search(r"(\d{3,5})\s*words?", remainder, re.IGNORECASE)

        if match:
            brief["words"] = max(300, min(5000, int(match.group(1))))
            remainder = remainder.replace(match.group(0), " ")

        match = re.search(r"(\d{1,2})\s*slides?", remainder, re.IGNORECASE)

        if match:
            brief["slides"] = max(5, min(20, int(match.group(1))))
            remainder = remainder.replace(match.group(0), " ")

        for word, level in (("high school", "school"), ("school", "school"),
                            ("undergraduate", "undergraduate"),
                            ("bachelor", "undergraduate"),
                            ("master", "master"), ("postgraduate", "master"),
                            ("phd", "doctoral")):

            if re.search(rf"\b{word}\b", lowered):
                brief["level"] = level
                remainder = re.sub(rf"\b{word}(?:'s)?\b(?: level)?", " ",
                                   remainder, flags=re.IGNORECASE)
                break

        if kind == "project":

            for name in LANGUAGES:

                if re.search(
                    rf"(?<![\w+#]){re.escape(name)}(?![\w+#])", lowered
                ):
                    brief["language"] = name
                    break

        parts = [
            p.strip(" .") for p in re.split(r"[;\n,]", remainder)
            if len(p.strip(" .")) > 3
        ]

        brief["rules"] = parts[:6]

        return brief

    # -----------------------------------------------------
    # LLM WRAPPER
    # -----------------------------------------------------

    def _ask_model(self, system, prompt, max_tokens, temperature=0.4):

        try:
            reply = self._llm(system, prompt, max_tokens, temperature)
        except Exception:
            raise _ModelUnavailable()

        if not isinstance(reply, str):
            raise _ModelUnavailable()

        return reply

    # -----------------------------------------------------
    # GENERATION
    # -----------------------------------------------------

    def _generate(self, details_text):

        kind = self._state["kind"]

        missing = doc_writers.missing_package_for(kind)

        if missing:
            return self._missing_package_message(missing)

        brief = self._parse_details(details_text)
        topic = self._state["topic"]

        self._log("generate", kind)

        if kind in ("essay", "report"):
            draft = self._write_document(kind, topic, brief)
        elif kind == "presentation":
            draft = self._write_presentation(topic, brief)
        else:
            draft = self._write_project(topic, brief)

        draft["kind"] = kind
        draft["topic"] = topic
        draft["brief"] = brief

        self._state.update(stage="save", draft=draft)
        self._touch()

        return self._summary(draft)

    # ---------- essay and report ----------

    def _write_document(self, kind, topic, brief):

        words = brief["words"]
        rules = "; ".join(brief["rules"]) or "none"

        self._progress("Planning the structure...")

        low, high = (4, 8) if kind == "essay" else (5, 9)

        plan_prompt = (
            f"Plan a {KIND_LABEL[kind]} on: {topic}.\n"
            f"Level: {brief['level']}. Length: about {words} words.\n"
            f"Rules: {rules}.\n"
            f"Reply with a numbered list of {low} to {high} section "
            f"headings, one per line, like:\n1. Introduction\n2. ...\n"
            + ("The first section must be Introduction and the last "
               "must be Conclusion." if kind == "essay" else
               "The first section must be Executive Summary and the "
               "last must be Conclusion.")
        )

        headings = None

        for _ in range(2):

            headings = parse_numbered_list(
                self._ask_model(PLAN_SYSTEM, plan_prompt, 200, 0.3),
                low, high,
            )

            if headings:
                break

        plan_note = None

        if not headings:
            headings = list(FALLBACK_OUTLINES[kind])
            plan_note = "I used a standard structure for the outline."

        target = max(MIN_SECTION_WORDS, words // len(headings))

        outline = " / ".join(headings)

        sections = []
        issues = []

        if plan_note:
            issues.append(plan_note)

        previous_tail = ""

        for index, heading in enumerate(headings, 1):

            self._progress(
                f"Writing section {index} of {len(headings)}: {heading}"
            )

            text = self._write_section(
                kind, topic, brief, heading, outline, previous_tail,
                target, issues,
            )

            sections.append((heading, text))
            previous_tail = text[-300:]

        total_words = sum(count_words(t) for _, t in sections)

        sections, notes = self._scrub_and_check(
            sections, brief, words, total_words
        )

        issues.extend(notes)

        if brief["sources"]:

            sections.append(("References", "\n\n".join(
                f"- {source}" for source in brief["sources"]
            )))

        elif re.search(
            r"\b(?:apa|harvard|mla|references?|bibliograph\w*|sources?)\b",
            rules, re.IGNORECASE,
        ):

            sections.append(
                ("References", doc_writers.PLACEHOLDER)
            )
            issues.append(
                "No sources were given, so the References section is a "
                "placeholder for you to fill in."
            )

        issues.extend(self._check_rules(sections, brief))

        return {
            "title": topic[:1].upper() + topic[1:],
            "sections": sections,
            "words": sum(count_words(t) for _, t in sections),
            "issues": issues,
        }

    def _write_section(
        self, kind, topic, brief, heading, outline, previous_tail,
        target, issues,
    ):

        rules = "; ".join(brief["rules"]) or "none"

        def prompt(words_text):

            return (
                f"Document: {KIND_LABEL[kind]} on \"{topic}\". "
                f"Level: {brief['level']}.\n"
                f"Outline: {outline}.\n"
                f"Rules to respect: {rules}.\n"
                + (f"The previous section ended with: "
                   f"\"{previous_tail}\"\n" if previous_tail else "")
                + f"\nWrite ONLY the section \"{heading}\" "
                f"({words_text}) as plain paragraphs. Do not repeat "
                "points from earlier sections. Do not write the heading."
            )

        max_tokens = min(1100, int(target * 1.8) + 80)

        text = clean_generated(
            self._ask_model(
                WRITER_SYSTEM, prompt(f"about {target} words"),
                max_tokens,
            ),
            heading,
        )

        written = count_words(text)

        if written < target * 0.6 or written > target * 1.6:

            low = int(target * 0.85)
            high = int(target * 1.15)

            retry = clean_generated(
                self._ask_model(
                    WRITER_SYSTEM,
                    prompt(f"between {low} and {high} words"),
                    max_tokens,
                ),
                heading,
            )

            if abs(count_words(retry) - target) < abs(written - target):
                text = retry

        if not text:
            text = doc_writers.PLACEHOLDER
            issues.append(
                f"I could not write the section \"{heading}\"."
            )

        return text

    def _scrub_and_check(self, sections, brief, target_words, total):

        notes = []
        scrubbed = []
        replaced = 0

        for heading, text in sections:

            if brief["sources"]:
                scrubbed.append((heading, text))
                continue

            text, count = scrub_citations(text)
            replaced += count
            scrubbed.append((heading, text))

        if replaced:
            notes.append(
                f"I replaced {replaced} citation(s) the model invented "
                "with [add source]. Please add real references."
            )

        percent = sum(
            len(re.findall(r"\b\d{1,3}(?:\.\d+)?\s?%", text))
            for _, text in scrubbed
        )

        if percent:
            notes.append(
                f"The text contains {percent} percentage figure(s). "
                "Check each one against a real source."
            )

        placeholders = sum(
            text.count(doc_writers.PLACEHOLDER) for _, text in scrubbed
        )

        if placeholders:
            notes.append(
                f"{placeholders} place(s) are marked [add source] "
                "(highlighted in the Word file)."
            )

        total = sum(count_words(t) for _, t in scrubbed)

        if total < target_words * 0.85 or total > target_words * 1.15:
            notes.append(
                f"Length is {total} words against a target of "
                f"{target_words}."
            )

        sentences = {}

        for _, text in scrubbed:

            for sentence in re.split(r"(?<=[.!?])\s+", text):

                key = re.sub(r"\W+", " ", sentence).strip().lower()

                if len(key) > 40:
                    sentences[key] = sentences.get(key, 0) + 1

        repeated = sum(1 for n in sentences.values() if n > 1)

        if repeated:
            notes.append(
                f"{repeated} sentence(s) appear more than once. "
                "Please read it through."
            )

        return scrubbed, notes

    def _check_rules(self, sections, brief):

        issues = []

        document = "\n\n".join(text for _, text in sections)[:3500]

        for rule in brief["rules"][:4]:

            if re.search(
                r"\b(?:apa|harvard|mla|chicago|ieee|referenc\w*)\b",
                rule, re.IGNORECASE,
            ):
                continue

            answer = self._ask_model(
                CHECK_SYSTEM,
                f"Rule: {rule}\n\nText:\n{document}\n\n"
                "Does the text follow the rule? Answer YES or NO.",
                4, 0.0,
            )

            if re.match(r"^\W*no\b", answer.strip(), re.IGNORECASE):
                issues.append(
                    f"The rule \"{rule}\" may not be fully met. "
                    "Please check it."
                )

        return issues

    # ---------- presentation ----------

    def _write_presentation(self, topic, brief):

        count = brief["slides"]
        rules = "; ".join(brief["rules"]) or "none"

        self._progress("Planning the slides...")

        plan_prompt = (
            f"Plan a presentation on: {topic}.\n"
            f"Audience level: {brief['level']}. Rules: {rules}.\n"
            f"Reply with a numbered list of exactly {count - 1} slide "
            "titles, one per line, like:\n1. Introduction\n2. ...\n"
            "The last slide title must be Conclusion."
        )

        titles = None

        for _ in range(2):

            titles = parse_numbered_list(
                self._ask_model(PLAN_SYSTEM, plan_prompt, 220, 0.3),
                max(3, count - 3), count + 1,
            )

            if titles:
                break

        issues = []

        if not titles:
            base = ["Introduction", "Background", "Key Points",
                    "Analysis", "Examples", "Challenges",
                    "Recommendations", "Conclusion"]
            titles = base
            issues.append("I used a standard slide structure.")

        slides = []

        for index, title in enumerate(titles, 1):

            self._progress(f"Writing slide {index} of {len(titles)}: {title}")

            raw = clean_generated(self._ask_model(
                WRITER_SYSTEM,
                f"Presentation on \"{topic}\" for a {brief['level']} "
                f"audience. Slide {index}: \"{title}\". Rules: {rules}.\n"
                "Reply in exactly this format:\n"
                "- first short bullet\n- second short bullet\n"
                "- third short bullet\n"
                "Notes: two or three sentences the speaker can say.\n"
                "Use exactly 3 or 4 bullets, each under 12 words. Do not invent "
                "statistics or sources.",
                300,
            ), title)

            bullets = []
            notes = []

            for line in raw.split("\n"):

                stripped = line.strip()

                if re.match(r"^notes?\s*:", stripped, re.IGNORECASE):
                    notes.append(re.sub(r"^notes?\s*:\s*", "", stripped,
                                        flags=re.IGNORECASE))
                elif re.match(r"^[-\u2022*]\s+", stripped):
                    bullets.append(trim_bullet(stripped))
                elif notes:
                    notes.append(stripped)

            bullets = [b for b in bullets if b][:4]

            if not bullets:
                bullets = [doc_writers.PLACEHOLDER]
                issues.append(f"Slide \"{title}\" needs content.")

            speaker_notes = " ".join(n for n in notes if n).strip()

            if not speaker_notes:

                speaker_notes = clean_generated(self._ask_model(
                    WRITER_SYSTEM,
                    f"Write two short sentences a speaker could say for "
                    f"the slide \"{title}\" in a presentation on "
                    f"\"{topic}\". Reply with the sentences only. Do "
                    "not invent statistics or sources.",
                    120,
                ))

            slides.append({
                "title": title,
                "bullets": bullets,
                "notes": speaker_notes,
            })

        text_all = " ".join(
            " ".join(s["bullets"]) + " " + s["notes"] for s in slides
        )

        _, replaced = scrub_citations(text_all)

        if replaced:

            for slide in slides:

                slide["bullets"] = [
                    scrub_citations(b)[0] for b in slide["bullets"]
                ]
                slide["notes"] = scrub_citations(slide["notes"])[0]

            issues.append(
                f"I replaced {replaced} invented citation(s) with "
                "[add source]."
            )

        if re.search(r"\b\d{1,3}(?:\.\d+)?\s?%", text_all):
            issues.append(
                "Some slides contain percentage figures. Check them "
                "against a real source."
            )

        return {
            "title": topic[:1].upper() + topic[1:],
            "slides": slides,
            "words": count_words(text_all),
            "issues": issues,
        }

    # ---------- code project ----------

    def _write_project(self, topic, brief):

        language = brief["language"]
        extension = LANGUAGES.get(language, ".py")
        rules = "; ".join(brief["rules"]) or "none"

        self._progress("Planning the files...")

        plan_prompt = (
            f"Plan a small {language} project: {topic}.\n"
            f"Requirements: {rules}.\n"
            "Reply with 2 to 6 files, one per line, in the format:\n"
            "path | what the file does | exposes: name(args), Name\n"
            "\"exposes\" lists the functions and classes this file "
            "defines for OTHER files to call (write \"exposes: none\" "
            "for the entry point). Every name that another file calls "
            "must be listed here.\n"
            f"Use plain file names such as main{extension} and put "
            "every file in the same folder (no subfolders). Do not "
            "include a README."
        )

        plan = None
        contract = {}

        for _ in range(2):

            plan_text = self._ask_model(PLAN_SYSTEM, plan_prompt, 320, 0.3)

            plan = parse_file_plan(plan_text, language)

            if plan:

                if language == "python":
                    contract = parse_contract(
                        plan_text, [path for path, _ in plan]
                    )

                break

        issues = []

        if not plan:
            plan = [(f"main{extension}", "main program")]
            issues.append(
                "I could not plan several files, so I made a single "
                "main file."
            )

        file_list = ", ".join(path for path, _ in plan)
        contract_text = format_contract(contract)

        files = []

        plan_order = [path for path, _ in plan]

        # The entry point is written first. The code it contains tells
        # Python exactly what every other file must define.
        writing_order = sorted(
            plan, key=lambda item: 0 if is_entry_file(item[0]) else 1
        )

        for index, (path, purpose) in enumerate(writing_order, 1):

            self._progress(f"Writing file {index} of {len(plan)}: {path}")

            demands = (
                format_demands(collect_demands(files, path))
                if language == "python" else ""
            )

            content = self._write_code_file(
                topic, language, rules, path, purpose, file_list, issues,
                contract_text + demands
            )

            files.append((path, content))

        files.sort(key=lambda item: plan_order.index(item[0]))

        files = self._repair_cross_file_problems(
            topic, language, rules, files, issues, contract
        )

        readme = self._readme(project_title(topic), language, plan, rules)
        files.append(("README.md", readme))

        return {
            "title": project_title(topic),
            "files": files,
            "words": sum(count_words(c) for _, c in files),
            "issues": issues + [
                "I have not run the code. Please run and test it "
                "yourself before submitting."
            ],
        }

    def _repair_cross_file_problems(
        self, topic, language, rules, files, issues, contract=None,
    ):

        if language != "python":
            return files

        contract = contract or {}
        order = [path for path, _ in files]
        current = dict(files)

        def snapshot():
            return [(path, current[path]) for path in order]

        rounds = 2

        for _ in range(rounds):

            promised = contract_check(snapshot(), contract)

            problems = merge_problems(
                merge_problems(
                    cross_check(snapshot()), arity_check(snapshot())
                ),
                promised
            )

            if not problems:
                break

            interfaces = describe_interfaces(snapshot())

            ordered = sorted(
                problems, key=lambda path: 0 if path in promised else 1
            )

            # Fix the files that broke a promise FIRST. Callers that
            # use a missing name are re-checked in the next round,
            # once the name exists.
            targets = [p for p in ordered if p in promised] or ordered

            for path in targets[:3]:

                listed = "\n".join(f"- {p}" for p in problems[path])

                repaired = clean_generated(self._ask_model(
                    CODE_SYSTEM,
                    f"Project: {topic}. Language: {language}. "
                    f"Requirements: {rules}.\n"
                    f"The file {path} does not match the other files:\n"
                    f"{listed}\n\n"
                    + format_contract(contract)
                    + "The files really provide this (use only these "
                    "names when calling other files):\n"
                    f"{interfaces}\n\n"
                    f"Here is the current version of {path}:\n"
                    f"{current[path][:3000]}\n\n"
                    "Reply with the full corrected file only.",
                    1400, 0.1,
                ), code=True)

                if not self._code_problem(path, repaired):
                    current[path] = repaired + "\n"

        result = snapshot()

        remaining = merge_problems(
            merge_problems(cross_check(result), arity_check(result)),
            contract_check(result, contract)
        )

        for path, items in remaining.items():

            issues.append(
                f"{path} may not work with the other files: {items[0]}"
            )

        return result

    def _write_code_file(
        self, topic, language, rules, path, purpose, file_list, issues,
        contract_text="",
    ):

        base = (
            f"Project: {topic}. Language: {language}. "
            f"Requirements: {rules}.\n"
            f"All files: {file_list}.\n"
            f"{contract_text}"
            f"Write the complete content of the file {path} "
            f"({purpose}). Add short helpful comments. Reply with the "
            "file content only."
        )

        content = clean_generated(
            self._ask_model(CODE_SYSTEM, base, 1400, 0.2), code=True
        )

        problem = self._code_problem(path, content)

        attempts = 0

        while problem and attempts < 2:

            attempts += 1

            content = clean_generated(self._ask_model(
                CODE_SYSTEM,
                base + f"\n\nThis version has an error: {problem}.\n"
                "Here is the version to fix:\n"
                f"{content[:3000]}\n\n"
                "Reply with the full corrected file only.",
                1400, 0.1,
            ), code=True)

            problem = self._code_problem(path, content)

        if problem:
            issues.append(
                f"{path} still has a problem: {problem}"
            )

        return content + "\n"

    @staticmethod
    def _code_problem(path, content):

        if not content.strip():
            return "the file is empty"

        extension = os.path.splitext(path)[1].lower()

        if extension == ".py":

            try:
                ast.parse(content)
            except SyntaxError as error:
                return f"SyntaxError on line {error.lineno}: {error.msg}"

        if extension == ".json":

            try:
                json.loads(content)
            except ValueError as error:
                return f"invalid JSON: {error}"

        return None

    @staticmethod
    def _readme(topic, language, plan, rules):

        lines = [
            f"# {topic[:1].upper() + topic[1:]}", "",
            f"A small {language} project prepared as a draft.", "",
            "## Files", "",
        ]

        for path, purpose in plan:
            lines.append(f"- `{path}`: {purpose}")

        if rules and rules != "none":
            lines += ["", "## Requirements", "", rules]

        lines += [
            "", "## Notes", "",
            "This code was generated and has not been run or tested. "
            "Review, run and test it before relying on it.", "",
        ]

        return "\n".join(lines)

    # -----------------------------------------------------
    # SUMMARY, SHOW, SAVE
    # -----------------------------------------------------

    def _target_path(self, draft):

        kind = draft["kind"]
        slug = slugify(
            draft["title"] if kind == "project" else draft["topic"]
        )

        extension = {"essay": ".docx", "report": ".docx",
                     "presentation": ".pptx", "project": ""}[kind]

        version = 1

        while True:

            path = os.path.join(
                self.output_root, f"{slug}_v{version}{extension}"
            )

            if not os.path.exists(path):
                return path

            version += 1

    def _summary(self, draft):

        kind = draft["kind"]
        path = self._target_path(draft)

        if kind in ("essay", "report"):

            body = ", ".join(
                f"{heading} ({count_words(text)} words)"
                for heading, text in draft["sections"]
            )
            head = (
                f"Draft ready, Sir: \"{draft['title']}\", "
                f"{article(kind)} {kind} of "
                f"about {draft['words']} words."
            )

        elif kind == "presentation":

            body = ", ".join(s["title"] for s in draft["slides"])
            head = (
                f"Draft ready, Sir: \"{draft['title']}\", "
                f"{len(draft['slides']) + 1} slides including the title "
                "slide, with speaker notes."
            )

        else:

            body = ", ".join(p for p, _ in draft["files"])
            head = (
                f"Draft ready, Sir: \"{draft['title']}\", "
                f"{len(draft['files'])} files."
            )

        lines = [head, f"Contents: {body}."]

        if draft["issues"]:

            lines.append("Please note:")
            lines += [f"- {issue}" for issue in draft["issues"]]

        lines.append(
            f"Shall I save it to {path}? Say yes to save, show to read "
            "it first, or no to discard it."
        )

        return "\n".join(lines)

    def _show(self):

        draft = self._state["draft"]

        if draft["kind"] in ("essay", "report"):

            text = "\n\n".join(
                f"{heading.upper()}\n{body}"
                for heading, body in draft["sections"]
            )

        elif draft["kind"] == "presentation":

            text = "\n\n".join(
                f"SLIDE {i}: {s['title']}\n"
                + "\n".join(f"- {b}" for b in s["bullets"])
                + (f"\nNotes: {s['notes']}" if s["notes"] else "")
                for i, s in enumerate(draft["slides"], 2)
            )

        else:

            text = "\n\n".join(
                f"FILE {path}\n{content}" for path, content in draft["files"]
            )

        if len(text) > SHOW_LIMIT:
            text = text[:SHOW_LIMIT].rstrip() + "\n...(shortened)"

        self._touch()

        return text + "\n\nShall I save it, Sir? Say yes or no."

    def _save(self):

        draft = self._state["draft"]
        kind = draft["kind"]
        path = self._target_path(draft)

        os.makedirs(self.output_root, exist_ok=True)

        if kind in ("essay", "report"):
            doc_writers.write_docx(
                path, draft["title"], draft["sections"], kind=kind
            )
        elif kind == "presentation":
            doc_writers.write_pptx(path, draft["title"], draft["slides"])
        else:
            doc_writers.write_project(path, draft["files"])

        self._log("save", os.path.basename(path))
        self._state = None

        return f"Saved, Sir: {path}"

    @staticmethod
    def _missing_package_message(package):

        return (
            f"I need the {package} package for that, Sir. Please run "
            f"this in PowerShell, not here:  {doc_writers.INSTALL_HINT}\n"
            "Then ask me again."
        )


class _ModelUnavailable(Exception):
    pass