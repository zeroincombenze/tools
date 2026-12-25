#! /bin/bash
# -*- coding: utf-8 -*-
# Compare the source code of two repositories, or of a repository with the OCA one
# Read-only: the only thing it writes is the OCA copy in ~/tmp/<branch>/<repository>
#
# Usage: compare_own_repo.sh [-q] [-e EXT] [--all-ext] [-x PATH] [-U N] PATH_A PATH_B|OCA
#   compare_own_repo.sh -q ~/odoo12/crm OCA         # only totals and file names
#   compare_own_repo.sh ~/odoo12/crm OCA            # with the differences
#   compare_own_repo.sh ~/odoo8/mgmtsystem OCA/management-system
#
# Other types of file (.po, .html, .txt, ...) which differ are only counted; on a
# terminal the script asks which ones to compare.
# Exit status: 0 = no difference, 1 = differences, 2 = error
#
# It is made from the Claude skill compare_own_repo (scripts/compare_own_repo.py and
# scripts/prettier_fix.js): keep them aligned.
# Optional tools: black, node and prettier with its XML plugin. Without them the files
# are compared unformatted and listed at the end.
# Environment: COMPARE_OCA_ROOT = directory of OCA copies (default ~/tmp)

[[ $1 == -V ]] && echo "0.1.0" && exit 0
if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 7))' 2>/dev/null; then
    echo "This script requires python 3.7+" >&2
    exit 2
fi
WORK=$(mktemp -d "${TMPDIR:-/tmp}/compare_own_repo.XXXXXX") || exit 2
trap 'rm -rf "$WORK"' EXIT
trap 'exit 130' INT TERM

cat >"$WORK/compare_own_repo.py" <<'PYTHON_EOF'
#!/usr/bin/env python3
# Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
# License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
"""Compare the source code of two repositories (working trees), read-only.

The second one can be "OCA": the OCA repository with the same name and branch as the
first one, downloaded into ~/tmp/<branch>/<repository> and kept there.

- .md and .rst files are ignored
- .py, .xml and .js files are compared ignoring comments, docstrings, quote
  style, line splitting (with its trailing commas), spacing and empty lines;
  the indentation level counts only in .py
- the .py and .xml files that differ are first formatted in memory, by black and by
  prettier with its XML plugin: the files on disk are never changed
- style sheets (.css, .scss, .sass, .less) and .csv files are always compared too, line
  by line, ignoring spacing and empty lines (and comments, in the style sheets)
- every other file that differs is only listed, by extension, so that the user
  can choose; the chosen ones are compared with --ext / --all-ext

Exit status: 0 = no difference in the compared files, 1 = differences, 2 = error
"""

import argparse
import ast
import bisect
import datetime
import difflib
import os
import pwd
import re
import shutil
import subprocess
import sys
import tempfile
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor

try:
    import black
except ImportError:
    black = None

# Not $HOME: the activate of Odoo virtual environments changes it
HOME = pwd.getpwuid(os.getuid()).pw_dir
OCA_ROOT = os.environ.get("COMPARE_OCA_ROOT") or os.path.join(HOME, "tmp")
OCA_URL = "https://github.com/OCA/%s.git"
OCA_STAMP = "compare_own_repo.date"  # in .git: day of the last download
VENV_PYTHON = os.path.join(HOME, "devel/venv/bin/python")  # it has black
WORKERS = max(1, min(8, (os.cpu_count() or 2) // 2))
PRETTIER_OPTIONS = [
    "--no-config",
    "--no-editorconfig",
    "--print-width=88",
    "--xml-whitespace-sensitivity=ignore",
]
STYLES = (".css", ".scss", ".sass", ".less")
SOURCE = (".py", ".xml", ".js", ".csv", *STYLES)
DOCS = (".md", ".rst")
SKIP_DIRS = {".git", "__pycache__"}
JS_REGEX_KEYWORDS = {
    "return", "typeof", "case", "do", "else", "in", "of", "instanceof", "new",
    "delete", "void", "throw", "yield", "await",
}  # fmt: skip


class Unit:
    """Smallest compared piece of code: its key and the lines it comes from."""

    def __init__(self, key, lines):
        self.key = key
        self.lines = lines


def squeeze(text):
    """Ignore repeated spaces and, in a multi-line string, its empty lines."""
    if "\n" not in text:
        return re.sub(r"[ \t]+", " ", text)
    lines = [re.sub(r"(?<=\S)[ \t]+", " ", x.rstrip()) for x in text.split("\n")]
    return "\n".join(line for line in lines if line)


PY_TOKEN = re.compile(
    r"""(?P<str>(?P<prefix>[A-Za-z]{0,2})
        (?:'''(?:\\.|[^\\])*?'''|\"\"\"(?:\\.|[^\\])*?\"\"\"
        |'(?:\\.|[^'\\\n])*'|"(?:\\.|[^"\\\n])*"))
    |(?P<comment>\#[^\n]*)|(?P<join>\\\n)|(?P<nl>\n)|(?P<space>[^\S\n]+)
    |(?P<float>\d+\.\d*(?:[eE][+-]?\d+)?(?!\w)|\.\d+(?:[eE][+-]?\d+)?(?!\w))
    |(?P<word>\w+)|(?P<op>.)""",
    re.S | re.X,
)
PY_KEYWORDS = {
    "in", "return", "and", "or", "not", "is", "if", "else", "yield", "print",
    "lambda", "for", "assert", "del", "raise", "elif", "while", "await", "exec",
}  # fmt: skip


def py_string(token, prefix):
    """Return (mergeable, value) of a string literal, whatever its quotes."""
    body = token[len(prefix) :]
    size = 3 if body[:3] in ("'''", '"""') else 1
    prefix = prefix.lower().replace("u", "")
    body = squeeze(body[size:-size])
    if prefix in ("", "r", "b", "br", "rb"):
        quoted = body
        if "r" not in prefix:
            # protect the quotes that are not escaped, then evaluate
            quoted = re.sub(
                r"\\.|\"", lambda m: '\\"' if m[0] == '"' else m[0], body, flags=re.S
            )
        elif '"""' in body or body.endswith('"'):
            return False, prefix + body
        try:
            value = ast.literal_eval('%s"""%s"""' % (prefix, quoted))
            return isinstance(value, str), value
        except (SyntaxError, ValueError):
            pass
    return False, prefix + ":" + re.sub(r"\\(['\"])", r"\1", body)


def py_statements(src):
    """Yield (indentation level, [(kind, text, lines)]) for each statement."""
    tokens, depth, line, indents, column = [], 0, 1, [0], 0
    for match in PY_TOKEN.finditer(src + "\n"):
        kind, text = match.lastgroup, match.group()
        if match.group("str"):
            kind = "str"
        first, line = line, line + text.count("\n")
        if kind == "nl":
            if tokens and depth <= 0:
                yield len(indents) - 1, tokens
                tokens, depth = [], 0
            if not tokens:
                column = 0
            continue
        if kind == "space" and not tokens:
            column = len(text.expandtabs(8))
        if kind in ("space", "comment", "join"):
            continue
        if not tokens:
            while column < indents[-1]:
                indents.pop()
            if column > indents[-1]:
                indents.append(column)
        if kind == "float":
            kind, text = "word", repr(float(text))  # 1. is 1.0
        if kind == "op":
            depth += (text in "([{") - (text in ")]}")
        lines = set(range(first, line + 1))
        if kind == "str":
            mergeable, value = py_string(text, match.group("prefix"))
            last = tokens[-1] if tokens else None
            if mergeable and last and last[0] == "text":
                tokens[-1] = ("text", last[1] + value, last[2] | lines)
            else:
                tokens.append(("text" if mergeable else "str", value, lines))
        else:
            tokens.append((kind, text, lines))
    if tokens:
        yield len(indents) - 1, tokens


def drop_trailing_commas(tokens, python):
    """Remove the last comma before a bracket, unless it has a meaning."""
    out, stack = [], []
    for token in tokens:
        kind, text = token[0], token[1]
        if kind == "op" and text in "([{":
            last = out[-1] if out else None
            operand = last and (
                last[0] in ("text", "str")
                or (last[0] == "word" and last[1] not in PY_KEYWORDS)
                or (last[0] == "op" and last[1] in ")]}")
            )
            # "(x,)" and "a[x,]" are tuples, "f(x,)" and "[x,]" are not
            tuple_like = (text == "(" and not operand) or (text == "[" and operand)
            stack.append([0, python and tuple_like])
        elif kind == "op" and text == "," and stack:
            stack[-1][0] += 1
        elif kind == "op" and text in ")]}":
            commas, tuple_like = stack.pop() if stack else (0, False)
            if (
                len(out) > 1
                and out[-1][:2] == ("op", ",")
                and not (tuple_like and commas == 1)
                and not (out[-2][0] == "op" and out[-2][1] in ",[")
            ):
                out.pop()
        out.append(token)
    return out


def make_units(tokens, first_key, breaks):
    """Group the tokens in units that do not depend on the line splitting."""
    units, key, lines = [], list(first_key), set()

    def flush():
        nonlocal key, lines
        if lines:
            units.append(Unit(tuple(key), lines))
        key, lines = [], set()

    for kind, text, token_lines in tokens:
        if kind == "op" and text in ")]}":
            flush()
        key.append((kind, text))
        lines = lines | token_lines
        if kind == "op" and text in breaks:
            flush()
    flush()
    return units


def units_py(src):
    units = []
    for level, tokens in py_statements(src):
        if all(token[0] in ("text", "str") for token in tokens):
            continue  # a docstring
        if tokens[0][1] == "from":
            # "from x import (a, b)" is the same as "from x import a, b"
            tokens = drop_trailing_commas(tokens, False)
            tokens = [t for t in tokens if t[0] != "op" or t[1] not in "()"]
        units += make_units(drop_trailing_commas(tokens, True), [level], "([{,")
    return units


XML_TOKEN = re.compile(
    r"""(?P<comment><!--.*?-->)|<!\[CDATA\[(?P<cdata>.*?)\]\]>
    |(?P<tag></?[\w:.-]+(?:"[^"]*"|'[^']*'|[^'">])*>)
    |(?P<other><[?!][^>]*>)|(?P<text>[^<]+|<)""",
    re.S | re.X,
)
XML_ATTR = re.compile(
    r"""(?P<name>[^\s=/>"']+)\s*=\s*(?P<value>"[^"]*"|'[^']*')|[^\s=/>"']+|/?>|\S""",
    re.S,
)


def units_xml(src):
    units = []
    breaks = [match.start() for match in re.finditer("\n", src)]
    empty = False  # True just after a start tag

    def add(key, start, text):
        # text without the spaces around it, to point at the right lines
        start += len(text) - len(text.lstrip())
        first = bisect.bisect_left(breaks, start) + 1
        units.append(Unit(key, set(range(first, first + text.strip().count("\n") + 1))))

    for match in XML_TOKEN.finditer(src):
        text = match.group()
        if match.group("comment"):
            continue
        if text.startswith("</"):
            # "<a></a>" is the same as "<a/>"
            key = "/>" if empty else "".join(text.split())
            add(("tag", key), match.start(), text)
            empty = False
            continue
        if text.strip():
            empty = bool(match.group("tag")) and not text.endswith("/>")
        if match.group("tag"):
            for attr in XML_ATTR.finditer(text):
                if attr.group() == ">":
                    continue  # implied by what follows
                key = ("tag", attr.group())
                if attr.group("name"):
                    value = attr.group("value")[1:-1]
                    value = value.replace("&quot;", '"').replace("&apos;", "'")
                    key = ("attr", attr.group("name"), " ".join(value.split()))
                add(key, match.start() + attr.start(), attr.group())
        elif match.group("cdata") is not None:
            # it can be Python code: here lines and indentation count
            offset = match.start("cdata")
            for line in match.group("cdata").split("\n"):
                if line.strip():
                    add(("cdata", squeeze(line.rstrip())), offset, line)
                offset += len(line) + 1
        elif match.group("other"):
            key = " ".join(text.replace("'", '"').split()).replace(" ?>", "?>")
            key = re.sub(r"\s*=\s*", "=", key)
            add(("other", key), match.start(), text)
        elif text.strip():
            add(("text", " ".join(text.split())), match.start(), text)
    return units


def end_of_template(src, i):
    """Index after the JS template literal that starts at src[i]."""
    i += 1
    while i < len(src):
        if src[i] == "\\":
            i += 2
        elif src[i] == "`":
            return i + 1
        elif src.startswith("${", i):
            i, depth = i + 2, 1
            while i < len(src) and depth:
                if src[i] == "`":
                    i = end_of_template(src, i)
                    continue
                if src[i] in "'\"":
                    i = end_of_quoted(src, i, src[i])
                    continue
                depth += {"{": 1, "}": -1}.get(src[i], 0)
                i += 1
        else:
            i += 1
    return i


def end_of_quoted(src, i, quote):
    """Index after the string or regular expression that starts at src[i]."""
    i, in_class = i + 1, False
    while i < len(src) and src[i] != "\n":
        if src[i] == "\\":
            i += 2
            continue
        if src[i] == quote and not in_class:
            return i + 1
        if quote == "/":
            in_class = src[i] == "[" or (in_class and src[i] != "]")
        i += 1
    return i


def starts_regex(before):
    """True if a "/" after this code opens a regular expression."""
    before = before.rstrip()
    if not before:
        return True
    word = re.search(r"[\w$]+$", before)
    if word:
        return word.group() in JS_REGEX_KEYWORDS
    return before[-1] not in ")]}'\"`"


JS_WORD = re.compile(r"[\w$]+")
JS_OPERATOR = re.compile(
    r"\+\+|--|=>|\*\*|&&|\|\||\?\?|\?\.(?!\d)|\.\.\.|[=!]==?|<<|>>>?|."
)


def units_js(src):
    tokens, i, line, tail = [], 0, 1, ""
    while i < len(src):
        char, kind = src[i], "op"
        if char.isspace():
            line += char == "\n"
            i += 1
            continue
        if src.startswith("//", i):
            end = src.find("\n", i)
            i = len(src) if end < 0 else end
            continue
        if src.startswith("/*", i):
            end = src.find("*/", i + 2)
            end = len(src) if end < 0 else end + 2
            line += src.count("\n", i, end)
            i = end
            continue
        if char in "'\"":
            end, kind = end_of_quoted(src, i, char), "str"
        elif char == "`":
            end, kind = end_of_template(src, i), "template"
        elif char == "/" and starts_regex(tail):
            end, kind = end_of_quoted(src, i, "/"), "regex"
        elif JS_WORD.match(src, i):
            end, kind = JS_WORD.match(src, i).end(), "word"
        else:
            end = JS_OPERATOR.match(src, i).end()
        text = src[i:end]
        lines = set(range(line, line + text.count("\n") + 1))
        line += text.count("\n")
        tail = text[-40:]
        if kind == "str":
            text = squeeze(re.sub(r"\\(['\"])", r"\1", text[1:-1]))
        tokens.append((kind, text, lines))
        i = end
    return make_units(drop_trailing_commas(tokens, False), [], "([{},;")


CSS_TOKEN = re.compile(
    r"""(?P<keep>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|url\([^)\n]*\))|/\*.*?\*/""",
    re.S,
)
# scss, sass and less have also the comments from "//" to the end of the line
SCSS_TOKEN = re.compile(CSS_TOKEN.pattern + r"|(?<![^\s;{}])//[^\n]*", re.S)


def units_style(src, token):
    """Style sheets: line by line, without comments."""
    src = token.sub(
        lambda m: m.group("keep") or " " + "\n" * m.group().count("\n"), src
    )
    lines = enumerate(src.split("\n"), 1)
    return [Unit(" ".join(x.split()), {number}) for number, x in lines if x.strip()]


def units_css(src):
    return units_style(src, CSS_TOKEN)


def units_scss(src):
    return units_style(src, SCSS_TOKEN)


UNITS = {
    ".py": units_py,
    ".xml": units_xml,
    ".js": units_js,
    ".css": units_css,
    ".scss": units_scss,
    ".less": units_scss,
}


def read(path):
    with open(path, "rb") as fd:
        return fd.read()


def units_text(src):
    """Any other text file: line by line, without empty lines."""
    units = []
    for number, line in enumerate(src.split("\n"), 1):
        if line.strip():
            line = re.sub(r"(?<=\S)\s+", " ", line.rstrip().expandtabs(8))
            units.append(Unit(line, {number}))
    return units


class Parsed:
    """Source text, units to compare and original number of each line."""

    def __init__(self, src, ext):
        self.ext = ext
        self.src = src
        self.lines = src.split("\n")
        self.units = UNITS.get(ext, units_text)(src)
        self.numbers = None

    def keys(self):
        return [unit.key for unit in self.units]

    def content(self):
        """What a formatter must not change, to check its result."""
        if self.ext != ".py":
            return self.keys()
        # black adds and removes brackets and commas, and changes 0XFF to 0xff
        return [
            (part[0], part[1].lower())
            for key in self.keys()
            for part in key
            if isinstance(part, tuple) and part[1] not in ("(", ")", ",")
        ]

    def formatted(self, src):
        """Same file after the formatter, with the line numbers of this one.

        None if the formatter failed or lost something: never trust it blindly.
        """
        if src is None:
            return None
        new = Parsed(src, self.ext)
        if new.content() != self.content():
            return None
        new.numbers = {}
        if self.keys() == new.keys():
            blocks = [(0, 0, len(self.units))]
        else:
            matcher = difflib.SequenceMatcher(None, self.keys(), new.keys())
            blocks = matcher.get_matching_blocks()
        for old_pos, new_pos, size in blocks:
            for shift in range(size):
                old_lines = sorted(self.units[old_pos + shift].lines)
                new_lines = sorted(new.units[new_pos + shift].lines)
                if len(old_lines) != len(new_lines):
                    old_lines = [old_lines[0]] * len(new_lines)
                for old, line in zip(old_lines, new_lines):
                    new.numbers[line] = min(old, new.numbers.get(line, old))
        last = 1
        for line in range(1, len(new.lines) + 1):
            last = new.numbers.setdefault(line, last)
        return new


def decode(data):
    return data.decode("utf-8-sig", "replace").replace("\r\n", "\n")


def format_py(src):
    """Source formatted by black, None if black cannot parse it (Python 2)."""
    try:
        return black.format_str(
            src, mode=black.Mode(line_length=88, magic_trailing_comma=False)
        )
    except Exception:
        return None


def format_xml(sources):
    """Sources formatted by prettier, None for the ones it cannot parse."""
    node, prettier = shutil.which("node"), shutil.which("prettier")
    if not node or not prettier or not sources:
        return [None] * len(sources)
    prettier = os.path.realpath(prettier)
    fix = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prettier_fix.js")
    env = dict(os.environ, PRETTIER_ROOT=os.path.dirname(prettier))
    with tempfile.TemporaryDirectory(prefix="compare_own_repo.") as work:
        names = ["%d.xml" % number for number in range(len(sources))]
        for name, src in zip(names, sources):
            with open(os.path.join(work, name), "w", encoding="utf-8") as fd:
                fd.write(src)

        def run(chunk):
            return subprocess.run(
                [node, "-r", fix, prettier, *PRETTIER_OPTIONS, "--write", *chunk],
                cwd=work,
                env=env,
                capture_output=True,
                text=True,
            )

        chunks = [names[i::WORKERS] for i in range(WORKERS) if names[i::WORKERS]]
        with ThreadPoolExecutor(WORKERS) as pool:
            results = list(pool.map(run, chunks))
        # a formatted file is listed as "<name> 12ms", a wrong one as an error
        output = "\n".join(res.stdout for res in results)
        done = set(re.findall(r"^(\d+\.xml) \d+ms", output, re.M))
        out = []
        for name in names:
            with open(os.path.join(work, name), encoding="utf-8") as fd:
                out.append(fd.read() if name in done else None)
        return out


def format_all(pairs, pool):
    """Format the pairs of parsed files; return them and the names left as is."""
    texts = {}
    for ext in (".py", ".xml"):
        sources = [parsed.src for _, a, b in pairs if a.ext == ext for parsed in (a, b)]
        if ext == ".xml":
            texts[ext] = iter(format_xml(sources))
        elif black:
            texts[ext] = iter(list(pool.map(format_py, sources, chunksize=8)))
        else:
            texts[ext] = iter([None] * len(sources))
    out, raw = [], []
    for name, parsed_a, parsed_b in pairs:
        if parsed_a.ext in texts:
            text_a, text_b = next(texts[parsed_a.ext]), next(texts[parsed_a.ext])
            new_a, new_b = parsed_a.formatted(text_a), parsed_b.formatted(text_b)
            if new_a and new_b:
                parsed_a, parsed_b = new_a, new_b
            else:
                # both or none, or the format itself would be a difference
                raw.append(name)
        out.append((name, parsed_a, parsed_b))
    return out, raw


def list_files(root, excludes):
    """Relative paths of the files; what git ignores is left out."""
    names = []
    git = subprocess.run(
        ["git", "-C", root, "ls-files", "-z", "-co", "--exclude-standard"],
        capture_output=True,
    )
    if git.returncode == 0:
        names = [os.fsdecode(name) for name in git.stdout.split(b"\0") if name]
    if not names:
        for base, dirs, files in os.walk(root):
            dirs[:] = [name for name in dirs if name not in SKIP_DIRS]
            names += [os.path.relpath(os.path.join(base, f), root) for f in files]
    return {
        name
        for name in names
        if os.path.isfile(os.path.join(root, name))
        and not name.endswith(".pyc")
        and not any(name == x or name.startswith(x + "/") for x in excludes)
    }


def kind(name):
    """Extension of the file, or its whole name when it has none."""
    return os.path.splitext(name)[1].lower() or os.path.basename(name)


def diff_lines(sign, parsed, lines):
    out = []
    for line in sorted(lines):
        text = parsed.lines[line - 1].rstrip()
        if text:
            number = parsed.numbers[line] if parsed.numbers else line
            text = text if len(text) <= 300 else text[:300] + " [...]"
            out.append("%s %5d  %s" % (sign, number, text))
    return out


def render_diff(args):
    """Text of the differences: the lines the different units come from."""
    name, parsed_a, parsed_b, context = args
    if parsed_a is None:
        return "\n=== %s\nbinary files differ" % name
    units_a, units_b = parsed_a.units, parsed_b.units
    out = ["\n=== %s" % name]
    matcher = difflib.SequenceMatcher(
        None,
        parsed_a.keys(),
        parsed_b.keys(),
        # exact but slow algorithm only for files of a normal size
        autojunk=max(len(units_a), len(units_b)) > 2000,
    )

    def lines_of(units):
        return set().union(*(unit.lines for unit in units))

    changed_a = lines_of(
        unit
        for tag, a1, a2, _, _ in matcher.get_opcodes()
        if tag != "equal"
        for unit in units_a[a1:a2]
    )
    done_a, done_b = set(), set()
    for group in matcher.get_grouped_opcodes(context):
        out.append("@@")
        for tag, a1, a2, b1, b2 in group:
            lines_a = lines_of(units_a[a1:a2]) - done_a
            if tag == "equal":
                lines_a -= changed_a
                out += diff_lines(" ", parsed_a, lines_a)
            else:
                lines_b = lines_of(units_b[b1:b2]) - done_b
                out += diff_lines("-", parsed_a, lines_a)
                out += diff_lines("+", parsed_b, lines_b)
                done_b |= lines_b
            done_a |= lines_a
    return "\n".join(out)


def print_only(label, names, other_names):
    """List one-side files; a top directory missing on the other side is 1 line."""
    other_tops = {name.split("/")[0] for name in other_names}
    whole, single = defaultdict(int), []
    for name in sorted(names):
        top = name.split("/")[0]
        if "/" in name and top not in other_tops:
            whole[top] += 1
        else:
            single.append(name)
    print("\nOnly in %s: %d files" % (label, len(names)))
    for top, count in sorted(whole.items()):
        print("  %s/  (whole directory, %d files)" % (top, count))
    for name in single:
        print("  %s" % name)


class OcaError(Exception):
    """The OCA repository cannot be used."""


def git(path, *args):
    """Run git in path and return its output."""
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    res = subprocess.run(
        ["git", "-C", path, *args], capture_output=True, text=True, env=env
    )
    if "could not read Username" in res.stderr:
        # GitHub asks for a login when the repository does not exist
        raise OcaError("repository not found on GitHub: %s" % args[-2])
    if res.returncode:
        raise OcaError("git %s: %s" % (args[0], res.stderr.strip()))
    return res.stdout.strip()


def describe(path):
    """Branch and number of uncommitted files of a directory, if it is in git."""
    try:
        branch = git(path, "branch", "--show-current") or "detached"
        changes = git(path, "status", "--porcelain", ".").splitlines()
    except OcaError:
        return ""
    return "  (%s, %d uncommitted files)" % (branch, len(changes))


def odoo_branch(top):
    """Odoo version of a repository: from its branch, else from odooNN in path."""
    match = re.match(r"(\d+\.\d+)([-_].*)?$", git(top, "branch", "--show-current"))
    if match:
        return match.group(1)
    match = re.search(r"/odoo(\d+)(/|$)", top)
    if match:
        return "6.1" if match.group(1) == "6" else match.group(1) + ".0"
    raise OcaError("no Odoo version in the branch or in the path of %s" % top)


def oca_directory(path_a, wanted):
    """Download or reuse the OCA repository; return the path matching path_a."""
    top = git(path_a, "rev-parse", "--show-toplevel")
    branch = odoo_branch(top)
    name = wanted.partition("/")[2].strip("/")
    if not name:
        try:
            url = git(top, "config", "--get", "remote.origin.url")
        except OcaError:
            url = top
        name = re.sub(r"\.git$", "", re.split(r"[/:]", url.rstrip("/"))[-1])
    if not re.fullmatch(r"[\w-][\w.-]*", name):
        raise OcaError("wrong repository name: %s" % name)
    target = os.path.join(OCA_ROOT, branch, name)
    if os.path.realpath(top) == os.path.realpath(target):
        raise OcaError("the first repository is the OCA copy itself")
    today = datetime.date.today().isoformat()
    stamp = os.path.join(target, ".git", OCA_STAMP)
    if not os.path.exists(target):
        action = "downloaded now"
        parent = os.path.dirname(target)
        os.makedirs(parent, exist_ok=True)
        clone = ["clone", "-q", "--depth", "1", "--single-branch", "-b", branch]
        try:
            git(parent, *clone, OCA_URL % name, target)
        except OcaError:
            if not os.listdir(parent):
                os.rmdir(parent)
            raise
    else:
        if not os.path.isdir(os.path.join(target, ".git")):
            raise OcaError("%s exists but is not a git repository" % target)
        origin = git(target, "config", "--get", "remote.origin.url")
        if not re.search(r"[/:]OCA/%s(\.git)?/?$" % re.escape(name), origin, re.I):
            raise OcaError("%s is not a copy of OCA/%s: %s" % (target, name, origin))
        if git(target, "branch", "--show-current") != branch:
            raise OcaError("%s is not on branch %s" % (target, branch))
        if git(target, "status", "--porcelain"):
            raise OcaError("%s has local changes" % target)
        if os.path.exists(stamp) and read(stamp).decode().strip() == today:
            action = "already downloaded today"
        else:
            action = "older copy, updated now"
            git(target, "fetch", "-q", "origin", branch)
            git(target, "merge", "-q", "--ff-only", "FETCH_HEAD")
    if action != "already downloaded today":
        with open(stamp, "w") as fd:
            fd.write(today + "\n")
    print("OCA/%s %s: %s (%s)" % (name, branch, target, action))
    path_b = os.path.normpath(
        os.path.join(target, os.path.relpath(os.path.realpath(path_a), top))
    )
    if not os.path.isdir(path_b):
        raise OcaError("not present in OCA: %s" % path_b)
    return path_b


def main():
    parser = argparse.ArgumentParser(
        prog="compare_own_repo.sh", description=__doc__.split("\n")[0]
    )
    parser.add_argument("path_a", help="directory")
    parser.add_argument("path_b", help="directory, OCA or OCA/<repository>")
    parser.add_argument("-q", "--quiet", action="store_true", help="only file names")
    parser.add_argument(
        "-e", "--ext", default="", help="other extensions to compare: .csv,.po"
    )
    parser.add_argument(
        "--all-ext", action="store_true", help="compare all the other files too"
    )
    parser.add_argument(
        "-x", "--exclude", action="append", default=[], help="path to leave out"
    )
    parser.add_argument("-U", "--context", type=int, default=4)
    args = parser.parse_args()
    if re.match(r"oca(/|$)", args.path_b, re.I) and os.path.isdir(args.path_a):
        try:
            args.path_b = oca_directory(args.path_a, args.path_b)
        except OcaError as err:
            print("Error: %s" % err, file=sys.stderr)
            return 2
    for path in (args.path_a, args.path_b):
        if not os.path.isdir(path):
            parser.error("directory not found: %s" % path)
    root_a, root_b = os.path.realpath(args.path_a), os.path.realpath(args.path_b)
    if root_a == root_b:
        parser.error("the two paths are the same directory")
    excludes = [path.strip("/") for path in args.exclude]
    files_a, files_b = list_files(root_a, excludes), list_files(root_b, excludes)
    chosen = set(SOURCE) | {ext.strip() for ext in args.ext.split(",") if ext.strip()}

    only_a, only_b, modified, pairs, same = [], [], [], [], 0
    pending = defaultdict(lambda: [0, 0, 0])
    for name in sorted(files_a | files_b):
        ext = kind(name)
        if ext in DOCS:
            continue
        compared = args.all_ext or ext in chosen
        if name not in files_b or name not in files_a:
            in_a = name in files_a
            if compared:
                (only_a if in_a else only_b).append(name)
            else:
                pending[ext][1 if in_a else 2] += 1
            continue
        data_a = read(os.path.join(root_a, name))
        data_b = read(os.path.join(root_b, name))
        if data_a == data_b:
            same += compared
        elif not compared:
            pending[ext][0] += 1
        elif b"\0" in data_a or b"\0" in data_b:
            modified.append((name, None, None))
        else:
            parsed_a, parsed_b = (Parsed(decode(x), ext) for x in (data_a, data_b))
            if parsed_a.keys() == parsed_b.keys():
                same += 1
            else:
                pairs.append((name, parsed_a, parsed_b))
    with ProcessPoolExecutor(WORKERS) as pool:
        pairs, raw = format_all(pairs, pool)
        for name, parsed_a, parsed_b in pairs:
            if parsed_a.keys() == parsed_b.keys():
                same += 1
            else:
                modified.append((name, parsed_a, parsed_b))
        modified.sort(key=lambda item: item[0])
        diffs = []
        if not args.quiet:
            work = [(*item, args.context) for item in modified]
            diffs = list(pool.map(render_diff, work))

    print("A = %s%s" % (root_a, describe(root_a)))
    print("B = %s%s" % (root_b, describe(root_b)))
    print(
        "Same: %d  Modified: %d  Only in A: %d  Only in B: %d"
        % (same, len(modified), len(only_a), len(only_b))
    )
    if only_a:
        print_only("A", only_a, files_b)
    if only_b:
        print_only("B", only_b, files_a)
    if modified:
        print("\nModified: %d files" % len(modified))
        for name, _, _ in modified:
            print("  %s" % name)
    if pending:
        print("\nOther files that differ, NOT compared (see --ext, --all-ext):")
        print("  %-20s %9s %9s %9s" % ("type", "modified", "only A", "only B"))
        for ext, counts in sorted(pending.items()):
            print("  %-20s %9d %9d %9d" % (ext, *counts))
    if raw:
        print("\nCompared without formatting (formatter missing or failed):")
        for name in raw:
            print("  %s" % name)
    for diff in diffs:
        print(diff)
    return 1 if only_a or only_b or modified else 0


if __name__ == "__main__":
    if black is None and os.path.exists(VENV_PYTHON) and "VENV_TRIED" not in os.environ:
        os.environ["VENV_TRIED"] = "1"
        os.execv(VENV_PYTHON, [VENV_PYTHON, os.path.abspath(__file__), *sys.argv[1:]])
    sys.exit(main())
PYTHON_EOF

cat >"$WORK/prettier_fix.js" <<'JS_EOF'
// Copyright 2026 Zeroincombenze srls <https://www.zeroincombenze.it>
// License LGPL-3.0-or-later (https://www.gnu.org/licenses/lgpl).
// Preloaded by node: every plugin must use the prettier that is running. A plugin
// with its own copy of another major version makes prettier write empty files.
const Module = require("module");
const path = require("path");
const root = process.env.PRETTIER_ROOT;
const resolve = Module._resolveFilename;
Module._resolveFilename = function (request, ...args) {
  if (request === "prettier" || request.startsWith("prettier/")) {
    request = path.join(root, request.slice("prettier".length));
  }
  return resolve.call(this, request, ...args);
};
JS_EOF

ENGINE=(python3 "$WORK/compare_own_repo.py")
ask=1
for x in "$@"; do
    [[ $x =~ ^(-e.*|--ext|--ext=.*|--all-ext|-h|--help)$ ]] && ask=0
done
# Nobody to ask to: just compare
if [[ $ask -eq 0 || ! -t 0 || ! -t 1 ]]; then
    "${ENGINE[@]}" "$@"
    exit $?
fi

"${ENGINE[@]}" "$@" >"$WORK/output"
sts=$?
if [[ $sts -ne 2 ]] && grep -q "^Other files that differ, NOT compared" "$WORK/output"; then
    sed -n '/^Other files that differ, NOT compared/,/^$/p' "$WORK/output"
    echo "Which ones to compare too? Types separated by comma (i.e. .po,.pot), \"all\","
    read -r -p "or just Enter for none: " ans
    ans="${ans// /}"
    if [[ $ans == "all" ]]; then
        "${ENGINE[@]}" --all-ext "$@"
        exit $?
    elif [[ -n $ans && $ans != "none" ]]; then
        "${ENGINE[@]}" --ext="$ans" "$@"
        exit $?
    fi
fi
cat "$WORK/output"
exit $sts
