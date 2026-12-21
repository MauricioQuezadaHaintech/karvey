"""The guards of the hook dispatcher (architecture §1.3, §3.2..§3.5).

Each guard is a function ``guard(ctx) -> Decision | None`` called by ``karvey_hooks.dispatch`` in
the §1.3 order (first block wins). ``None`` means "nothing to say" (allow, silent). Every
subprocess call is an argv list (§3.1 rule 1). Critical output is ASCII (``[karvey] …``).

    protect-paths   always on, also outside a Karvey project (the state dirs are protected
                    wherever they live); fail closed.
    approval        UserPromptSubmit: records the human's approval marker (D-01, D-10, D-11);
                    fail open (no marker is the safe side).
    plan-gate       opt-in (``enforcement.plan_gate_hook``): Edit/Write and the write /
                    destructive command classes of §3.4 need a live marker; fail closed.
    git-flow        opt-in (``enforcement.git_flow_hook``): the §3.4 rule table on the target
                    repository of each segment; fail closed when enabled.
    prod-gate       ON by default (D-02): a merge into the production set needs the human prod
                    approval of the change being released (``check-prod``); fail closed.

Configuration that can weaken a guard is read from the reviewed line (§3.5) through the small
local helpers below (``project_wc`` / ``project_reviewed`` / ``enforcement``). They are the
minimal subset of the settings resolver that ``karvey-config.py`` (lane B, E1.F7) owns; the
orchestrator reconciles them at merge (finding F-10).
"""
import fnmatch
import glob as globmod
import importlib.util
import json
import os
import posixpath
import re
import shlex
import subprocess
import time
from pathlib import Path

from . import PLUGIN_ROOT, SCRIPTS_DIR, approval, audit, clones, hookio, restcalls
from . import project as pj


class Decision:
    """A guard's verdict. ``audit`` asks the dispatcher to log an *allow* too (prod-gate)."""

    __slots__ = ("decision", "message", "stdout", "record", "audit")

    def __init__(self, decision, message="", stdout=None, record=None, audit=False):
        self.decision, self.message, self.stdout = decision, message, list(stdout or [])
        self.record, self.audit = record or {}, audit

    @classmethod
    def allow(cls, stdout=None, record=None, audit=False):
        return cls("allow", stdout=stdout, record=record, audit=audit)

    @classmethod
    def block(cls, message, record=None):
        return cls("block", message=message, record=record)


EDIT_TOOLS = frozenset({"Edit", "Write", "MultiEdit", "NotebookEdit"})


# --------------------------------------------------------------------------- shared helpers
def env_expand(text, env, home=None):
    """``text`` with ``~``, ``$HOME`` and the hook-relevant variables expanded (others kept)."""
    if not isinstance(text, str):
        return text
    home = home if home is not None else env.get("HOME") or os.path.expanduser("~")
    if text == "~" or text.startswith("~/"):
        text = home + text[1:]
    names = {"HOME": home}
    for k in ("CLAUDE_PLUGIN_ROOT", "CLAUDE_PROJECT_DIR", "KARVEY_COMPAT_MARKER", "TMPDIR", "XDG_STATE_HOME"):
        if env.get(k):
            names[k] = env[k]
    for k, v in names.items():
        text = text.replace("${%s}" % k, v).replace("$" + k + "/", v + "/")
        if text.endswith("$" + k):
            text = text[: -len(k) - 1] + v
    return text


def seg_path(seg, text, env):
    """An argument of ``seg`` as an absolute, normalised path (None when it cannot be resolved)."""
    t = env_expand(text, env)
    if not t or "$" in t or "`" in t:
        return None
    if not t.startswith("/"):
        if not seg.cwd:
            return None
        t = posixpath.join(seg.cwd, t)
    return posixpath.normpath(t)


def realpath(p):
    try:
        return os.path.realpath(p)
    except (OSError, ValueError):
        return p


def under(path, base):
    if not path or not base:
        return False
    path, base = posixpath.normpath(path), posixpath.normpath(base)
    return path == base or path.startswith(base.rstrip("/") + "/")


# --------------------------------------------------------------------------- config (§3.5), local helpers
def _memo(ctx, key, fn):
    if key not in ctx.cache:
        ctx.cache[key] = fn()
    return ctx.cache[key]


def project_wc(ctx, root=None):
    """``(data, error)`` of the working copy's ``project.json`` of ``root`` (default ctx.root)."""
    root = root or ctx.root
    if root is None:
        return None, "no project"
    return _memo(ctx, ("wc", str(root)), lambda: pj.load_project_json(root))


def project_reviewed(ctx, root=None, production=None):
    """``(data, status)`` of ``project.json`` on ``origin/{production}`` (local ref, no fetch)."""
    root = root or ctx.root
    if root is None:
        return None, "no project"
    return _memo(ctx, ("rev", str(root), production),
                 lambda: pj.read_reviewed_project_json(root, production=production))


enforcement = pj.enforcement_of  # the §3.5 rules live in karvey_lib/project.py (shared with the dashboard)


def _reviewed(ctx, root):
    return lambda: project_reviewed(ctx, root)


def reviewed_setting(ctx, key, root=None):
    """``enforcement.<key>`` from the reviewed line, or None."""
    return pj.reviewed_value(key, _reviewed(ctx, root))


def opt_in_enabled(ctx, key, root=None):
    """git-flow / plan-gate: on if ``true`` in the working copy OR on the reviewed line (§3.5)."""
    if ctx.force_enabled:
        return True
    root = root or ctx.root
    if root is None:
        return False
    wc, _ = project_wc(ctx, root)
    return pj.opt_in_state(key, wc, _reviewed(ctx, root))


def active_change(ctx, root=None):
    root = root or ctx.root
    if root is None:
        return {"change": None, "reason": "none", "candidates": []}
    return _memo(ctx, ("active", str(root)), lambda: pj.active_change(root, project=project_wc(ctx, root)[0]))


def ttl_min(ctx, root=None):
    """``plan_marker_ttl_min`` from the reviewed line, else the default; clamped (D-07)."""
    return approval.clamp_ttl(reviewed_setting(ctx, "plan_marker_ttl_min", root))


# --------------------------------------------------------------------------- protect-paths
PROTECT_MSG = ("[karvey] BLOCK protect-paths: approval comes only from the human's message (D-01). "
               "The Karvey approval markers, release ledger and plugin files are written only by the "
               "hooks and the state tool; wait for the human to approve in their own message.")
# notify-last.json and approvals/notify also name the notification record and its human confirmation
# outside git (the XDG state dir, D-16 / F-15)
STATE_NEEDLES = ("karvey/approvals", "karvey/ledger", ".git/karvey", "notify-last.json", "approvals/notify")
READ_ONLY = frozenset({"find", "cat", "ls", "head", "tail", "stat", "wc", "file", "less", "more", "grep", "egrep",
                       "fgrep", "rg", "jq", "test", "[", "diff", "cmp", "sha256sum", "shasum", "md5sum",
                       "readlink", "realpath", "basename", "dirname", "du", "tree"})
_FIND_WRITES = ("-delete", "-exec", "-execdir", "-ok", "-okdir", "-fprint", "-fprint0", "-fprintf", "-fls")
# commands that change files they name: which arguments count (None = every non-option argument)
MUTATORS = {"cp": "last", "install": "last", "ln": "last", "rsync": "last", "mv": None, "rm": None,
            "rmdir": None, "touch": None, "tee": None, "truncate": None, "chmod": None, "chown": None,
            "unlink": None, "mkdir": None, "shred": None, "dd": "of", "patch": None}


def _compat(env):
    v = env.get("KARVEY_COMPAT_MARKER") or ""
    return env_expand(v, env) if v.strip() else ""


def _plugin_roots(env):
    roots = {realpath(str(PLUGIN_ROOT))}
    if env.get("CLAUDE_PLUGIN_ROOT"):
        roots.add(realpath(env_expand(env["CLAUDE_PLUGIN_ROOT"], env)))
    return {r for r in roots if r and r != "/"}


def _xdg_state_root(env):
    x = env.get("XDG_STATE_HOME")
    base = x if x and x.startswith("/") else posixpath.join(env.get("HOME") or os.path.expanduser("~"),
                                                              ".local", "state")
    return posixpath.join(base, "karvey")


def _state_needles(env):
    needles = list(STATE_NEEDLES)
    c = _compat(env)
    if c:
        needles += [c, posixpath.basename(c.rstrip("/"))]
    return [n for n in needles if n]


def _hits(text, needles):
    if not isinstance(text, str) or not text:
        return None
    for n in needles:
        if n in text:
            return n
    return None


def _unquote(text):
    return text.replace("'", "").replace('"', "").replace("\\", "")


def _mutated_args(seg):
    """The arguments a mutating command writes to (``[]`` for read-only or unknown commands)."""
    name = seg.argv0
    args = seg.argv[1:]
    if name in ("sed", "perl"):
        if any(a == "-i" or a.startswith("-i") or a == "--in-place" or a.startswith("--in-place=")
               or (name == "perl" and a.startswith("-") and not a.startswith("--") and "i" in a[1:])
               for a in args):
            return [a for a in args if not a.startswith("-")]
        return []
    rule = MUTATORS.get(name, "absent")
    if rule == "absent":
        return []
    pos = [a for a in args if not a.startswith("-")]
    if rule == "last":
        return pos[-1:]
    if rule == "of":
        return [a[3:] for a in args if a.startswith("of=")]
    return pos


# BUG-27: a glob or a shell variable in a path component names a protected directory without spelling it
# ("kar?ey", ".git/*/ledger", "D=karvey; .git/$D/…"). The shell expands them after the hook has checked.
GLOB_CHARS = frozenset("*?[")
PROTECTED_NAMES = ("karvey", "ledger", "approvals")
_VAR_RE = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*)\}?")
GLOB_MAX = 2000


def _subst_vars(text, variables):
    """``text`` with the command's own ``NAME=value`` assignments substituted (unknown names kept)."""
    if not isinstance(text, str) or "$" not in text:
        return text
    return _VAR_RE.sub(lambda m: variables.get(m.group(1), m.group(0)), text)


def _as_glob(text):
    """``text`` with every unresolved variable turned into ``*`` (what it could expand to)."""
    return _VAR_RE.sub("*", text).replace("$(", "*(").replace("`", "*")


def _names_protected_dir(text):
    """True when a path component that is a glob (with 2+ literal characters) or a variable could expand
    to a protected directory name, or when a wildcard component sits right under ``.git`` or right above
    ``ledger``/``approvals``."""
    comps = [c for c in _as_glob(text).split("/") if c]
    for i, c in enumerate(comps):
        if not (set(c) & GLOB_CHARS):
            continue
        literal = len([ch for ch in c if ch not in GLOB_CHARS])
        if literal >= 2 and any(fnmatch.fnmatchcase(n, c) for n in PROTECTED_NAMES):
            return True
        prev_git = i > 0 and comps[i - 1].endswith(".git")
        next_state = i + 1 < len(comps) and comps[i + 1] in ("ledger", "approvals")
        if (prev_git or next_state) and fnmatch.fnmatchcase("karvey", c):
            return True
    return False


def _glob_expand(path):
    """The paths a glob in ``path`` matches now (``[]`` without glob characters)."""
    if not path or not (set(path) & GLOB_CHARS):
        return []
    out = []
    for i, p in enumerate(globmod.iglob(path)):
        if i >= GLOB_MAX:
            break
        out.append(p)
    return out


def _in_state_dir(p, env):
    return bool(_hits(p.rstrip("/") + "/", ("/karvey/approvals/", "/karvey/ledger/", "/.git/karvey/"))) or \
        under(p, _xdg_state_root(env))


TEXT_COMMANDS = frozenset({"echo", "printf"})
MESSAGE_SUBS = frozenset({"commit", "tag", "notes", "stash", "merge", "revert"})


def _free_text_args(seg):
    """Indexes of ``seg.argv`` that are message text, never paths (BUG-39): every argument of echo/printf
    (their output goes through a redirection, which is still checked) and the ``-m``/``--message`` value
    of a git commit, tag, note, stash, merge or revert."""
    if seg.argv0 in TEXT_COMMANDS:
        return set(range(1, len(seg.argv)))
    out = set()
    if seg.argv0 == "git" and seg.git and seg.git.get("sub") in MESSAGE_SUBS:
        for i, a in enumerate(seg.argv):
            if a in ("-m", "--message") and i + 1 < len(seg.argv):
                out.add(i + 1)
            elif a.startswith("--message=") or (a.startswith("-m") and len(a) > 2 and not a.startswith("--")):
                out.add(i)
    return out


# BL-64 / BUG-139 (REQ-HF-016): segments that may sit beside a read-only listing of a protected path —
# they neither write nor take a path from it. Wrappers that run their input (xargs, tee, a shell) are absent.
LISTING_TEXT = frozenset({"echo", "printf", "true", ":"})
LISTING_FORMATTERS = frozenset({"jq", "sort", "uniq", "column", "head", "tail", "wc", "cut", "tr", "nl"})
_PY_FORMATTERS = (("-m", "json.tool"),)


def _listing_safe(seg):
    """True when ``seg`` cannot write: a READ_ONLY command, text output, a path-less formatter or a read-only
    ``git`` subcommand, each without a write redirection (``/dev/null`` aside)."""
    for r in seg.redirects:
        if r.target and r.op in (">", ">>", ">|", "&>", "&>>", "<>") and r.target not in ("/dev/null",):
            return False
        if r.op == ">&" and r.target and not r.target.isdigit() and r.target not in ("-", "/dev/null"):
            return False
    name = seg.argv0
    args = seg.argv[1:]
    if name in READ_ONLY or name in LISTING_TEXT:
        return True
    if name in LISTING_FORMATTERS:
        return all(a.startswith("-") or name in ("jq", "cut", "tr") for a in args) and not any(
            a in ("-i", "--in-place", "-o", "--output") or a.startswith("--output=") for a in args)
    if name in ("python3", "python") and tuple(args) in _PY_FORMATTERS:
        return True
    if name == "git" and seg.git and (seg.git.get("sub") or "") in READ_ONLY_GIT:
        return True
    return False


def protect_paths(ctx):
    env = ctx.env
    needles = _state_needles(env)
    plugin_roots = _plugin_roots(env)
    compat = _compat(env)
    if ctx.event == "pre-edit":
        raw = ctx.payload.file_path_raw
        path = ctx.payload.file_path
        if not raw and not path:
            return None
        cands = {p for p in (path, realpath(path) if path else None) if p}
        for p in cands:
            if _hits(p + "/", ("/karvey/approvals/", "/karvey/ledger/", "/.git/karvey/")) or \
                    under(p, _xdg_state_root(env)) or (compat and p in (compat, realpath(compat))) or \
                    any(under(p, r) for r in plugin_roots):
                return Decision.block(PROTECT_MSG, record={"reason": "edit of a protected path", "path": p})
            common = pj.git_common_dir(posixpath.dirname(p)) if os.path.isdir(posixpath.dirname(p)) else None
            if common is not None and under(p, str(common / "karvey")):
                return Decision.block(PROTECT_MSG, record={"reason": "edit of the Karvey state dir"})
        return None
    # pre-bash
    cmd = ctx.payload.command or ""
    if not cmd.strip():
        return None
    parsed = ctx.parsed
    expanded_raw = env_expand(cmd, env)
    if parsed.unparsed:
        if _hits(cmd, needles) or _hits(_unquote(expanded_raw), needles):
            return Decision.block(PROTECT_MSG, record={"reason": "unparsed command names a protected path"})
        return None
    variables = {}
    for seg in parsed.segments:
        variables.update({k: v for k, v in seg.assignments.items() if isinstance(v, str)})
        free = _free_text_args(seg)
        texts = [env_expand(_subst_vars(a, variables), env) for i, a in enumerate(seg.argv) if i not in free]
        targets = [env_expand(_subst_vars(r.target, variables), env) for r in seg.redirects
                   if r.target and r.op in (">", ">>", ">|", "&>", "&>>", "<>", ">&")]
        # BUG-27: globs and variables that could name a protected directory (not read-only commands)
        if seg.argv0 not in READ_ONLY or targets:
            for t in (texts[1:] if seg.argv0 not in READ_ONLY else []) + targets:
                if _names_protected_dir(t):
                    return Decision.block(PROTECT_MSG, record={"reason": "glob or variable names a protected path"})
                full = seg_path(seg, t, env) if "$" not in t else None
                for p in _glob_expand(full):
                    if _in_state_dir(p, env) or _in_state_dir(realpath(p), env):
                        return Decision.block(PROTECT_MSG, record={"reason": "glob expands into a protected path"})
        # the state dirs and the compat marker: any mention, except by a read-only command
        if seg.argv0 not in READ_ONLY or any(_hits(t, needles) for t in targets):
            joined = " ".join(texts + targets)
            if _hits(joined, needles) or _hits(_unquote(joined), needles):
                return Decision.block(PROTECT_MSG, record={"reason": "command names a protected path"})
        elif seg.argv0 == "find" and any(a in _FIND_WRITES for a in seg.argv):
            if _hits(" ".join(texts), needles):
                return Decision.block(PROTECT_MSG, record={"reason": "command names a protected path"})
        # the plugin root: only writes (running the plugin's own scripts is normal)
        writes = [seg_path(seg, _subst_vars(a, variables), env) for a in _mutated_args(seg)] + \
                 [seg_path(seg, _subst_vars(r.target, variables), env) for r in seg.redirects
                  if r.target and r.op in (">", ">>", ">|", "&>", "&>>", "<>") or
                  (r.op == ">&" and r.target and not r.target.isdigit() and r.target != "-")]
        for w in [x for w in writes for x in ([w] + _glob_expand(w))]:
            if w and any(under(w, root) or under(realpath(w), root) for root in plugin_roots):
                return Decision.block(PROTECT_MSG, record={"reason": "write under the plugin root"})
    # a needle hidden by quoting across words (``karvey/"approvals"``) in the whole command, message text aside
    reduced = []
    for seg in parsed.segments:
        free = _free_text_args(seg)
        tail = seg.words[len(seg.words) - len(seg.argv):] if seg.argv else []
        reduced += [w.raw for w in seg.words[:len(seg.words) - len(tail)]]
        reduced += [w.raw for i, w in enumerate(tail) if i not in free]
        reduced += [r.target for r in seg.redirects if r.target]
    if _hits(_unquote(env_expand(" ".join(reduced), env)), [n for n in needles if "/" in n]) and not all(
            _listing_safe(s) for s in parsed.segments):
        return Decision.block(PROTECT_MSG, record={"reason": "command names a protected path"})
    return None


# --------------------------------------------------------------------------- plan-gate (§3.4)
PLAN_MSG = ("[karvey] BLOCK plan-gate: %s. This is a consequential action (D-47): present the plan with it and "
            "wait for the human's approval; the approval hook records it and it lasts until the plan ends or the human "
            "says stop.")
NULL_TARGETS = frozenset({"/dev/null", "/dev/stdout", "/dev/stderr", "/dev/tty", "-"})
WRITE_OPS = frozenset({">", ">>", ">|", "&>", "&>>", "<>"})
SQL_CLIENTS = frozenset({"psql", "mysql", "mariadb", "sqlcmd", "sqlite3", "sqlplus", "bq", "clickhouse-client",
                         "cockroach", "duckdb", "osql", "isql", "snowsql", "trino", "presto"})
_SQL_DROP = re.compile(r"\bdrop\s+(table|database|schema)\b", re.I)
_SQL_TRUNC = re.compile(r"\btruncate\s+(table\s+)?[\w.\[\]\"`]+", re.I)
_SQL_DELETE = re.compile(r"\bdelete\s+from\s+[\w.\[\]\"`]+(?P<rest>[^;]*)", re.I)
_RAW_WRITE = re.compile(r"(^|[^0-9&>])>>?\|?\s*(?!&|/dev/null|/dev/std(out|err))[^\s&|;]")
_RAW_DESTRUCTIVE = re.compile(
    r"\brm\s+-[a-zA-Z]*[rR]|\brm\s+--recursive|\bgit\s+(clean|reset\s+--hard|push\s+.*(--force|-f\b))|"
    r"\bsed\s+(-[a-zA-Z]*i|--in-place)|\bperl\s+-[a-zA-Z]*i|\btruncate\b|\bfind\b.*\s-(delete|exec)|"
    r"\bdrop\s+(table|database)\b|\bdelete\s+from\b|\bterraform\s+(destroy|apply\s.*-destroy)|"
    r"\b(az|gcloud|kubectl)\b.*\sdelete\b|\baws\b.*\s(delete-|rm\b|rb\b)", re.I)


def _is_write_redirect(r):
    if r.op in WRITE_OPS:
        return bool(r.target) and r.target not in NULL_TARGETS and not r.target.startswith("/dev/fd/")
    if r.op == ">&":  # N>&M and >&2 duplicate a descriptor; `>& file` writes a file
        t = r.target or ""
        return bool(t) and not t.isdigit() and t != "-" and t not in NULL_TARGETS
    return False


def _sql_text(seg):
    parts = list(seg.argv[1:])
    for i, a in enumerate(seg.argv[1:-1], start=1):  # D-47: a script file is read (unreadable: gated)
        if a in ("-i", "-f", "--file", "--input-file") or (seg.argv0 == "sqlite3" and a == ".read"):
            path = seg.argv[i + 1]
            full = path if os.path.isabs(path) else os.path.join(seg.cwd or os.getcwd(), path)
            try:
                with open(full, encoding="utf-8", errors="replace") as fh:
                    parts.append(fh.read(512 * 1024))
            except OSError:
                parts.append("EXEC unreadable-script")
    for r in seg.redirects:  # mysql < script.sql
        if r.op == "<" and r.target:
            full = r.target if os.path.isabs(r.target) else os.path.join(seg.cwd or os.getcwd(), r.target)
            try:
                with open(full, encoding="utf-8", errors="replace") as fh:
                    parts.append(fh.read(512 * 1024))
            except OSError:
                parts.append("EXEC unreadable-script")
    parts += [r.body for r in seg.redirects if getattr(r, "body", None)]
    parts += [r.target for r in seg.redirects if r.op == "<<<" and r.target]
    return "\n".join(p for p in parts if isinstance(p, str))


_SQL_WRITE = re.compile(r"\b(insert\s+into|update\s+[\w.\[\]\"`]+\s+set|delete\s+from|merge\s+into|drop|truncate|"
                        r"alter|create|grant|revoke|exec|execute|call|replace\s+into|upsert|copy\s+[\w.\"]+\s+from|"
                        r"vacuum|reindex)\b", re.I)


def _proc_patterns(ctx):
    """``(write, read)`` procedure-name patterns: ``enforcement.db_write_procs`` (working copy or reviewed line:
    it only adds gating) and ``enforcement.db_read_procs`` (reviewed line only: it frees procedures)."""
    if ctx is None:
        return [], []
    root = ctx.root

    def pats(v):
        return [re.compile(x, re.I) for x in (v or []) if isinstance(x, str) and x.strip() and len(x) <= 200
                and _compiles(x)] if isinstance(v, list) else []
    wc, _ = project_wc(ctx, root) if root is not None else (None, None)
    write = pats(pj.enforcement_of(wc).get("db_write_procs")) + pats(reviewed_setting(ctx, "db_write_procs", root)
                                                                    if root is not None else None)
    read = pats(reviewed_setting(ctx, "db_read_procs", root)) if root is not None else []
    return write, read


def _compiles(x):
    try:
        re.compile(x)
        return True
    except re.error:
        return False


def _sql_class(text, ctx=None):
    """D-47: a statement that writes data or schema (a SELECT or a SHOW is free)."""
    if _SQL_DROP.search(text):
        return "SQL DROP"
    if _SQL_TRUNC.search(text):
        return "SQL TRUNCATE"
    for d in _SQL_DELETE.finditer(text):
        if not re.search(r"\bwhere\b", d.group("rest"), re.I):
            return "SQL DELETE without WHERE"
    body = _strip_sql_literals(_strip_sql_comments(text))
    for m in _SQL_WRITE.finditer(body):
        word = m.group(1).split()[0].lower()
        if word in ("exec", "execute", "call"):  # D-47: a read procedure is investigation; a write one is not
            name = re.match(r"\s*(?:@\w+\s*=\s*)?([\w.\[\]\"]+)", body[m.end():])
            proc = (name.group(1) if name else "").lower()
            short_name = proc.rsplit(".", 1)[-1].strip("[]\"")
            write_p, read_p = _proc_patterns(ctx)
            if proc and any(r.search(short_name) for r in write_p):
                return "SQL %s %s (a write procedure, enforcement.db_write_procs)" % (word.upper(), proc)
            if proc and any(r.search(short_name) for r in read_p):
                continue
            if not proc or _WRITE_PROC.search(short_name):
                return "SQL %s %s (may write data)" % (word.upper(), proc or "?")
            continue
        return "SQL %s (writes data or schema)" % word.upper()
    if re.search(r"(^|\s)(\\i|\\ir|\\include|source|\.read)\s", text or ""):
        return "SQL script included by the client (cannot be read)"
    return None


_WRITE_PROC = re.compile(r"(post|put|ins|upd|del|set|save|create|delete|update|merge|import|purge|clean|fix|"
                         r"load|sync|write|drop|insert|remove|alter|grant|reset|migrat|seed|truncat|archive|move|"
                         r"close|approve|send)", re.I)


def _strip_sql_literals(text):
    return re.sub(r"'(?:[^']|'')*'|N'(?:[^']|'')*'", "''", text or "")


def _strip_sql_comments(text):
    return re.sub(r"--[^\n]*|/\*.*?\*/", " ", text or "", flags=re.S)


def _flag(args, short, long=()):
    """``short`` appears as a flag (alone or combined: ``-rf``) or one of ``long``."""
    for a in args:
        if a in long or any(a.startswith(x + "=") for x in long):
            return True
        if a.startswith("-") and not a.startswith("--") and short in a[1:]:
            return True
    return False


def destructive_class(seg):
    """The §3.4 destructive class of one segment, or None."""
    n, args = seg.argv0, seg.argv[1:]
    if n == "rm" and (_flag(args, "r", ("--recursive",)) or _flag(args, "R")):
        return "recursive rm"
    if n == "git" and seg.git:
        sub, ga = seg.git.get("sub"), seg.git.get("args") or []
        if sub == "clean":
            return "git clean"
        if sub == "reset" and "--hard" in ga:
            return "git reset --hard"
        if sub == "checkout" and "--" in ga:
            return "git checkout --"
        if sub == "restore" and ("--staged" not in ga and "-S" not in ga or "--worktree" in ga or "-W" in ga):
            return "git restore"
        if sub == "push" and (any(a in ("-f", "--force", "--mirror") or a.startswith("--force") for a in ga)
                              or any(a.startswith("+") for a in ga if not a.startswith("-"))):
            return "git push --force"
    if n == "sed" and any(a == "-i" or a.startswith("-i") or a == "--in-place" or a.startswith("--in-place=")
                          or (a.startswith("-") and not a.startswith("--") and "i" in a[1:] and len(a) <= 4)
                          for a in args):
        return "sed -i"
    if n == "perl" and _flag(args, "i"):
        return "perl -i"
    if n == "truncate":
        return "truncate"
    if n == "find" and ("-delete" in args or any(a in ("-exec", "-execdir", "-ok", "-okdir") and i + 1 < len(args)
                                                  and posixpath.basename(args[i + 1]) in ("rm", "rmdir", "unlink",
                                                                                          "shred")
                                                  for i, a in enumerate(args))):
        return "find -delete"
    if n in SQL_CLIENTS:
        c = _sql_class(_sql_text(seg))
        if c:
            return c
    if n in ("terraform", "tofu") and args:
        if args[0] == "destroy" or (args[0] == "apply" and "-destroy" in args):
            return "terraform destroy"
    if n in ("az", "gcloud") and "delete" in args:
        return "%s delete" % n
    if n == "aws" and any(a.startswith("delete-") or a in ("rm", "rb") for a in args[:3]):
        return "aws delete"
    if n == "kubectl" and "delete" in args[:2]:
        return "kubectl delete"
    return None


_PKG = {"apt": ("install", "remove", "purge", "upgrade", "dist-upgrade", "full-upgrade", "autoremove"),
        "apt-get": ("install", "remove", "purge", "upgrade", "dist-upgrade", "autoremove"),
        "dnf": ("install", "remove", "erase", "upgrade", "update"), "yum": ("install", "remove", "erase", "update"),
        "zypper": ("install", "in", "remove", "rm", "update", "up"), "apk": ("add", "del", "upgrade"),
        "pacman": ("-S", "-R", "-U", "-Syu"), "brew": ("install", "uninstall", "remove", "upgrade", "reinstall"),
        "winget": ("install", "uninstall", "upgrade"), "choco": ("install", "uninstall", "upgrade"),
        "scoop": ("install", "uninstall", "update"), "snap": ("install", "remove", "refresh"),
        "flatpak": ("install", "uninstall", "update"), "gem": ("install", "uninstall", "update"),
        "cargo": ("install", "uninstall"), "go": ("install",), "pipx": ("install", "uninstall", "upgrade", "inject"),
        "dotnet": ("tool",)}
_DEPLOY = [("func", "azure", "functionapp", "publish"), ("az", "webapp", "deploy"), ("az", "webapp", "up"),
           ("az", "functionapp", "deploy"), ("az", "functionapp", "deployment"), ("az", "containerapp", "up"),
           ("az", "containerapp", "update"), ("az", "acr", "build"), ("az", "staticwebapp", "deploy"),
           ("az", "deployment"), ("az", "stack"), ("docker", "push"), ("podman", "push"), ("helm", "install"),
           ("helm", "upgrade"), ("helm", "uninstall"), ("helm", "rollback"), ("firebase", "deploy"),
           ("gcloud", "app", "deploy"), ("gcloud", "run", "deploy"), ("gcloud", "functions", "deploy"),
           ("pulumi", "up"), ("pulumi", "destroy"), ("serverless", "deploy"), ("sls", "deploy"), ("cdk", "deploy"),
           ("cdk", "destroy"), ("fly", "deploy"), ("flyctl", "deploy"), ("heroku", "releases:rollback"),
           ("eb", "deploy"), ("swa", "deploy"), ("azd", "up"), ("azd", "deploy"), ("azd", "provision"),
           ("azd", "down")]
_INFRA_VERBS = re.compile(r"^(create|delete|update|set|add|remove|purge|restore|start|stop|restart|scale|swap|"
                          r"assign|import|move|rotate|regenerate|reset|renew|deploy|apply|attach|detach|"
                          r"create-or-update|delete-.*|config)$")
_GIT_HISTORY = ("filter-branch", "filter-repo", "replace")
_VENV_BIN = re.compile(r"(^|/)[^/]*venv[^/]*/(bin|Scripts)/")


def _tracked(seg, paths):
    """The arguments of ``seg`` that are git-tracked files or folders (D-47: deleting tracked work)."""
    out = []
    for p in paths:
        if not p or p.startswith("-") or "$" in p:
            continue
        full = p if os.path.isabs(p) else os.path.join(seg.cwd or os.getcwd(), p)
        d = full if os.path.isdir(full) else os.path.dirname(full) or "."
        if not os.path.isdir(d):
            continue
        rc, out_ = pj.git(["ls-files", "--error-unmatch", "--", full], d)
        if rc == 0 and out_.strip():
            out.append(p)
    return out


_READ_VERBS = frozenset({"show", "list", "get", "describe", "status", "logs", "log", "top", "version", "history",
                         "diff", "explain", "api-resources", "cluster-info", "wait", "query", "check", "export",
                         "download", "view", "search", "lint", "template", "plan", "validate", "output", "fmt",
                         "init", "graph", "providers", "tail", "list-*", "ls", "cat", "events", "inspect", "info"})
_TF_GLOBAL = re.compile(r"^-(chdir|help|version)")
_GLOBAL_WITH_ARG = {"kubectl": {"-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user", "-s",
                                "--server", "--token", "-l", "--selector"},
                    "helm": {"-n", "--namespace", "--kube-context", "--kubeconfig", "--repository-config"},
                    "docker": {"-H", "--host", "--context", "-c", "--config", "-l", "--log-level"}}
_MIGRATE = [("alembic", "upgrade"), ("alembic", "downgrade"), ("flyway", "migrate"), ("flyway", "clean"),
            ("liquibase", "update"), ("liquibase", "rollback"), ("dbmate", "up"), ("dbmate", "down"),
            ("sqlpackage", "/a:publish"), ("sqlpackage", "/action:publish")]
_HOSTS_LOCAL = re.compile(r"^https?://(localhost|127\.|0\.0\.0\.0|\[::1\])", re.I)


def _is_scratch(path, seg, ctx):
    """A path inside the temp folder (``/tmp``, ``$TMPDIR``) — scratch work, never the project."""
    if not path or "$" in path or "*" in path or ".." in path.split("/"):
        return False
    full = os.path.realpath(path if os.path.isabs(path) else os.path.join(seg.cwd or os.getcwd(), path))
    bases = {os.path.realpath("/tmp"), os.path.realpath("/var/tmp")}
    if ctx is not None and ctx.env.get("TMPDIR"):
        bases.add(os.path.realpath(ctx.env["TMPDIR"]))
    if not any(full.startswith(b + "/") for b in bases):
        return False
    d = full if os.path.isdir(full) else os.path.dirname(full)
    while d and not os.path.isdir(d):
        d = os.path.dirname(d)
    return clones.toplevel(d) is None  # a repository under the temp folder is not scratch


def _verb(n, args):
    """The first positional word of a CLI after its global options (D1 on D-47: `terraform -chdir=x apply`,
    `kubectl --context c -n ns apply`)."""
    with_arg = _GLOBAL_WITH_ARG.get(n, set())
    i = 0
    while i < len(args):
        a = args[i]
        if a.startswith("-"):
            i += 2 if (a in with_arg and "=" not in a) else 1
            continue
        return a, args[i + 1:]
    return "", []


def _venv_in(seg, ctx):
    """pip/uv run inside a virtual environment: a venv executable, ``VIRTUAL_ENV``, an activate earlier in the
    same call, ``uv`` (always a project venv), or a ``.venv``/``venv`` folder in the command's directory; never
    with ``--prefix``/``--root``/``--target``/``--user``/``--system``/``--break-system-packages``."""
    args = seg.argv[1:]
    if any(a in ("--prefix", "--root", "--target", "-t", "--user", "--system", "--break-system-packages") or
           a.startswith(("--prefix=", "--root=", "--target=")) for a in args):
        return False
    exe = seg.argv[0] if seg.argv else ""
    if _VENV_BIN.search(exe):
        real = os.path.realpath(os.path.join(seg.cwd or os.getcwd(), exe)) if not os.path.isabs(exe) else \
            os.path.realpath(exe)
        return bool(_VENV_BIN.search(real))
    if posixpath.basename(exe) == "uv":
        return True
    if ctx is not None and ctx.env.get("VIRTUAL_ENV"):
        return True
    if ctx is not None and re.search(r"(^|[;&|]\s*)(source|\.)\s+\S*(venv|\.venv)\S*/bin/activate",
                                     ctx.payload.command or ""):
        return True
    cwd = seg.cwd or os.getcwd()
    return any(os.path.isfile(os.path.join(cwd, d, "pyvenv.cfg")) for d in (".venv", "venv"))


def consequential_class(seg, ctx=None):
    """D-47 (REQ-HF-032): the consequential class of one segment, or None (free)."""
    n = posixpath.basename(seg.argv0 or "")
    args = seg.argv[1:]
    if n in ("sudo", "doas", "env", "command", "nice", "nohup", "time", "timeout") and args:
        return None  # the wrapped command is its own segment
    if n in SQL_CLIENTS and seg.op == "|" and ctx is not None:  # SQL from a pipe (D1 on D-47)
        segs = ctx.parsed.segments
        k = segs.index(seg) if seg in segs else -1
        prev = segs[k - 1] if k > 0 else None
        if prev is not None and posixpath.basename(prev.argv0 or "") in ("echo", "printf"):
            c = _sql_class(" ".join(prev.argv[1:]))
            return c
        return "SQL from a pipe (cannot be read)"
    if n in SQL_CLIENTS:  # with the project's procedure patterns
        c = _sql_class(_sql_text(seg), ctx)
        if c:
            return c
    c = destructive_class(seg)
    if c in ("sed -i", "perl -i"):
        c = None  # an in-place edit is a file edit (plan_gate_edits)
    if c == "truncate":
        c = "truncate of a tracked file" if _tracked(seg, [a for a in args if not a.startswith("-")]) else None
    if c == "recursive rm":  # D-47: rm -rf is consequential, except inside a scratch location (D7)
        targets = [a for a in args if not a.startswith("-")]
        if targets and all(_is_scratch(t, seg, ctx) for t in targets):
            c = None
    if c:
        return c
    if n in ("rm", "unlink", "shred") and _tracked(seg, args):
        return "delete of a tracked file"
    if n == "mv" and _tracked(seg, [a for a in args if not a.startswith("-")]):
        return "move or overwrite of a tracked file"
    if n == "xargs" and any(posixpath.basename(a) in ("rm", "unlink", "shred", "git") for a in args):
        return "xargs delete (targets cannot be read)"
    if n == "git" and seg.git:
        sub, ga = seg.git.get("sub"), seg.git.get("args") or []
        if sub == "rm":
            return "git rm"
        if sub in _GIT_HISTORY:
            return "git %s (history rewrite)" % sub
        if sub == "rebase" and any(a in ("-i", "--interactive", "--root") for a in ga):
            return "git rebase (history rewrite)"
        if sub == "push" and any(a.startswith(":") or a == "--delete" or a == "-d" for a in ga):
            return "git push that deletes a remote branch or tag"
        if sub == "tag" and any(a in ("-d", "--delete") for a in ga):
            return None
    if re.match(r"^(pip3?(\.\d+)?|uv|poetry|conda|mamba|pipx)$", n) or (
            re.match(r"^python3?(\.\d+)?$", n) and args[:2] == ["-m", "pip"]):
        rest = args[2:] if n.startswith("python") else args
        verb = next((a for a in rest if not a.startswith("-")), "")
        if n == "uv":
            sub = [a for a in rest if not a.startswith("-")][:2]
            if sub[:1] == ["tool"] and sub[1:2] == ["install"]:
                return "uv tool install (software change)"
            if sub[:1] != ["pip"] or sub[1:2] not in (["install"], ["uninstall"]):
                return None
            verb = sub[1]
        if verb in ("install", "uninstall", "add", "remove", "update", "upgrade", "inject"):
            if n == "pipx" or n in ("conda", "mamba") and "-n" not in args and "--prefix" not in args:
                return "%s %s (software change)" % (n, verb)
            return None if _venv_in(seg, ctx) else "%s %s outside a virtual environment (software change)" % (n, verb)
    if n in ("npm", "pnpm", "yarn", "bun") and (any(a in ("-g", "--global", "global") for a in args)):
        if any(a in ("install", "i", "add", "uninstall", "remove", "rm", "update", "upgrade", "link") for a in args):
            return "%s global install (software change)" % n
    if n in ("npm", "pnpm", "yarn") and args[:1] == ["publish"]:
        return "%s publish" % n
    if n in _PKG:
        verb = next((a for a in args if not a.startswith("-") or n == "pacman"), "")
        if verb in _PKG[n]:
            return "%s %s (software change)" % (n, verb)
    if n in ("az", "gh") and args[:1] == ["extension"] and len(args) > 1 and args[1] in (
            "add", "remove", "update", "install", "upgrade"):
        return "%s extension %s (software change)" % (n, args[1])
    if n == "code" and any(a in ("--install-extension", "--uninstall-extension") for a in args):
        return "editor extension change"
    for d in _DEPLOY:
        if (n,) + tuple(args[:len(d) - 1]) == d:
            return "deploy (%s)" % " ".join(d)
    if n in ("vercel", "netlify") and "--prod" in args:
        return "%s production deploy" % n
    for tool, verb in _MIGRATE:
        if n == tool and any(a.lower() == verb for a in args):
            return "%s %s (schema migration)" % (n, verb)
    if n in ("python", "python3") and "manage.py" in " ".join(args[:1]) and "migrate" in args:
        return "Django migrate (schema migration)"
    if n in ("npx", "prisma") and "prisma" in (args[:1] + [n]) and "migrate" in args and \
            any(a in ("deploy", "dev", "reset") for a in args):
        return "prisma migrate (schema migration)"
    if n == "dotnet" and args[:3] == ["ef", "database", "update"]:
        return "dotnet ef database update (schema migration)"
    if n in ("terraform", "tofu", "terragrunt"):
        verb, _r = _verb(n, args)
        if verb in ("apply", "destroy", "import", "state", "taint", "untaint", "run-all"):
            return "%s %s (infrastructure)" % (n, verb)
        return None
    if n in ("kubectl", "helm", "docker"):
        verb, rest = _verb(n, args)
        if n == "kubectl" and verb in ("apply", "delete", "patch", "scale", "replace", "create", "edit", "set",
                                       "label", "annotate", "drain", "cordon", "taint") or \
                n == "kubectl" and verb == "rollout" and rest[:1] and rest[0] in ("restart", "undo"):
            return "kubectl %s (infrastructure)" % verb
        if n == "helm" and verb in ("install", "upgrade", "uninstall", "rollback", "delete"):
            return "helm %s (infrastructure)" % verb
        if n == "docker" and (verb in ("push", "rmi") or verb == "system" and rest[:1] == ["prune"] or
                              verb in ("volume", "image", "container", "network") and rest[:1] in (["prune"], ["rm"])):
            return "docker %s (infrastructure)" % " ".join([verb] + rest[:1])
        return None
    if n in ("az", "gcloud") and len(args) >= 2:
        words = [a for a in args if not a.startswith("-")][:6]
        if words and words[0] in ("login", "logout", "account", "config", "auth", "version", "help", "find",
                                  "upgrade", "rest", "devops", "boards", "repos", "pipelines", "artifacts", "alias",
                                  "feedback", "survey", "interactive", "bicep") and not (
                n == "gcloud" and words[0] == "config" and False):
            return None
        if any(w in _READ_VERBS or w.startswith(("list-", "show-", "get-", "describe-")) for w in words[1:]):
            return None  # D7 on D-47: `az webapp config appsettings list` reads
        if any(_INFRA_VERBS.match(w) for w in words[1:]):
            return "%s %s (infrastructure)" % (n, " ".join(words[:3]))
    if n == "gcloud" and args[:2] == ["storage", "rm"] or n == "gsutil" and args[:1] in (["rm"], ["rb"]):
        return "bucket delete (infrastructure)"
    if n == "aws" and len(args) >= 2:
        if args[0] == "s3":
            if args[1] in ("rm", "rb", "mb") or args[1] in ("cp", "sync", "mv") and any(
                    a.startswith("s3://") for a in args[3:4] + args[-1:]):
                return "aws s3 %s (writes a bucket)" % args[1]
        elif re.match(r"^(create|delete|update|put|modify|terminate|run|start|stop|attach|detach|associate|"
                      r"disassociate|reboot|restore|import|register|deregister)", args[1]):
            return "aws %s %s (infrastructure)" % (args[0], args[1])
    if n == "gh" and args[:2] in (["repo", "delete"], ["repo", "archive"], ["release", "create"],
                                  ["release", "delete"], ["secret", "set"], ["secret", "delete"],
                                  ["variable", "set"], ["variable", "delete"], ["workflow", "run"]):
        return "gh %s (consequential)" % " ".join(args[:2])
    if n == "gam" and re.search(r"\b(delete|suspend|undelete|update|create|add|remove|transfer|wipe|deprov)\b",
                                " ".join(args)) and not re.search(r"\b(print|show|info|report)\b", " ".join(args[:3])):
        return "Workspace admin change (gam)"
    if n == "crontab" and any(a in ("-r", "-e") or not a.startswith("-") for a in args):
        return "crontab change"
    if n in ("systemctl", "service") and re.search(r"\b(stop|start|restart|reload|disable|enable|mask|kill)\b",
                                                   " ".join(args)):
        return "service change"
    if n in ("curl", "wget", "http", "https", "xh", "httpx") and ctx is not None:
        r = restcalls.parse_request(seg)
        if r is not None and (r.method or "GET").upper() == "DELETE" and not all(
                _HOSTS_LOCAL.match(u or "") for u in (r.urls or [r.url])):
            return "HTTP DELETE to a remote service"
    if re.match(r"^(python3?(\.\d+)?|node|ruby|perl|pwsh|powershell)$", n):
        script = " ".join(args)
        if re.search(r"(?i)\b(execute|exec|query|run|cursor)\w*\s*\(", script) and \
                _sql_class(script.replace("\\'", "'")):
            return "SQL write inside an inline script"
    if n in ("mongosh", "mongo") and re.search(r"\b(insert|update|delete|replace|drop|createIndex|"
                                                r"bulkWrite|remove)\w*\s*\(", " ".join(args)):
        return "MongoDB write"
    if n in ("redis-cli",) and any(a.upper() in ("DEL", "FLUSHALL", "FLUSHDB", "SET", "HSET", "EXPIRE", "UNLINK")
                                   for a in args):
        return "Redis write"
    if ctx is not None and n in ("gh", "glab", "az"):
        base = None
        if n == "gh" and args[:2] == ["pr", "create"]:
            base = _opt(args, "-B", "--base")
        elif n == "glab" and args[:2] == ["mr", "create"]:
            base = _opt(args, "-b", "--target-branch")
        elif n == "az" and args[:3] == ["repos", "pr", "create"]:
            base = _opt(args, "-t", "--target-branch")
        if args[:2] in (["pr", "create"], ["mr", "create"]) or args[:3] == ["repos", "pr", "create"]:
            if base is None:
                return "PR without an explicit base (it may target production)"
            base = _strip_heads(base.replace("refs/heads/", ""))
            root = ctx.root
            prods = set(ALWAYS_PRODUCTION)
            if root is not None:
                wc, _ = project_wc(ctx, root)
                _p, integ, prod = pj.branch_flow(wc or {})
                prods = production_set(ctx, root, integ, prod)
            if base in prods:
                return "PR to production (%s)" % base
    return None


def write_class(seg):
    for r in seg.redirects:
        if _is_write_redirect(r):
            return "write to %s" % r.target
    if seg.argv0 == "tee":
        files = [a for a in seg.argv[1:] if not a.startswith("-") and a not in NULL_TARGETS]
        if files:
            return "write to %s" % files[0]
    return None


def plan_edits_enabled(ctx):
    """D-47: file edits and write redirections are gated only with ``enforcement.plan_gate_edits: true``."""
    return opt_in_enabled(ctx, "plan_gate_edits", _gate_root(ctx)) if not ctx.force_enabled else \
        bool(ctx.env.get("KARVEY_PLAN_GATE_EDITS"))


def plan_classes(ctx):
    """The gated classes of this tool call (empty = not gated). D-47 (REQ-HF-032): consequential actions only;
    file edits and write redirections too when the project opts in with ``plan_gate_edits``."""
    edits = plan_edits_enabled(ctx)
    if ctx.event == "pre-edit":
        return ["file edit (%s)" % (ctx.payload.tool_name or "Edit")] if edits else []
    cmd = ctx.payload.command or ""
    if not cmd.strip():
        return []
    parsed = ctx.parsed
    if parsed.unparsed:  # conservative regex over the raw string (§3.2)
        if _RAW_DESTRUCTIVE.search(cmd) or _RAW_CONSEQUENTIAL.search(cmd) or (edits and _RAW_WRITE.search(cmd)):
            return ["unparsable command that may be consequential"]
        return []
    out = []
    for seg in parsed.segments:
        c = consequential_class(seg, ctx) or (edits and (destructive_class(seg) or write_class(seg))) or None
        if c:
            out.append(c)
    return out


_RAW_CONSEQUENTIAL = re.compile(r"\b(pip3?|npm|apt(-get)?|brew|winget|choco)\s+(install|uninstall|remove)|"
                                r"\b(terraform|tofu)\s+(apply|destroy)|\bkubectl\s+(apply|delete)|"
                                r"\bfunc\s+azure\s+functionapp\s+publish|\bgit\s+rm\b|"
                                r"\b(insert\s+into|update\s+\S+\s+set|delete\s+from|drop\s+table|alter\s+table)\b",
                                re.I)


def _gate_root(ctx):
    """The project whose marker counts: the edited file's project, else the session's."""
    if ctx.event == "pre-edit" and ctx.payload.file_path:
        r = _memo(ctx, ("root-of", ctx.payload.file_path),
                  lambda: pj.find_root(start=posixpath.dirname(ctx.payload.file_path)))
        if r is not None:
            return r
    return ctx.root


def plan_gate_enabled(ctx):
    return opt_in_enabled(ctx, "plan_gate_hook", _gate_root(ctx))


# BUG-154 (REQ-HF-031): saving a checkpoint or a handoff never needs a plan approval. Only these exact files,
# reached without a symlink or a ".." step, are exempt; markers, ledger, spec.json, decisions and code never are.
_CHANGE_CHECKPOINT = re.compile(r"^docs/spec/changes/[a-z0-9][a-z0-9-]{1,62}/checkpoint\.md$")


def _literal_abs(path, cwd):
    p = path if posixpath.isabs(path) else posixpath.join(cwd or os.getcwd(), path)
    return posixpath.normpath(p)


def checkpoint_paths(ctx, root):
    """The real paths a checkpoint save writes: the resolved profile's handoff, board and state (solo, team or
    legacy layout) and the project checkpoint; change checkpoints are matched by pattern."""
    def build():
        out = set()
        rr = os.path.realpath(str(root))
        out.add(posixpath.join(rr, "docs", "spec", "checkpoint.md"))
        try:
            from . import karvey_hooks as kh  # lazy: karvey_hooks imports this module
            res = livestate_mod().resolve_session_profile(rr, rr)
            if res.get("status") == "ok":
                pr = res["profile"]
                role = pr["role"]
                if pr["kind"] != "solo" and not re.match(r"^[a-z0-9][a-z0-9_-]{0,62}$", str(role)):
                    return out  # a role that is a path (../src/main) exempts nothing (D1 delta, M1)
                _n, profile, board = kh.profile_paths(pr["kind"], pr["root"], pr["cfg"], role)
                profile, board = os.path.realpath(profile), os.path.realpath(board)
                base = os.path.dirname(profile) if pr["kind"] == "solo" else os.path.dirname(os.path.dirname(profile))
                files = [os.path.join(profile, "handoff.md"), os.path.join(profile, "state.json"), board]
                ok_dirs = (profile, os.path.join(base, "board")) if pr["kind"] != "solo" else (profile,)
                rb = os.path.realpath(base)
                inside = rb == rr or rb.startswith(rr + "/")
                if pr["kind"] != "solo" and inside and os.path.realpath(base) != os.path.join(rr, "docs", "spec"):
                    return out  # an ops area inside the code repo, other than docs/spec (D1 delta, L1)
                for f in files:
                    if os.path.dirname(f) in ok_dirs:
                        out.add(f)
        except Exception:
            pass  # no profile resolved: only the checkpoint files are exempt
        return out
    return _memo(ctx, ("checkpoint-paths", str(root)), build)


def livestate_mod():
    from . import livestate
    return livestate


def _is_checkpoint_write(ctx, root, raw_path, cwd):
    if not raw_path or "$" in raw_path or "`" in raw_path or any(c in raw_path for c in "*?["):
        return False
    if ".." in raw_path.replace("\\", "/").split("/"):
        return False
    # the real path must be one of the exact files below (built from the real project root without resolving
    # anything inside it): a symlinked file or folder inside the project resolves elsewhere and is gated, while
    # a symlinked folder above the project (/tmp -> /private/tmp) is harmless
    path = os.path.realpath(_literal_abs(raw_path, cwd))
    rr = os.path.realpath(str(root))
    rel = posixpath.relpath(path, rr) if path.startswith(rr + "/") else None
    if rel is not None and _CHANGE_CHECKPOINT.match(rel):
        return True
    return path in checkpoint_paths(ctx, root)


def checkpoint_only(ctx, root):
    """True when every write of this tool call is a checkpoint/handoff save (BUG-154) and nothing else is gated."""
    if root is None:
        return False
    if ctx.event == "pre-edit":
        return _is_checkpoint_write(ctx, root, ctx.payload.file_path_raw or ctx.payload.file_path, ctx.payload.cwd)
    parsed = ctx.parsed
    if parsed.unparsed:
        return False
    seen = False
    for seg in parsed.segments:
        if destructive_class(seg):
            return False
        targets = [r.target for r in seg.redirects if _is_write_redirect(r)]
        if seg.argv0 == "tee":
            targets += [a for a in seg.argv[1:] if not a.startswith("-") and a not in NULL_TARGETS]
        for t in targets:
            if not _is_checkpoint_write(ctx, root, t, seg.cwd):
                return False
            seen = True
    return seen


def plan_gate(ctx):
    classes = plan_classes(ctx)
    if not classes:
        return None
    if checkpoint_only(ctx, _gate_root(ctx) or ctx.root):  # BUG-154: a checkpoint save needs no approval
        return None
    root = _gate_root(ctx)
    base = root or ctx.payload.cwd
    change = active_change(ctx, root)["change"] if root else None
    marker, scope, reasons = approval.find_valid(base, change=change, ttl_min=ttl_min(ctx, root) if root else None)
    if marker is not None and scope == approval.SCOPE_PROJECT and marker.get("session_id") and \
            ctx.payload.session_id and marker["session_id"] != ctx.payload.session_id:
        # D7 on D-47: a project-wide approval has no phase to close; it belongs to the session that gave it
        reasons[scope] = "a project-wide approval of another session"
        marker = None
    if marker is not None:
        approval.cross_check(base, marker, ctx.payload.transcript_path)
        return None
    why = "; ".join("%s: %s" % (k, v) for k, v in reasons.items())
    return Decision.block(PLAN_MSG % classes[0] + " (marker %s)" % why,
                          record={"reason": classes[0], "change": change, "marker": why})


# --------------------------------------------------------------------------- git targets (shared)
GIT_GATED = frozenset({"commit", "push", "merge", "cherry-pick", "revert", "am"})
GIT_BUILTINS = frozenset({
    "add", "am", "annotate", "apply", "archive", "bisect", "blame", "branch", "bundle", "cat-file", "checkout",
    "cherry", "cherry-pick", "clean", "clone", "commit", "config", "describe", "diff", "difftool", "fetch",
    "format-patch", "fsck", "gc", "grep", "help", "init", "log", "ls-files", "ls-remote", "ls-tree", "merge",
    "merge-base", "mv", "notes", "pull", "push", "range-diff", "rebase", "reflog", "remote", "reset", "restore",
    "rev-list", "rev-parse", "revert", "rm", "shortlog", "show", "show-ref", "sparse-checkout", "stash", "status",
    "submodule", "switch", "symbolic-ref", "tag", "update-ref", "version", "worktree", "for-each-ref",
    "name-rev", "var", "hash-object", "whatchanged", "maintenance", "prune", "repack"})


class GitTarget:
    """The repository one git segment acts on (§3.4 target resolution)."""

    __slots__ = ("dir", "git_dir", "work_tree", "unresolved", "sub", "args", "via_alias", "config", "origin")

    def __init__(self, seg):
        g = seg.git or {}
        self.dir, self.git_dir, self.work_tree = g.get("dir"), g.get("git_dir"), g.get("work_tree")
        self.unresolved = bool(g.get("unresolved")) or self.dir is None
        for v in (self.git_dir, self.work_tree):
            if isinstance(v, str) and ("$" in v or "`" in v):
                self.unresolved = True
        self.sub, self.args, self.via_alias = g.get("sub"), list(g.get("args") or []), None
        self.config = [c for c in (g.get("config") or []) if isinstance(c, str)]
        self.origin = None  # the alias segment this one was expanded from

    def prefix(self):
        a = []
        if self.git_dir:
            a += ["--git-dir", self.git_dir]
        if self.work_tree:
            a += ["--work-tree", self.work_tree]
        return a

    def git(self, ctx, *args):
        if self.unresolved or not self.dir or not os.path.isdir(self.dir):
            return 128, ""
        key = ("git", self.dir, tuple(self.prefix()), args)
        return _memo(ctx, key, lambda: pj.git(self.prefix() + list(args), self.dir))

    def config_dir(self):
        """Where the target's project config is looked up: the work tree, else the directory that
        holds ``--git-dir``/``GIT_DIR`` (``/x/.git`` → ``/x``), else the segment's directory."""
        if self.work_tree:
            return self.work_tree
        if self.git_dir:
            gd = posixpath.normpath(self.git_dir)
            return posixpath.dirname(gd) if posixpath.basename(gd) == ".git" else gd
        return self.dir

    def branch(self, ctx):
        rc, out = self.git(ctx, "symbolic-ref", "--quiet", "--short", "HEAD")
        return out if rc == 0 and out else None

    def toplevel(self, ctx):
        rc, out = self.git(ctx, "rev-parse", "--show-toplevel")
        if rc == 0 and out:
            return out
        return self.git_dir or self.dir

    def resolve_alias(self, ctx):
        """Replace an alias subcommand by what it runs (``git config --get alias.X``)."""
        if not self.sub or self.sub in GIT_BUILTINS or self.unresolved:
            return None
        inline = [c.split("=", 1)[1] for c in self.config
                  if "=" in c and c.split("=", 1)[0].lower() == "alias." + self.sub.lower()]
        if inline:  # BUG-28: `git -c alias.X=push X …`
            rc, val = 0, inline[-1]
        else:
            rc, val = self.git(ctx, "config", "--get", "alias." + self.sub)
        if rc != 0 or not val:
            return None
        self.via_alias = self.sub
        if val.startswith("!"):
            return val[1:] + (" " + " ".join(shlex.quote(a) for a in self.args) if self.args else "")
        try:
            words = shlex.split(val)
        except ValueError:
            return None
        if words:
            self.sub, self.args = words[0], words[1:] + self.args
        return None


def git_targets(ctx, parsed=None):
    """``[(segment, GitTarget)]`` for every git segment, aliases expanded (shell aliases parsed)."""
    from . import shellparse
    out = []
    parsed = parsed or ctx.parsed
    for seg in parsed.segments:
        if seg.argv0 != "git" or not seg.git:
            continue
        t = GitTarget(seg)
        script = t.resolve_alias(ctx)
        if script is not None:
            sub = shellparse.parse(script, cwd=t.dir)
            for s2 in sub.segments:
                if s2.argv0 == "git" and s2.git:
                    t2 = GitTarget(s2)
                    t2.via_alias = t.via_alias
                    t2.origin = seg
                    out.append((s2, t2))
            continue
        out.append((seg, t))
    return out


def flow_config(ctx, target_dir):
    """``(root, integration, production)`` for a target dir: its own Karvey project, else the
    session's; ``(None, None, None)`` when neither is a Karvey project."""
    root = None
    if target_dir and os.path.isdir(target_dir):
        root = _memo(ctx, ("root-of", target_dir), lambda: pj.find_root(start=target_dir))
    root = root or ctx.root
    if root is None:
        return None, None, None
    wc, _ = project_wc(ctx, root)
    _, integ, prod = pj.branch_flow(wc or {})
    return root, integ, prod


# git push long options (git accepts a unique prefix of any of them, BUG-50); those that take a value
PUSH_LONG = ("--all", "--branches", "--mirror", "--prune", "--dry-run", "--no-dry-run", "--porcelain", "--delete", "--tags",
             "--follow-tags", "--no-follow-tags", "--signed", "--no-signed", "--atomic", "--no-atomic",
             "--push-option", "--receive-pack", "--exec", "--repo", "--force", "--no-force", "--force-with-lease",
             "--no-force-with-lease", "--force-if-includes", "--no-force-if-includes", "--set-upstream",
             "--no-set-upstream", "--thin", "--no-thin", "--quiet", "--verbose", "--progress", "--no-progress",
             "--recurse-submodules", "--no-recurse-submodules", "--verify", "--no-verify", "--ipv4", "--ipv6",
             "--no-ipv4", "--no-ipv6", "--help")
PUSH_LONG_WITH_ARG = {"--repo", "--push-option", "--receive-pack", "--exec", "--recurse-submodules"}
PUSH_SHORT_WITH_ARG = {"o"}
UNKNOWN_FLAG = "?unknown"


def _push_long(name):
    """The canonical long option of ``name`` (an exact name or a unique prefix), else None."""
    if name in PUSH_LONG:
        return name
    hits = [o for o in PUSH_LONG if o.startswith(name)]
    return hits[0] if len(hits) == 1 else None


def _push_parse(args):
    """``(remote, refspecs, flags)`` of ``git push`` arguments. Long options are canonicalised from a
    unique prefix (``--mirro`` → ``--mirror``); an unknown one adds ``UNKNOWN_FLAG`` and its name.
    In a short cluster, ``-o`` takes the rest as its value (``-on`` is push-option ``n``, not a dry
    run); ``-n`` counts as a dry run only on its own (BUG-50)."""
    flags, pos, repo = set(), [], None
    i = 0
    while i < len(args):
        a = args[i]
        if a == "--":
            pos += args[i + 1:]
            break
        if a.startswith("--"):
            name, has_val = a.split("=", 1)[0], "=" in a
            canon = _push_long(name)
            if canon is None:
                flags.update((UNKNOWN_FLAG, name))
            elif canon == "--no-dry-run":  # BUG-51: the last one wins, as in git
                flags.difference_update(("--dry-run", "-n"))
            else:
                flags.add(canon)
                if canon in PUSH_LONG_WITH_ARG and not has_val:
                    if canon == "--repo" and i + 1 < len(args):
                        repo = args[i + 1]
                    i += 1
                elif canon == "--repo":
                    repo = a.split("=", 1)[1]
        elif a.startswith("-") and len(a) > 1:
            cluster = a[1:]
            for j, ch in enumerate(cluster):
                if ch in PUSH_SHORT_WITH_ARG:
                    flags.add("-" + ch)
                    if j == len(cluster) - 1:
                        i += 1  # the value is the next argument
                    break
                if ch == "n" and len(cluster) > 1:
                    continue  # a dry run is trusted only as a bare -n
                flags.add("-" + ch)
        else:
            pos.append(a)
        i += 1
    remote = pos[0] if pos else repo  # BUG-51: --repo names the remote when no positional one does
    return remote, pos[1:], flags


def _strip_heads(ref):
    for p in ("refs/heads/", "heads/"):
        if ref.startswith(p):
            return ref[len(p):]
    return ref


def push_destinations(args, head):
    """``[(src, dst, forced, delete)]`` for a push, ``[]`` for a bare push."""
    remote, specs, flags = _push_parse(args)
    forced_all = bool(flags & {"-f", "--force", "--force-with-lease", "--force-if-includes"})
    out = []
    for spec in specs:
        forced = forced_all or spec.startswith("+")
        spec = spec.lstrip("+")
        if spec == "@" or spec.startswith("@:"):  # BUG-28: `@` is git's name for HEAD
            spec = "HEAD" + spec[1:]
        if ":" in spec:
            src, dst = spec.split(":", 1)
        else:
            src, dst = spec, spec
        if src == "HEAD" and dst == "HEAD":
            dst = head or "HEAD"
        delete = src == "" or "--delete" in flags or "-d" in flags
        if delete and ":" not in spec:
            src = ""
        out.append((_strip_heads(src), _strip_heads(dst), forced, delete))
    return out, flags


# --------------------------------------------------------------------------- git-flow (§3.4)
DEPLOY_PATTERNS = (
    ("func", ("azure", "functionapp", "publish")),
    ("az", ("webapp", "up")),
    ("az", ("functionapp", "deployment", "source", "config-zip")),
    ("az", ("webapp", "deployment", "source", "config-zip")),
    ("firebase", ("deploy",)),
    ("gcloud", ("app", "deploy")),
    ("gcloud", ("run", "deploy")),
)


def manual_deploy(seg):
    n, args = seg.argv0, [a for a in seg.argv[1:] if not a.startswith("-")]
    for name, words in DEPLOY_PATTERNS:
        if n == name and tuple(args[:len(words)]) == words:
            return " ".join((name,) + words)
    if n == "vercel" and "--prod" in seg.argv:
        return "vercel --prod"
    if n == "netlify" and "deploy" in args[:1] and "--prod" in seg.argv:
        return "netlify deploy --prod"
    return None


def _gf_block(rule, repo, branch):
    return Decision.block("[karvey] BLOCK git-flow: %s (%s@%s)" % (rule, repo or "?", branch or "?"),
                          record={"reason": rule, "branch": branch})


def git_flow_enabled(ctx):
    """Runs when forced, or when the command has a git or deploy segment (cheap); whether the
    target's project has git-flow on is decided per segment in :func:`git_flow`."""
    if ctx.force_enabled:
        return True
    cmd = ctx.payload.command or ""
    return bool(re.search(r"\bgit\b|functionapp|webapp|vercel|netlify|firebase|gcloud", cmd))


def _gf_on(ctx, root):
    return ctx.force_enabled or opt_in_enabled(ctx, "git_flow_hook", root)


def git_flow(ctx):
    cmd = ctx.payload.command or ""
    parsed = ctx.parsed
    if parsed.unparsed:
        if _gf_on(ctx, ctx.root) and re.search(r"\bgit\b.*\b(commit|push|merge|cherry-pick|revert|am)\b", cmd):
            return _gf_block("cannot parse the command; rewrite it without unbalanced quotes", None, None)
        return None
    for seg in parsed.segments:
        d = manual_deploy(seg)
        if d and _gf_on(ctx, ctx.root):
            return _gf_block("manual deploy (%s) is forbidden; deploys run from the pipeline" % d, None, None)
    for seg, t in git_targets(ctx, parsed):
        if t.sub not in GIT_GATED:
            continue
        root, integ, prod = flow_config(ctx, t.config_dir())
        if root is None and not ctx.force_enabled:
            continue
        if not _gf_on(ctx, root):
            continue
        if ctx.force_enabled and root is None:  # legacy shim outside a project: the template defaults
            integ = ctx.env.get("KARVEY_BRANCH_INTEGRATION") or "dev"
            prod = ctx.env.get("KARVEY_BRANCH_PRODUCTION") or "master"
        if t.unresolved:
            return _gf_block("cannot resolve the target repository; rewrite without variables "
                             "(use a literal path with git -C or cd)", t.dir, None)
        prods = {prod} if prod else {"main", "master"}
        trunk = integ is not None and integ in prods
        protected = prods | ({integ} if integ else set())
        repo = t.toplevel(ctx)
        head = t.branch(ctx)
        how = " via alias %s" % t.via_alias if t.via_alias else ""
        if t.sub in ("commit", "cherry-pick", "revert", "am"):
            if t.sub != "commit" and any(a in ("--abort", "--quit", "--skip") for a in t.args):
                continue
            if head in protected:
                return _gf_block("%s%s on %s; work on a feature branch" % (t.sub, how, head), repo, head)
            continue
        if t.sub == "merge":
            if any(a in ("--abort", "--quit") for a in t.args):
                continue
            if head in prods:
                return _gf_block("merge%s on the production branch; merges into %s go through a PR" % (how, head),
                                 repo, head)
            continue
        # push
        dests, flags = push_destinations(t.args, head)
        if "--dry-run" in flags or "-n" in flags:
            continue
        if "--all" in flags or "--mirror" in flags:
            return _gf_block("push --all/--mirror also pushes the protected branches", repo, head)
        forced = bool(flags & {"-f", "--force", "--force-with-lease", "--force-if-includes"})
        if not dests:
            if head in prods or (trunk and head == integ):
                return _gf_block("bare push%s on the production branch" % how, repo, head)
            if forced and head in protected:
                return _gf_block("force push to %s" % head, repo, head)
            continue
        for src, dst, f, delete in dests:
            if "$" in dst or "`" in dst or "$" in src:
                return _gf_block("cannot resolve the push destination; rewrite without variables", repo, head)
            if dst in prods:
                return _gf_block("push to the production branch %s%s; it goes through a PR" % (dst, how), repo, head)
            if integ and dst == integ:
                if f or delete:
                    return _gf_block("force push or delete of the integration branch %s" % dst, repo, head)
                local_integ = src in (integ, "refs/heads/" + integ) or (src == "HEAD" and head == integ)
                if not local_integ:
                    return _gf_block("push of %s into the integration branch %s; merge locally into %s, then "
                                     "push %s" % (src or "?", dst, integ, integ), repo, head)
    return None


# --------------------------------------------------------------------------- prod-gate (§3.4, §3.2)
NET_BUDGET_S = 6.0          # within the 15 s pre-bash timeout (A-7)
_DEPLOY_TITLE = re.compile(r"^\[Deploy\] ([a-z0-9][a-z0-9-]{1,62})\b")
_PULL_MERGE = re.compile(r"(?:^|[\s/])repos/([^/\s]+/[^/\s]+)/pulls/(\d+)/merge\b")
_GRAPHQL_MERGE = re.compile(r"mergePullRequest|enablePullRequestAutoMerge", re.I)
_RAW_MERGE = re.compile(r"\bgh\b.*\bpr\b.*\bmerge\b|\baz\b.*\brepos\b.*\bpr\b.*\bupdate\b|\bglab\b.*\bmr\b.*"
                        r"\bmerge\b|\bgh\b.*\bapi\b.*(pulls/\d+/merge|mergePullRequest)|\bgit\b.*\bpush\b", re.I)
_MAYBE_MERGE = re.compile(r"\b(git|gh|glab|az)\b")  # aliases and wrappers (BUG-28): evaluated per candidate
_STATE_MOD = None


class Candidate:
    """A production-merge candidate: the command, the repo it acts on and how to find its base."""

    __slots__ = ("kind", "seg", "dir", "selector", "repo_arg", "dst", "src", "target", "fail", "deferred", "bound", "admin",
                 "repo_name", "org", "rest", "info")

    def __init__(self, kind, seg, **kw):
        self.kind, self.seg = kind, seg
        for k in ("dir", "selector", "repo_arg", "dst", "src", "target", "fail", "deferred", "bound", "admin", "repo_name",
                  "org", "rest", "info"):
            setattr(self, k, kw.get(k))


def _positional(args, with_arg):
    pos, i = [], 0
    while i < len(args):
        a = args[i]
        if a in with_arg:
            i += 2
            continue
        if not a.startswith("-"):
            pos.append(a)
        i += 1
    return pos


def _opt(args, *names):
    for i, a in enumerate(args):
        for n in names:
            if a == n and i + 1 < len(args):
                return args[i + 1]
            if a.startswith(n + "="):
                return a[len(n) + 1:]
    return None


GH_BUILTINS = frozenset({
    "alias", "api", "attestation", "auth", "browse", "cache", "co", "codespace", "completion", "config", "copilot",
    "extension", "gist", "gpg-key", "help", "issue", "label", "org", "pr", "project", "release", "repo", "ruleset",
    "run", "search", "secret", "ssh-key", "status", "variable", "workflow", "version", "--version", "--help",
    "preview", "agent-task"})
_GH_REF_WRITE = re.compile(r"(?:^|[\s/])repos/[^/\s]+/[^/\s]+/(merges|git/refs(?:/heads)?/?(\S*))")
_GRAPHQL_REF_WRITE = re.compile(r"\b(mergeBranch|updateRef|updateRefs|createCommitOnBranch|deleteRef)\b")
_PUSH_CONFIG = re.compile(r"^(remote\.[^=]*\.push|push\.default|remote\.pushdefault|branch\.[^=]*\.(pushremote|merge|"
                          r"remote))=", re.I)
WRAPPED_TOOLS = frozenset({"git", "gh", "glab", "az"})
_XARGS_WITH_ARG = frozenset({"-I", "-i", "-n", "-L", "-l", "-P", "-s", "-d", "-E", "-e", "-a", "--arg-file",
                             "--delimiter", "--max-args", "--max-lines", "--max-procs", "--max-chars",
                             "--replace", "--eof", "--process-slot-var"})


def gh_aliases(env):
    """``{name: expansion}`` of the gh CLI aliases (``aliases:`` in gh's ``config.yml``), best effort."""
    base = env.get("GH_CONFIG_DIR") or posixpath.join(
        env.get("XDG_CONFIG_HOME") or posixpath.join(env.get("HOME") or os.path.expanduser("~"), ".config"), "gh")
    out, inside = {}, False
    try:
        with open(posixpath.join(base, "config.yml"), encoding="utf-8") as fh:
            for line in fh:
                if not line.strip() or line.lstrip().startswith("#"):
                    continue
                if not line[:1].isspace():
                    inside = line.split(":", 1)[0].strip() == "aliases"
                    continue
                if inside and ":" in line:
                    k, v = line.strip().split(":", 1)
                    out[k.strip().strip("'\"")] = v.strip().strip("'\"")
    except (OSError, UnicodeDecodeError):
        pass
    return out


def _gh_write_method(a):
    m = _opt(a, "-X", "--method")
    if m:
        return m.upper() != "GET"
    return any(x in ("-f", "-F", "--field", "--raw-field", "--input") or x.startswith(("--field=", "--raw-field=",
               "--input=")) for x in a)


_GH_MERGE_VALUE = {"A": "author-email", "b": "body", "F": "body-file", "t": "subject", "R": "repo"}
_GH_MERGE_VALUE_LONG = frozenset(_GH_MERGE_VALUE.values()) | {"match-head-commit"}
_GH_MERGE_BOOL = {"d": "delete-branch", "m": "merge", "r": "rebase", "s": "squash", "h": "help"}
_GH_MERGE_BOOL_LONG = frozenset(_GH_MERGE_BOOL.values()) | {"admin", "auto", "disable-auto"}


def gh_merge_args(args):
    """BUG-173 (QA5): the arguments of ``gh pr merge`` read as gh (pflag) reads them — values of flags that take one
    are skipped, combined short flags (``-dR x``, ``-dRx``) are expanded, ``--flag=value`` and ``--bool=false`` are
    understood. ``fail`` is set (fail closed) for an unknown flag, a missing value, or ``-R``/``--repo`` or
    ``--match-head-commit`` given more than once, so the gate never checks one PR while gh merges another."""
    out = {"pos": [], "repo": None, "bound": None, "admin": False, "auto": False, "help": False, "fail": None}
    seen = {"repo": [], "match-head-commit": []}
    i, n = 0, len(args)

    def boolean(name, val):
        on = val is None or val.lower() not in ("false", "0", "f")
        if name in ("admin", "auto", "help"):
            out[name] = out[name] or on

    while i < n and not out["fail"]:
        a = args[i]
        if a == "--":
            out["pos"].extend(args[i + 1:])
            break
        if a.startswith("--"):
            name, eq, val = a[2:].partition("=")
            if name in _GH_MERGE_VALUE_LONG:
                if not eq:
                    if i + 1 >= n:
                        out["fail"] = "--%s without a value" % name
                        break
                    i += 1
                    val = args[i]
                if name in seen:
                    seen[name].append(val)
            elif name in _GH_MERGE_BOOL_LONG:
                boolean(name, val if eq else None)
            else:
                out["fail"] = "unknown option --%s" % name
        elif a.startswith("-") and len(a) > 1:
            j = 1
            while j < len(a):
                ch = a[j]
                if ch in _GH_MERGE_VALUE:
                    val = a[j + 1:]
                    if val.startswith("="):
                        val = val[1:]
                    if not val:
                        if i + 1 >= n:
                            out["fail"] = "-%s without a value" % ch
                            break
                        i += 1
                        val = args[i]
                    if _GH_MERGE_VALUE[ch] in seen:
                        seen[_GH_MERGE_VALUE[ch]].append(val)
                    break
                if ch in _GH_MERGE_BOOL:
                    if a[j + 1:j + 2] == "=":  # -d=false: a value for this boolean ends the word
                        boolean(_GH_MERGE_BOOL[ch], a[j + 2:])
                        break
                    boolean(_GH_MERGE_BOOL[ch], None)
                    j += 1
                    continue
                out["fail"] = "unknown option -%s" % ch
                break
        else:
            out["pos"].append(a)
        i += 1
    for name, key in (("repo", "repo"), ("match-head-commit", "bound")):
        if len(seen[name]) > 1:
            out["fail"] = out["fail"] or "--%s given more than once" % name
        elif seen[name]:
            out[key] = seen[name][0]
    if len(out["pos"]) > 1:
        out["fail"] = out["fail"] or "more than one PR named"
    return out


def _gh_candidate(seg, a, env, depth=0):
    """The candidate of one ``gh`` invocation with arguments ``a`` (aliases expanded once), or None."""
    if a[:2] == ["pr", "merge"]:
        p = gh_merge_args(a[2:])  # BUG-173 QA5: gh's own rules, not a first-match scan
        if p["help"] and not p["fail"]:
            return None  # gh only prints the help
        if p["fail"]:
            return Candidate("gh", seg, dir=seg.cwd, fail="the gh pr merge arguments cannot be read safely (%s); "
                                                         "write each option on its own" % p["fail"])
        sel = p["pos"][0] if p["pos"] else None
        repo_arg = p["repo"]
        return Candidate("gh", seg, dir=seg.cwd, selector=sel, repo_arg=repo_arg,
                         repo_name=repo_arg or _url_repo(sel),  # BUG-141: the PR's own repo
                         deferred=p["auto"], bound=p["bound"], admin=p["admin"])  # BUG-48
    if a[:1] == ["api"]:
        joined = " ".join(a[1:])
        m = _PULL_MERGE.search(joined)
        if m:
            return Candidate("gh", seg, dir=seg.cwd, selector=m.group(2), repo_arg=m.group(1), repo_name=m.group(1))
        if _GRAPHQL_MERGE.search(joined) or ("graphql" in a[1:2] and "@" in joined):
            return Candidate("gh", seg, dir=seg.cwd, fail="a GraphQL merge mutation cannot be resolved to a PR base; "
                                                          "merge through gh pr merge")
        if "graphql" in a[1:2] and _GRAPHQL_REF_WRITE.search(joined):  # BUG-28
            return Candidate("gh", seg, dir=seg.cwd, fail="a GraphQL mutation that writes a branch cannot be "
                                                          "verified; merge through gh pr merge")
        r = _GH_REF_WRITE.search(joined)
        if r and _gh_write_method(a[1:]):  # BUG-28: merges endpoint, ref create/update/delete
            if r.group(1) == "merges":
                dst = next((f.split("=", 1)[1] for f in a if f.startswith("base=")), None)
            else:
                dst = _strip_heads((r.group(2) or "").strip("/")) or None
            rm = re.search(r"repos/([^/\s]+/[^/\s]+)/", joined)
            return Candidate("gh-ref", seg, dir=seg.cwd, dst=dst, repo_name=rm.group(1) if rm else None)
        return _rest_candidate(seg)  # pending deployments and other REST forms (REQ-HF-012)
    if depth == 0 and a and a[0] not in GH_BUILTINS:  # BUG-28: gh aliases
        exp = gh_aliases(env).get(a[0])
        if exp:
            if exp.startswith("!"):
                if re.search(r"\b(merge|push|api)\b", exp):
                    return Candidate("gh", seg, dir=seg.cwd, fail="a gh shell alias that merges or pushes cannot be "
                                                                  "verified; run the gh command directly")
                return None
            try:
                words = shlex.split(exp)
            except ValueError:
                return None
            return _gh_candidate(seg, words + a[1:], env, depth + 1)
    return None


def _wrapped_command(seg):
    """The command ``xargs``/``parallel``/``find -exec`` runs (its words), or None."""
    a = seg.argv[1:]
    if seg.argv0 in ("xargs", "parallel"):
        i = 0
        while i < len(a) and a[i].startswith("-"):
            i += 2 if a[i] in _XARGS_WITH_ARG else 1
        return a[i:] or None
    if seg.argv0 == "find":
        for i, x in enumerate(a):
            if x in ("-exec", "-execdir", "-ok", "-okdir"):
                inner = []
                for y in a[i + 1:]:
                    if y in (";", "\\;", "+"):
                        break
                    inner.append(y)
                return inner or None
    return None


def implicit_push_dests(ctx, t, head):
    """BUG-28: where a push with no refspec goes, from the repository config: the remote's ``push``
    refspecs, else ``<branch>@{push}`` (push.default, upstream, pushRemote). Returns ``(dests, bulk)``;
    ``bulk`` names a configuration that pushes every matching branch (a configured mirror, ``push.default
    matching``; BUG-47), which names no single commit."""
    remote, _specs, _flags = _push_parse(t.args)
    if not remote and head:
        for key in ("branch.%s.pushRemote" % head, "remote.pushDefault", "branch.%s.remote" % head):
            rc, val = t.git(ctx, "config", "--get", key)
            if rc == 0 and val:
                remote = val
                break
    remote = remote or "origin"
    rc, mirror = t.git(ctx, "config", "--bool", "--get", "remote.%s.mirror" % remote)
    if rc == 0 and mirror.strip() == "true":
        return [], "a configured mirror (remote.%s.mirror)" % remote
    rc, specs = t.git(ctx, "config", "--get-all", "remote.%s.push" % remote)
    if rc == 0 and specs:
        return push_destinations(["_remote"] + specs.split(), head)[0], None
    rc, pdef = t.git(ctx, "config", "--get", "push.default")
    if rc == 0 and pdef.strip().lower() == "matching":
        return [], "push.default matching"
    if not head:
        return [], None
    rc, up = t.git(ctx, "rev-parse", "--symbolic-full-name", "%s@{push}" % head)
    if rc != 0 or not up:
        return [], None  # nothing is pushed (git itself refuses such a push)
    if up.startswith("refs/heads/"):  # a local remote path ("." remote)
        return [(head, up[len("refs/heads/"):], False, False)], None
    rc, names = t.git(ctx, "remote")
    for r in sorted((names or "").split(), key=len, reverse=True):  # BUG-50: remote names may contain "/"
        pre = "refs/remotes/%s/" % r
        if up.startswith(pre):
            return [(head, up[len(pre):], False, False)], None
    return [], "a push destination that cannot be resolved (%s)" % up


# BUG-173 (QA6): what makes gh act on another repo or host than the one the gate's own gh reads
# (GH_TOKEN and the like change the credential, not the target; GH_REPO is read as the repo instead)
_GH_STEER = re.compile(r"^(?:GH_HOST|GH_REPO|GH_CONFIG_DIR|GH_ENTERPRISE_.*|GIT_DIR|GIT_WORK_TREE|GIT_COMMON_DIR|"
                       r"GIT_CONFIG.*|GIT_CEILING_DIRECTORIES|GIT_EXEC_PATH|XDG_CONFIG_HOME|HOME|PATH)$")
# commands that can run text as shell or set a variable whose name the parser cannot see (QA7)
_ENV_OPAQUE = frozenset({"source", ".", "eval", "alias", "trap", "read", "mapfile", "readarray", "getopts", "enable",
                         "hash", "builtin"})
_ENV_DECLARE = frozenset({"export", "declare", "typeset", "local", "readonly", "unset"})


def _gh_env_steered(ctx, seg):
    """Why a ``gh pr merge`` cannot be tied to the PR the gate reads, or None. Parsed words (quotes removed), not text:
    a sensitive assignment on the command itself (``GH_REPO`` is read as the repo instead), or any other command in
    the call that changes the shell's environment or directory (``export``, ``source``, ``eval``…), including inside a
    function body."""
    bad = sorted(k for k in seg.assignments if _GH_STEER.match(k) and k != "GH_REPO")
    if bad:
        return "the call sets %s for gh, so the PR it merges cannot be verified; run gh pr merge without it" % ", ".join(bad)
    how = "; run gh pr merge on its own"
    for other in ctx.parsed.segments:
        if other is seg:
            continue
        name = other.argv0
        steered = sorted(k for k in other.assignments if _GH_STEER.match(k))
        if steered:  # a bare assignment (HOME=/x; gh …) or one on another command of the call
            return "the call sets %s next to gh pr merge%s" % (", ".join(steered), how)
        if name in _ENV_OPAQUE or (name == "printf" and "-v" in other.argv):
            return "the call runs %s next to gh pr merge, which can change the environment gh runs with%s" % (name, how)
        if name in _ENV_DECLARE:
            names = [w.split("=", 1)[0] for w in other.argv[1:] if not w.startswith("-")]
            if not names or any(not re.match(r"^[A-Za-z_][A-Za-z0-9_]*$", n) or _GH_STEER.match(n) for n in names):
                return "the call runs %s %s next to gh pr merge%s" % (name, " ".join(other.argv[1:3]), how)
        if name == "set" and ("allexport" in other.argv[1:] or any(
                w[:1] == "-" and w[1:2] != "-" and "a" in w[1:] for w in other.argv[1:])):
            return "the call runs set %s (every variable exported) next to gh pr merge%s" % (
                " ".join(other.argv[1:]), how)
    return None


def _lane_single_command(ctx, c):
    """QA7: the docs-only lane only for a call that is ``gh pr merge`` alone — no other command (a file write could
    change the remote gh resolves), no wrapper and no assignment other than a credential."""
    segs = list(ctx.parsed.segments)
    return (len(segs) == 1 and segs[0] is c.seg and not c.seg.wrappers
            and all(k in ("GH_TOKEN", "GITHUB_TOKEN") for k in c.seg.assignments))


def prod_candidates(ctx):
    """Every production-merge candidate segment of the command (§3.4)."""
    out = []
    for s2, t in git_targets(ctx):  # aliases expanded (BUG-28)
        if t.sub in ("push", "send-pack") and not any(c.seg is s2 for c in out):
            out.append(Candidate("git-push", s2, target=t))
    for seg in ctx.parsed.segments:
        a = seg.argv[1:]
        inner = _wrapped_command(seg)
        if inner and posixpath.basename(inner[0]) in WRAPPED_TOOLS and re.search(
                r"\b(push|send-pack|merge|api|update)\b", " ".join(inner[1:])):
            out.append(Candidate("wrapped", seg, dir=seg.cwd, fail="the command runs through %s, so its arguments "
                                 "cannot be verified; run it directly" % seg.argv0))
            continue
        if seg.argv0 == "gh":
            c = _gh_candidate(seg, a, ctx.env)
            if c is not None and c.kind == "gh" and not c.fail:
                why = _gh_env_steered(ctx, seg)
                if why:  # BUG-173 QA6: gh would act on another repo or host than the one the gate reads
                    c = Candidate("gh", seg, dir=seg.cwd, fail=why)
                elif seg.assignments.get("GH_REPO") and not c.repo_arg:
                    c.repo_arg = c.repo_name = seg.assignments["GH_REPO"]  # gh reads it when -R is absent
            if c is not None:
                out.append(c)
        elif seg.argv0 == "az" and a[:3] == ["repos", "pr", "update"]:
            status, auto = _opt(a, "--status"), _opt(a, "--auto-complete")
            if (status or "").lower() == "completed" or (auto or "").lower() in ("true", "yes", "1"):
                out.append(Candidate("az", seg, dir=seg.cwd, selector=_opt(a, "--id"),
                                     repo_name=_opt(a, "--repository"), org=_opt(a, "--org", "--organization"),
                                     deferred=(status or "").lower() != "completed"))  # BUG-48
        elif seg.argv0 == "glab" and a[:2] == ["mr", "merge"]:
            pos = _positional(a[2:], {"-m", "--message", "--sha", "-R", "--repo"})
            # BUG-48: glab merges when the pipeline succeeds by default; only --sha binds the merged commit
            out.append(Candidate("glab", seg, dir=seg.cwd, selector=pos[0] if pos else None,
                                 repo_arg=_opt(a[2:], "-R", "--repo"), repo_name=_opt(a[2:], "-R", "--repo"),
                                 deferred=True, bound=_opt(a[2:], "--sha")))
        else:
            c = _rest_candidate(seg, ctx.payload.command)  # REQ-HF-010..015: HTTP clients, az rest, glab api
            if c is not None:
                out.append(c)
    return out


_URL_PR = re.compile(r"^https?://[^/]+/(?:(?P<gh>[^/]+/[^/]+)/pull/\d+|.*/_git/(?P<az>[^/]+)/pullrequest/\d+|"
                     r"(?P<gl>.+?)/-/merge_requests/\d+)/?$")


def _url_repo(selector):
    """The repo a PR URL selector names (``owner/name`` or ``name``), else None."""
    m = _URL_PR.match(selector or "")
    if not m:
        return None
    return m.group("gh") or m.group("az") or m.group("gl")


def _rest_candidate(seg, raw=None):
    call = restcalls.classify_segment(seg, raw)
    if call is None:
        return None
    if call.kind == "fail":
        return Candidate("rest", seg, dir=seg.cwd, fail=call.reason, rest=call)
    if call.kind == "ref-write":
        return Candidate("gh-ref", seg, dir=seg.cwd, dst=call.branch, repo_name=call.repo, rest=call)
    if call.kind == "pipeline-approve":
        return Candidate("pipeline", seg, dir=seg.cwd, repo_name=call.repo, org=call.org, rest=call)
    kind = {"github": "gh", "azure": "az", "gitlab": "glab"}[call.host]
    return Candidate(kind, seg, dir=seg.cwd, selector=call.number, repo_arg=call.repo if kind != "az" else None,
                     repo_name=call.repo, org=call.org, deferred=bool(call.deferred), bound=call.bound, rest=call)


ALWAYS_PRODUCTION = ("master", "main")


def production_set(ctx, root, integ, prod):
    """The branches a merge or push into needs the human prod approval (D-15, finding F-12):
    ``branch_flow.production`` ∪ ``origin/HEAD`` ∪ {master, main on the remote}, minus the
    integration branch when it differs from production. ``master``/``main`` are never removed, so a
    renamed ``production`` or ``integration`` cannot hide them; ``origin/HEAD`` counts only when it is
    not the integration branch (Azure Repos often defaults to ``dev``)."""
    out = {prod} if prod else set()
    rc, head = pj.git(["symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD"], root)
    if rc == 0 and head.startswith("origin/"):
        out.add(head[len("origin/"):])
    for b in ALWAYS_PRODUCTION:
        rc, _ = pj.git(["rev-parse", "--verify", "--quiet", "refs/remotes/origin/" + b], root)
        if rc == 0:
            out.add(b)
    if integ and integ != prod and integ not in ALWAYS_PRODUCTION:
        out.discard(integ)
    return out


def _run_cli(argv, cwd, budget):
    try:
        cp = subprocess.run(argv, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=budget)
    except FileNotFoundError:
        return None, "%s is not installed" % argv[0]
    except subprocess.TimeoutExpired:
        return None, "%s did not answer within %.0f s" % (argv[0], budget)
    except OSError as exc:
        return None, "%s failed: %s" % (argv[0], exc)
    if cp.returncode != 0:
        msg = cp.stderr.decode("utf-8", "replace").strip().splitlines()
        return None, "%s exited %d%s" % (argv[0], cp.returncode, (": " + msg[0][:120]) if msg else "")
    try:
        data = json.loads(cp.stdout.decode("utf-8", "replace") or "null")
    except ValueError:
        return None, "%s printed no JSON" % argv[0]
    if not isinstance(data, dict):
        return None, "%s printed no JSON object" % argv[0]
    return data, None


def pr_info(c, cwd, budget):
    """``({base, head, title}, error)`` of the PR/MR a candidate merges."""
    if c.kind == "gh":
        argv = ["gh", "pr", "view"] + ([c.selector] if c.selector else []) + \
               (["-R", c.repo_arg] if c.repo_arg else []) + \
            ["--json", "baseRefName,baseRefOid,headRefName,headRefOid,title,number,url,files"]
        data, err = _run_cli(argv, cwd, budget)
        keys = ("baseRefName", "headRefName", "title")
        sha = (data or {}).get("headRefOid")
        base_sha = (data or {}).get("baseRefOid")
        fl = (data or {}).get("files")  # BUG-173: what the host merges
        files = [f.get("path") for f in fl if isinstance(f, dict)] if isinstance(fl, list) else None
    elif c.kind == "az":
        if not c.selector:
            return None, "az repos pr update without --id"
        data, err = _run_cli(["az", "repos", "pr", "show", "--id", c.selector, "--output", "json"] +
                             (["--org", c.org] if c.org else []), cwd, budget)
        keys = ("targetRefName", "sourceRefName", "title")
        lm = (data or {}).get("lastMergeSourceCommit")
        sha = lm.get("commitId") if isinstance(lm, dict) else None
        lt = (data or {}).get("lastMergeTargetCommit")
        base_sha = lt.get("commitId") if isinstance(lt, dict) else None
        files = None
    else:
        argv = ["glab", "mr", "view"] + ([c.selector] if c.selector else []) + \
               (["-R", c.repo_arg] if c.repo_arg else []) + ["--output", "json"]
        data, err = _run_cli(argv, cwd, budget)
        keys = ("target_branch", "source_branch", "title")
        sha = (data or {}).get("sha")
        dr = (data or {}).get("diff_refs")
        base_sha = dr.get("start_sha") if isinstance(dr, dict) else None
        files = None
        if isinstance(data, dict) and isinstance(data.get("web_url"), str):
            data["url"] = data["web_url"]
    if err:
        return None, err
    base, head, title = (data.get(k) for k in keys)
    if not isinstance(base, str) or not base:
        return None, "the %s answer has no %s" % (c.kind, keys[0])
    url = data.get("url") if isinstance(data.get("url"), str) else None
    if c.kind == "az":  # BUG-151: data.url is the API URL; the repository names the repo
        repo = data.get("repository") if isinstance(data.get("repository"), dict) else {}
        url = repo.get("webUrl") if isinstance(repo.get("webUrl"), str) and "/_git/" in repo["webUrl"] else (
            "/_git/%s" % repo["name"] if isinstance(repo.get("name"), str) and repo["name"] else None)
    return {"base": _strip_heads(base.replace("refs/heads/", "")),
            "head": _strip_heads(head.replace("refs/heads/", "")) if isinstance(head, str) else None,
            "title": title if isinstance(title, str) else "", "url": url,
            "sha": sha.lower() if isinstance(sha, str) and _SHA.match(sha.lower()) else None,
            "base_sha": base_sha.lower() if isinstance(base_sha, str) and _SHA.match(base_sha.lower()) else None,
            "files": files if files and all(isinstance(f, str) for f in files) else None}, None


_SHA = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")
# D-35: commands that cannot move the commit a later push or merge in the same call releases
READ_ONLY_GIT = frozenset({"status", "log", "show", "diff", "rev-parse", "describe", "ls-remote", "ls-files",
                           "ls-tree", "cat-file", "show-ref", "for-each-ref", "rev-list", "merge-base", "shortlog",
                           "name-rev", "var", "version", "blame", "grep", "help", "whatchanged", "range-diff"})
READ_ONLY_HOST = {"gh": (("pr", "view"), ("pr", "list"), ("pr", "status"), ("pr", "checks"), ("pr", "diff"),
                         ("run", "list"), ("run", "view"), ("auth", "status"), ("repo", "view")),
                  "glab": (("mr", "view"), ("mr", "list"), ("ci", "status")),
                  "az": (("repos", "pr", "show"), ("repos", "pr", "list"), ("account", "show"))}


def resolve_push_source(ctx, t, src):
    """The commit a push source names, as git push reads it (BUG-47): ``HEAD``, a full ref or a SHA
    as given; a short name as the branch ``refs/heads/<name>`` first, so a tag of the same name cannot
    stand in for the pushed branch. None when it does not resolve."""
    if not src or src.startswith("-") or "$" in src or "`" in src:
        return None
    tries = [src] if src == "HEAD" or src.startswith("refs/") else ["refs/heads/" + src, src]
    for rev in tries:
        rc, out = t.git(ctx, "rev-parse", "--verify", "--quiet", rev + "^{commit}")
        if rc == 0 and _SHA.match(out or ""):
            return out
    return None


def other_writer(ctx, c):
    """D-35: another command of the same call that can move the commit this candidate releases
    (``git branch -f X work && git push origin X:main``, ``git push … && gh pr merge``, or a writer
    backgrounded with ``&`` after it): the gate resolves the commit before anything runs, so such a
    call cannot be verified. Returns its name, or None."""
    segs = ctx.parsed.segments
    anchor = (c.target.origin if c.target is not None and c.target.origin is not None else c.seg)
    for s2, t in git_targets(ctx):
        if s2 is c.seg or (t.origin is None and s2 is anchor):
            continue
        if (t.sub or "") not in READ_ONLY_GIT:
            return "git " + (t.via_alias or t.sub or "?")
    for s in segs:
        if s is anchor:
            continue
        ro = READ_ONLY_HOST.get(s.argv0)
        if ro is not None and not any(tuple(s.argv[1:1 + len(w)]) == w for w in ro):
            return " ".join(s.argv[:3])
    return None


def state_tool():
    """``karvey-state.py`` loaded in-process (its ``check_prod``), once per process."""
    global _STATE_MOD
    if _STATE_MOD is None:
        spec = importlib.util.spec_from_file_location("karvey_state_tool", str(SCRIPTS_DIR / "karvey-state.py"))
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        _STATE_MOD = mod
    return _STATE_MOD


def released_change(root, head, title, prefix):
    """The change being released (§3.4): head branch → ``[Deploy] <id>`` title → the only
    change in ``deploying``. Returns ``(change, others_deploying)``."""
    changes = pj.list_changes(root)
    ids = {c["id"] for c in changes}
    deploying = [c["id"] for c in changes if c["phase"] == "deploying"]
    cid = None
    if head and prefix and head.startswith(prefix) and head[len(prefix):] in ids:
        cid = head[len(prefix):]
    if cid is None and title:
        m = _DEPLOY_TITLE.match(title)
        if m and m.group(1) in ids:
            cid = m.group(1)
    if cid is None and len(deploying) == 1:
        cid = deploying[0]
    return cid, [d for d in deploying if d != cid]


# BUG-173 (QA rounds 1-3): what the docs-only lane lets into production with no approval. Prose only: Markdown under
# docs/; a change's records under docs/spec/changes/ (the archive moves them): Markdown, spec.json, IMPLEMENTED, static
# mockups (html, css, raster images); and a root *.md. Never project.json or any other setting the guards read, nothing
# executable, no dot-folder (a nested .claude/ is loaded by the agent), and no file the agent loads as instructions:
# agent instruction files at any depth, and the profile's manifest and checklist (the session hook injects them as
# rules). The handoff and board are the agent's own notes, read from the working copy: they stay prose. Root files
# only from an allowlist (QA4: other tools read WARP.md, CRUSH.md and the like as instructions).
_LANE_FILE = re.compile(r"docs/(?:[^/]+/)*[^/]+\.md"
                        r"|docs/spec/changes/(?:[^/]+/)*(?:spec\.json|IMPLEMENTED|[^/]+\.(?:html|css|png|jpe?g|webp|gif))"
                        r"|(?i:README|CHANGELOG|LICENSE|NOTICE|CONTRIBUTING|SECURITY|CODE_OF_CONDUCT|TRADEMARK)\.md")
_LANE_AGENT_FILE = re.compile(r"(?i)(?:claude(?:\.local)?|agents?|gemini|manifest(?:-compact)?|checklist)\.md")
_LANE_MODES = ("100644", "000000")  # a regular non-executable file, or a deletion
_SHA40 = re.compile(r"^[0-9a-f]{40}$")


def _lane_file_ok(path):
    if not isinstance(path, str) or any(ord(ch) < 32 or ord(ch) == 127 for ch in path):
        return False
    if not _LANE_FILE.fullmatch(path) or any(seg.startswith(".") for seg in path.split("/")):
        return False
    return not _LANE_AGENT_FILE.fullmatch(path.rsplit("/", 1)[-1])


def _lane_git(root, args, deadline):
    """``(rc, stdout bytes)`` of a git call the agent's local settings cannot steer (QA round 3): no system or global
    config, no replace refs, no grafts, submodules never ignored; bounded by the hook's deadline (fails closed)."""
    left = deadline - time.monotonic()
    if left <= 0.2:
        return 124, b""
    env = dict(os.environ, GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_NO_REPLACE_OBJECTS="1",
               GIT_GRAFT_FILE=os.devnull)
    for k in ("GIT_DIR", "GIT_WORK_TREE", "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
              "GIT_CONFIG_PARAMETERS", "GIT_CONFIG_COUNT", "GIT_REPLACE_REF_BASE", "GIT_COMMON_DIR"):
        env.pop(k, None)
    try:
        cp = subprocess.run(["git", "--no-replace-objects", "-c", "diff.ignoreSubmodules=none",
                             "-c", "core.commitGraph=false"] + list(args),
                            cwd=str(root), stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env,
                            timeout=min(pj.GIT_TIMEOUT_S, left), check=False)
    except (OSError, subprocess.TimeoutExpired):
        return 124, b""
    return cp.returncode, cp.stdout


def docs_only_lane(root, info, released, deadline):
    """BUG-173: the docs-only lane (``multi-agent.md`` §8). Returns ``(verdict, files)``: ``docs`` (pass), ``rebase``
    (every file is prose but the history is not linear: actionable), or None (the normal gate applies).

    - The file list comes from the host (``gh pr view --json files``): what the host merges, not what the clone says.
    - The clone must agree, with git steered by nothing local (``_lane_git``): the same files, each a regular file
      (no gitlink, symlink or executable bit), and a linear history from the host's base commit (one merge base, no
      merge commit) so a merge, a squash and a rebase all land exactly those files.
    - Any doubt (no host list, a commit missing here, a shallow clone, a timeout) gives None."""
    host = info.get("files") if isinstance(info, dict) else None
    base_sha = info.get("base_sha") if isinstance(info, dict) else None
    if not (isinstance(host, list) and host and all(_lane_file_ok(f) for f in host)):
        return None, None
    if not (isinstance(released, str) and _SHA40.match(released) and isinstance(base_sha, str)
            and _SHA40.match(base_sha)):
        return None, None
    rc, out = _lane_git(root, ["rev-parse", "--is-shallow-repository"], deadline)
    if rc != 0 or out.strip() != b"false":
        return None, None
    rc, out = _lane_git(root, ["merge-base", "--all", base_sha, released], deadline)
    bases = out.split() if rc == 0 else []
    rc2, merges = _lane_git(root, ["rev-list", "--merges", "%s..%s" % (base_sha, released)], deadline)
    if rc != 0 or rc2 != 0:
        return None, None
    if len(bases) != 1 or merges.strip():
        return "rebase", host
    rc, out = _lane_git(root, ["diff-tree", "-r", "-z", "--raw", "--no-renames", "--no-abbrev",
                               "--ignore-submodules=none", bases[0].decode("ascii", "replace"), released], deadline)
    if rc != 0:
        return None, None
    parts = out.decode("utf-8", "replace").split("\0")
    if parts and parts[-1] == "":
        parts.pop()
    if len(parts) % 2:
        return None, None
    files, dst_modes = [], []
    for meta, path in zip(parts[0::2], parts[1::2]):
        fields = meta.lstrip(":").split()
        if len(fields) < 2 or fields[0] not in _LANE_MODES or fields[1] not in _LANE_MODES or not _lane_file_ok(path):
            return None, None
        files.append(path)
        dst_modes.append(fields[1])
    # QA4: GitHub lists a rename by its new path only; the clone lists the deletion too. Every host path must be in
    # the clone's list, and anything only the clone lists must be a deletion (already checked to be prose).
    deleted = {p for p, m in zip(files, dst_modes) if m == "000000"}
    if not files or not set(host) <= set(files) or any(f not in host and f not in deleted for f in files):
        return None, None
    return "docs", files


def _lane_target_ok(ctx, c, root, info):
    """QA4-QA6: the lane needs the PR the gate read to be the PR that is merged (``_gh_env_steered`` already refused
    any call that steers gh's repo or environment), the host's URL answering to this clone, and no ``--admin`` in any
    spelling (it skips the host's required reviews and checks)."""
    if c.admin or not _lane_single_command(ctx, c):
        return False
    got = _host_repo(info.get("url") or "")
    return bool(got) and clones.answers_to(str(root), got)


def lane_switched_off(root, base_sha, deadline):
    """QA: ``enforcement.docs_only_lane`` as committed at the host's base commit (not a local ref the agent can
    move). Off when it is ``false`` and also when that ``project.json`` cannot be read (fail closed)."""
    rc, out = _lane_git(root, ["show", "%s:%s" % (base_sha, "docs/spec/project.json")], deadline)
    if rc != 0:
        return True
    try:
        data = json.loads(out.decode("utf-8", "replace"))
    except ValueError:
        return True
    if not isinstance(data, dict):
        return True
    return pj.enforcement_of(data).get("docs_only_lane") is False


def _pg_block(change, missing, reason):
    return Decision.block("[karvey] prod-gate BLOCK change=%s missing=%s reason=%s" % (change or "?", missing, reason),
                          record={"reason": reason, "change": change, "missing": missing})


_PG_WHY = {"default": "on (default)", "on": "on", "invalid": "on", "off": "off (project.json, reviewed)",
           "wc-only": "on (false only in the working copy; not on origin/{production})"}


def prod_gate_setting(ctx, root):
    """``(on, why)``: off only if ``false`` in the working copy AND on ``origin/{production}``
    (§3.5, REQ-W1-027); a missing key or a non-boolean counts as on (REQ-W1-026)."""
    wc, _ = project_wc(ctx, root)
    on, code = pj.prod_gate_state(wc, _reviewed(ctx, root))
    return on, _PG_WHY[code]


def _project_dir_root(ctx):
    pd = ctx.env.get("CLAUDE_PROJECT_DIR") if hasattr(ctx, "env") else None
    if not pd or not os.path.isdir(pd):
        return None
    return _memo(ctx, ("root-of", pd), lambda: pj.find_root(start=pd))


def _anchors(ctx, c):
    out = []
    for a in (c.dir, str(ctx.root) if ctx.root else None, ctx.env.get("CLAUDE_PROJECT_DIR")):
        if a and a not in out:
            out.append(a)
    return out


def _not_karvey(name, why):
    return Decision.allow(stdout=["[karvey] prod-gate WARNING: %s is not a Karvey repo \u2014 not gated (%s)"
                                  % (name, why)],
                          record={"decision_detail": "not-karvey-target", "reason": why, "target": name}, audit=True)


def trusted_roots(ctx):
    """BUG-151: the clones whose settings may switch the gate off: the session project (``CLAUDE_PROJECT_DIR``),
    its worktrees and the paths its ``project.json:repos`` lists. A clone reached only by the command's
    directory (the agent can ``cd`` anywhere) is not trusted to weaken the gate."""
    def build():
        out = set()
        r = _project_dir_root(ctx)
        if r is None:
            return out
        out.add(os.path.realpath(str(r)))
        rc, wts = pj.git(["worktree", "list", "--porcelain"], r)
        for ln in (wts.splitlines() if rc == 0 else []):
            if ln.startswith("worktree "):
                out.add(os.path.realpath(ln[len("worktree "):].strip()))
        for p in clones.project_paths(str(r)):
            out.add(os.path.realpath(p))
        return out
    return _memo(ctx, ("trusted-roots",), build)


def _karvey_context(ctx, c):
    """The Karvey project roots of this call: the command's directory, the payload's cwd, the session project."""
    out = []
    for r in ((pj.find_root(start=c.dir) if c.dir and os.path.isdir(c.dir) else None), ctx.root,
              _project_dir_root(ctx)):
        if r is not None and str(r) not in [str(x) for x in out]:
            out.append(r)
    return out


def resolve_target(ctx, c):
    """BUG-141/145 (REQ-HF-014, 024, 026): ``(root, decision)`` for the repo a candidate names.

    Every local clone that answers to the name is considered and a Karvey one wins (a look-alike clone never
    shadows it). With none, and a Karvey context around the call, the decision is ``"host"``: the host's
    answer (canonical repo, PR head) identifies the repo. ``"unresolved"``: a Karvey repo with no local
    clone. A warning (allow) only when no Karvey context exists or the host shows another repo."""
    name = c.repo_name
    if not name:
        return None, None
    if "$" in name or "`" in name:
        return None, _pg_block(None, "target", "cannot verify the production approval: the target repo is "
                                               "built from variables; write it out")
    tops = _memo(ctx, ("clones-of", name), lambda: clones.find_clones(_anchors(ctx, c), name))
    karvey = []
    for t in tops:
        root = pj.find_root(start=t)
        if root is not None and str(pj.git_common_dir(root)) not in [str(pj.git_common_dir(k)) for k in karvey]:
            karvey.append(root)
    if len(karvey) > 1:  # BUG-151: two different Karvey clones answer to the name; none may decide alone
        return None, _pg_block(None, "target", "cannot verify the production approval: several local clones answer "
                                               "to %s (%s); run the command from the session's own clone"
                               % (name, ", ".join(str(k) for k in karvey)))
    if karvey:
        return karvey[0], None
    kctx = _karvey_context(ctx, c)
    if any(clones.karvey_named(k, name) for k in kctx):
        return None, "unresolved"
    if not kctx:
        why = ("its local clone %s is not a Karvey project" % tops[0]) if tops else \
            "no local clone and no Karvey project around the command"
        return None, _not_karvey(name, why)
    return None, "host"


def _identify_via_host(ctx, c, deadline):
    """BUG-145: no Karvey clone answers to the name, but the call runs in a Karvey context. The host's answer
    decides: its canonical repo or the PR head commit ties it to a local Karvey clone (renames, forks, repo
    GUIDs); a repo the project names is blocked; only a repo the host shows to be another passes with the
    warning. Returns ``(root, info, decision)``."""
    if c.kind == "gh-ref":
        if c.dst is None or c.dst in ALWAYS_PRODUCTION or c.dst == "production":
            return None, None, _pg_block(None, "target", "cannot verify the production approval: a branch write to "
                                                         "%s in %s, which is not a local clone; run it from the clone "
                                                         "or merge through a PR" % (c.dst or "?", c.repo_name))
        return None, None, _not_karvey(c.repo_name, "no local clone; branch %s is not production-named" % c.dst)
    if not c.selector:
        return None, None, _pg_block(None, "target", "cannot verify the production approval: %s is not a local "
                                                     "clone and the command names no PR" % c.repo_name)
    budget = max(0.5, min(NET_BUDGET_S, deadline - time.monotonic()))
    cwd = c.dir if c.dir and os.path.isdir(c.dir) else os.getcwd()
    info, err = pr_info(c, cwd, budget)
    if err:
        return None, None, _pg_block(None, "target", "cannot verify the production approval: %s is not a local "
                                                     "clone and the host lookup failed (%s)" % (c.repo_name, err))
    kctx = _karvey_context(ctx, c)
    canonical = _host_repo(info.get("url"))
    if canonical:
        for t in clones.find_clones(_anchors(ctx, c) + [str(k) for k in kctx], canonical):
            root = pj.find_root(start=t)
            if root is not None:
                return root, info, None
    for k in kctx:
        if info.get("sha") and clones.has_commit(str(k), info["sha"]):
            info = dict(info, identified_by_commit=True)  # a rename or a fork: the history ties it
            return k, info, None
    if any(clones.karvey_named(k, canonical or c.repo_name) for k in kctx):
        return None, info, _unresolved_base(ctx, c, info, kctx)
    return None, info, _not_karvey(canonical or c.repo_name, "the host shows %s, which no local Karvey clone "
                                                             "answers to" % (canonical or c.repo_name))


def _host_repo(url):
    """The repo a host's PR answer names (``owner/name`` for GitHub/GitLab web URLs, ``name`` for Azure)."""
    if not isinstance(url, str) or not url:
        return None
    if "/_git/" in url:
        return url.rsplit("/_git/", 1)[-1].split("/", 1)[0] or None
    return _url_repo(url)


def _unresolved_base(ctx, c, info, kctx):
    """BUG-145 (REQ-HF-014): a Karvey repo with no local clone passes only into the project's own integration
    branch; every other base, or an unknown one, is blocked."""
    integ, prod = None, None
    for k in kctx:
        wc, _ = project_wc(ctx, k)
        _p, integ, prod = pj.branch_flow(wc or {})
        break
    base = (info or {}).get("base")
    if base and integ and base == integ and integ != prod and base not in ALWAYS_PRODUCTION:
        return Decision.allow()
    return _pg_block(None, "target", "cannot tie %s to a local clone; run it from the clone (%s)"
                     % (c.repo_name, "base %s" % base if base else "base unknown"))


def _evaluate_candidate(ctx, c, deadline):
    root = None
    if c.kind == "rest" and c.fail:  # REQ-HF-015: what cannot be read is blocked in a Karvey context
        if (ctx.root or _project_dir_root(ctx)) is None and not pj.find_root(start=c.dir or "."):
            return None
        return _pg_block(None, "request", "cannot verify the production approval: " + c.fail)
    if c.kind == "pipeline":
        return _evaluate_pipeline(ctx, c, deadline)
    if c.kind != "git-push" and c.repo_name:
        root, early = resolve_target(ctx, c)
        if early == "unresolved":
            return _unresolved_karvey_target(ctx, c, deadline)
        if early == "host":
            root, c.info, early = _identify_via_host(ctx, c, deadline)
        if early is not None:
            return early if early.decision == "block" or early.stdout else None
    if root is not None:
        pass  # the target repo's clone (BUG-141)
    elif c.kind == "git-push":
        t = c.target
        if t.unresolved:
            return _pg_block(None, "target", "cannot verify the production approval: the push target cannot be "
                                             "resolved; rewrite without variables")
        root = _memo(ctx, ("root-of", t.config_dir()), lambda: pj.find_root(start=t.config_dir()))
    elif c.dir:
        root = _memo(ctx, ("root-of", c.dir), lambda: pj.find_root(start=c.dir)) if os.path.isdir(c.dir) else None
    root = root or (ctx.root if c.kind != "git-push" and not c.repo_name else None)
    if root is None:
        return None  # not a Karvey project: inert and silent
    on, why = prod_gate_setting(ctx, root)
    if not on and os.path.realpath(str(root)) not in trusted_roots(ctx) and (
            _project_dir_root(ctx) is not None or c.repo_name):
        on = True  # BUG-151: a clone outside the session project cannot switch the gate off
        why = "on (switched off only in %s, which is not the session's project)" % root
    if not on:
        return Decision.allow(stdout=["[karvey] prod-gate DISABLED for this project (project.json)"],
                              record={"decision_detail": "disabled", "reason": why}, audit=True)
    wc, err = project_wc(ctx, root)
    if wc is None and err != "missing":
        return _pg_block(None, "project.json", "cannot verify the production approval: project.json unreadable (%s)"
                         % err)
    prefix, integ, prod = pj.branch_flow(wc or {})
    prods = production_set(ctx, root, integ, prod)
    note = " (project.json missing)" if wc is None else ""
    if c.fail:
        return _pg_block(None, "base", "cannot verify the production approval: " + c.fail)
    if c.kind == "gh-ref":  # BUG-28: a branch written through the REST API, not a PR merge
        if c.dst is None or "$" in c.dst or c.dst in prods:
            return _pg_block(None, "base", "cannot verify the production approval: gh api writes the branch %s "
                                           "directly; merge through a PR (gh pr merge)" % (c.dst or "?"))
        return None
    if c.kind == "git-push":
        t = c.target
        if any(_PUSH_CONFIG.match(x) for x in t.config):  # BUG-28
            return _pg_block(None, "target", "cannot verify the production approval: `git -c` changes where the "
                                             "push goes; rewrite the push without -c and with an explicit refspec")
        head_branch = t.branch(ctx)
        dests, flags = push_destinations(t.args, head_branch)
        if UNKNOWN_FLAG in flags:  # BUG-50/51: before any early exit
            return _pg_block(None, "target", "cannot verify the production approval: unrecognised push option %s; "
                                             "spell the options out in full"
                             % ", ".join(sorted(f for f in flags if f.startswith("--") and _push_long(f) is None)))
        if "--dry-run" in flags or "-n" in flags:
            return None
        if not dests and "--tags" in flags:
            return None  # BUG-29: only tags are pushed, no branch
        bulk = None
        if "--mirror" in flags:
            bulk = "--mirror"
        elif "--all" in flags or "--branches" in flags:
            bulk = "--all"
        elif not dests and t.sub == "push":
            dests, bulk = implicit_push_dests(ctx, t, head_branch)
        hits = []
        if bulk is None and not dests and head_branch in prods:
            hits.append((head_branch, head_branch, "HEAD"))
        for src, dst, _f, delete in dests:
            if "$" in dst or "`" in dst:
                return _pg_block(None, "target", "cannot verify the production approval: the push destination "
                                                 "cannot be resolved; rewrite without variables")
            if dst == "":  # BUG-47: `git push origin :` pushes every matching branch
                bulk = "a matching refspec (:)"
                break
            if "*" in dst:  # BUG-47, BUG-50: a wildcard refspec reaches every ref it matches
                full = dst if dst.startswith("refs/") else "refs/heads/" + dst
                if any(fnmatch.fnmatchcase("refs/heads/" + p, full) for p in prods):
                    bulk = "a wildcard refspec (%s)" % dst
                    break
                continue
            if dst in prods:
                hits.append((head_branch if src in ("HEAD", "") else src, dst,
                             None if delete else ("HEAD" if src in ("HEAD", "") else src)))
        if bulk is not None:  # D-35, BUG-47: which commit reaches production must be known
            return _pg_block(None, "sha", "cannot verify the production approval: %s can reach production "
                                          "without naming one commit; push an explicit <commit>:<branch>" % bulk)
        if not hits:
            return None
        head, base, title = hits[0][0], hits[0][1], ""
        shas = set()
        for _h, dst, rev in hits:
            if rev is None:
                return _pg_block(None, "sha", "cannot verify the production approval: a delete of %s names no "
                                              "commit" % dst)
            sha = resolve_push_source(ctx, t, rev)
            if sha is None:
                return _pg_block(None, "sha", "cannot verify the production approval: %s does not resolve to a "
                                              "commit" % rev)
            shas.add(sha)
        if len(shas) > 1:  # BUG-47: every production destination must receive the approved commit
            return _pg_block(None, "sha", "cannot verify the production approval: the push sends more than one "
                                          "commit into production (%s); push one <commit>:<branch> at a time"
                             % ", ".join(sorted(d for _h, d, _r in hits)))
        released = shas.pop()
    else:
        budget = max(0.5, min(NET_BUDGET_S, deadline - time.monotonic()))
        info, err = (c.info, None) if c.info else pr_info(c, str(root), budget)
        if err:
            return _pg_block(None, "base", "cannot verify the production approval: cannot resolve the PR base (%s)"
                             % err)
        if c.repo_name and info.get("url"):  # BUG-141/145: the host answered for another repo
            got = _host_repo(info["url"])
            if got and not clones.answers_to(str(root), got) and not info.get("identified_by_commit"):
                return _pg_block(None, "target", "cannot verify the production approval: the command names %s but "
                                                 "the host answered for %s; the two disagree" % (c.repo_name, got))
        if info["base"] not in prods:
            return None  # e.g. a PR into the integration branch: allow, silent
        head, base, title = info["head"], info["base"], info["title"]
        released = info["sha"]  # None: checked after the change is known (D-35)
    moved = other_writer(ctx, c)
    if moved:  # D-35
        return _pg_block(None, "sha", "cannot verify the production approval: another command in this call "
                                      "(%s) can move the commit it releases; run the release command on its own"
                         % moved)
    verdict, lane = (None, None)
    if c.kind == "gh" and info.get("files") and info.get("base_sha") and _lane_target_ok(ctx, c, root, info):
        verdict, lane = docs_only_lane(root, info, released, deadline)  # BUG-173: only a host that lists the files
        if verdict is not None and lane_switched_off(root, info["base_sha"], deadline):
            verdict = None
    if verdict == "rebase":  # QA round 3: every file is prose, but a merge commit hides what the host would land
        return _pg_block(None, "history", "docs-only lane: every file is documentation, but the history from %s is not "
                                          "linear (a merge commit or several merge bases); rebase the branch onto "
                                          "origin/%s and push again" % (base, base))
    if verdict == "docs":  # BUG-173: archive PRs and other docs-only PRs need no production approval (§8)
        if (c.bound or "").strip().lower() != released:  # QA: the head must not move between this check and the merge
            return _pg_block(None, "sha", "docs-only lane: bind the merge to the checked commit so nothing else can "
                                          "land with it: gh pr merge ... --match-head-commit %s" % released)
        return Decision.allow(stdout=["[karvey] prod-gate ALLOW docs-only lane into %s: %d file(s) of documentation; "
                                      "no deploy, no production approval (BUG-173) commit=%s"
                                      % (base, len(lane), released[:12])],
                              record={"reason": "docs-only", "branch": base, "sha": released, "files": len(lane)},
                              audit=True)
    cid, others = released_change(root, head, title, prefix)
    if cid is None and c.kind != "git-push":
        owned = _owner_release(ctx, c, root, head, title, prefix, released, base)
        if owned is not None:
            return owned
    if cid is None:
        return _pg_block(None, "change", "cannot verify the production approval: cannot determine the change being "
                                         "released into %s (head %s; name the branch %s<id> or title the PR "
                                         "'[Deploy] <id>')%s. A project that does not release through Karvey "
                                         "switches the gate off with enforcement.prod_gate_hook: false, merged to "
                                         "%s" % (base, head or "?", prefix, note, base))  # BUG-30
    try:
        res = state_tool().check_prod(root, cid, sha=released)
    except Exception as exc:
        return _pg_block(cid, "valid spec.json", "cannot verify the production approval: %s" % exc)
    warn = []
    if others:
        tool = state_tool()
        pending = []
        for o in others:
            try:
                if not tool.check_prod(root, o, qa=False)["ok"]:
                    pending.append(o)
            except Exception:
                pending.append(o)
        if pending:
            warn.append("[karvey] prod-gate WARNING: other changes are deploying without a prod approval: %s"
                        % ", ".join(pending))
    if released is None and res.get("ok"):  # D-35
        res = dict(res, ok=False, missing=["sha"], reason="cannot verify the production approval: the %s answer "
                                                          "has no head commit" % c.kind)
    if res.get("ok") and c.deferred and (c.bound or "").strip().lower() != released:  # BUG-48
        res = dict(res, ok=False, missing=["sha"],
                   reason="cannot verify the production approval: a deferred merge (%s) lands later, when the head "
                          "may have moved; bind it to the approved commit (gh: --match-head-commit <sha>, glab: "
                          "--sha <sha>) or merge now" % c.kind)
    if not res.get("ok"):
        how = (". To release: if the human approved a plan that includes this release, that approval is the "
               "production OK (D-54) \u2014 run: karvey-state.py approve %s prod --by \"<human>\" --role human "
               "--ref <D-NN or PR URL> --sha <head>; it records it for the human, who is not asked again. Only "
               "without an approved plan: present the plan (or propose-release) once and wait" % cid)  # BUG-30, BUG-164
        d = _pg_block(cid, ",".join(res.get("missing") or ["?"]),
                      (res.get("reason") or "no production approval") + note + how)
        d.stdout = warn
        return d
    rec = {"change": cid, "approver": res.get("by"), "ref": res.get("ref"), "branch": base, "reason": "approved",
           "sha": released}
    return Decision.allow(stdout=warn + ["[karvey] prod-gate ALLOW change=%s by=%s ref=%s commit=%s"
                                         % (cid, res.get("by"), res.get("ref"), released[:12])], record=rec, audit=True)


def _change_id_of(head, title, prefix):
    if head and prefix and head.startswith(prefix):
        cid = head[len(prefix):]
        if approval.valid_scope(cid):
            return cid
    m = _DEPLOY_TITLE.match(title or "")
    return m.group(1) if m else None


def _owner_release(ctx, c, root, head, title, prefix, released, base):
    """REQ-HF-007, 008: a ``[Deploy] <id>`` PR in a repo that does not hold the change, released under the
    owning repo's approval bound to this repo's commit. None when the PR names no change id."""
    cid = _change_id_of(head, title, prefix)
    if cid is None:
        return None
    anchors = [str(root)] + _anchors(ctx, c)
    owner = clones.find_owner(anchors, cid)
    here = clones.main_name(root)
    if owner is None:
        looked = clones.search_dirs(anchors)
        return _pg_block(cid, "owner", "cannot verify the production approval: change %s is not in %s and no local "
                                       "clone holding it was found (looked in: %s). Clone the owning repo next to "
                                       "this one, or list its path in this repo's project.json repos"
                         % (cid, here, ", ".join(looked) or "nothing"))
    spec = clones.read_spec(os.path.join(owner, "docs", "spec", "changes", cid, "spec.json")) or {}
    declared = [r for r in (spec.get("repos") or []) if isinstance(r, str)] if isinstance(spec, dict) else []
    names = clones.names(root)
    match = next((r for r in declared if clones.short(r) in {n.rsplit("/", 1)[-1] for n in names}), None)
    if match is None:
        return _pg_block(cid, "repo", "cannot verify the production approval: change %s (owning repo %s) does not "
                                      "declare %s in spec.json repos (%s)" % (cid, owner, here,
                                                                               ", ".join(declared) or "none"))
    if released is None:
        return _pg_block(cid, "sha", "cannot verify the production approval: the %s answer has no head commit"
                         % c.kind)
    if c.deferred and (c.bound or "").strip().lower() != released:  # BUG-48
        return _pg_block(cid, "sha", "cannot verify the production approval: a deferred merge (%s) lands later; "
                                     "bind it to the approved commit or merge now" % c.kind)
    try:
        res = state_tool().check_prod(owner, cid, sha=released, repo=match)
    except Exception as exc:
        return _pg_block(cid, "valid spec.json", "cannot verify the production approval: %s" % exc)
    if not res.get("ok"):
        how = (". To release: in a session of the owning repo %s, the human approves production of %s in their own "
               "message, then run there: karvey-state.py approve %s prod --by \"<human>\" --role human --ref <D-NN> "
               "--sha <its head>, and karvey-state.py approve %s prod --by \"<human>\" --role human --ref <D-NN> "
               "--repo %s --sha %s" % (owner, cid, cid, cid, match, released))
        return _pg_block(cid, ",".join(res.get("missing") or ["?"]), (res.get("reason") or "no production approval")
                         + how)
    rec = {"change": cid, "approver": res.get("by"), "ref": res.get("ref"), "branch": base, "reason": "owner-repo",
           "sha": released, "owner": owner}
    return Decision.allow(stdout=["[karvey] prod-gate ALLOW change=%s by=%s ref=%s commit=%s owner=%s"
                                  % (cid, res.get("by"), res.get("ref"), released[:12], owner)], record=rec, audit=True)


def _unresolved_karvey_target(ctx, c, deadline):
    """REQ-HF-014 / BUG-145: a Karvey repo the project names, with no local clone: passes only into the
    project's integration branch (by the host's answer); anything else is blocked."""
    if c.kind == "gh-ref" or not c.selector:
        return _pg_block(None, "target", "cannot tie %s to a local clone; run it from the clone" % c.repo_name)
    budget = max(0.5, min(NET_BUDGET_S, deadline - time.monotonic()))
    info, err = pr_info(c, c.dir if c.dir and os.path.isdir(c.dir) else os.getcwd(), budget)
    if err:
        return _pg_block(None, "target", "cannot tie %s to a local clone; run it from the clone (%s)"
                         % (c.repo_name, err))
    d = _unresolved_base(ctx, c, info, _karvey_context(ctx, c))
    return None if d.decision == "allow" else d


AZDO_RESOURCE = "499b84ac-1321-427f-aa17-267ca6975798"  # BUG-166: without it az rest gets the sign-in page


def _run_of(c, approval_id, budget):
    """``(branch, sha, repo, error)`` of the run a pipeline approval releases (REQ-HF-012)."""
    call = c.rest
    if call.host == "azure":
        if not (call.org and call.project):
            return None, None, None, "the approval URL names no organization and project"
        data, err = _run_cli(["az", "rest", "--method", "get", "--resource", AZDO_RESOURCE, "--url",
                              "%s/%s/_apis/pipelines/approvals/%s?$expand=steps&api-version=7.1"
                              % (call.org, call.project, approval_id)], os.getcwd(), budget)
        if err:
            return None, None, None, err
        owner = ((data.get("pipeline") or {}).get("owner") or {}) if isinstance(data.get("pipeline"), dict) else {}
        run = owner.get("id") if isinstance(owner, dict) else None
        if run is None:
            return None, None, None, "the approval names no run"
        data, err = _run_cli(["az", "pipelines", "runs", "show", "--id", str(run), "--org", call.org, "--project",
                              call.project, "--output", "json"], os.getcwd(), budget)
        if err:
            return None, None, None, err
        repo = (data.get("repository") or {}).get("name") if isinstance(data.get("repository"), dict) else None
        return data.get("sourceBranch"), data.get("sourceVersion"), repo, None
    data, err = _run_cli(["gh", "api", "repos/%s/actions/runs/%s" % (call.repo, call.run)], os.getcwd(), budget)
    if err:
        return None, None, None, err
    return data.get("head_branch"), data.get("head_sha"), call.repo, None


def _evaluate_pipeline(ctx, c, deadline):
    """REQ-HF-012: a production run is approved only when a change's live approval covers its commit."""
    if (ctx.root or _project_dir_root(ctx)) is None and not pj.find_root(start=c.dir or "."):
        return None
    allow = None
    url_repo = c.repo_name
    for ident in (c.rest.approvals or [c.rest.run]):
        left = deadline - time.monotonic()
        if left < 0.5:  # REQ-HF-018: never past the pre-bash budget
            return _pg_block(None, "run", "cannot verify the production approval: time budget exhausted before the "
                                          "approval %s was resolved; approve one run per command" % ident)
        branch, sha, repo, err = _run_of(c, ident, min(NET_BUDGET_S, left))
        if err or not isinstance(branch, str) or not isinstance(sha, str):
            return _pg_block(None, "run", "cannot verify the production approval: cannot resolve the run of the "
                                          "approval %s (%s)" % (ident, err or "no branch or commit"))
        branch = _strip_heads(branch.replace("refs/heads/", ""))
        sha = sha.lower()
        c.repo_name = url_repo or repo
        root, early = resolve_target(ctx, c) if c.repo_name else (None, None)
        if early == "unresolved":
            return _pg_block(None, "target", "cannot tie %s to a local clone; run it from the clone" % c.repo_name)
        if early == "host":  # BUG-145: the run's commit ties it to a local Karvey clone, else it is another repo
            root = next((k for k in _karvey_context(ctx, c) if clones.has_commit(str(k), sha)), None)
            early = None if root is not None else _not_karvey(c.repo_name, "no local Karvey clone holds the run's "
                                                                           "commit %s" % sha[:12])
        if early is not None:
            if early.decision == "block":
                return early
            allow = allow or early
            continue
        root = root or ctx.root or _project_dir_root(ctx)
        if root is None:
            return None
        wc, _ = project_wc(ctx, root)
        _p, integ, prod = pj.branch_flow(wc or {})
        if branch not in production_set(ctx, root, integ, prod):
            continue  # a run of a non-production branch
        rc, parents = pj.git(["rev-list", "--parents", "-n", "1", sha], root)
        if rc != 0:
            return _pg_block(None, "sha", "cannot verify the production approval: the run's commit %s is not in the "
                                          "local clone %s; fetch it and retry" % (sha[:12], root))
        covered = set(parents.split())
        hit, no_qa = None, None
        for ch in pj.list_changes(root):
            try:
                res = state_tool().check_prod(root, ch["id"])
            except Exception:
                continue
            if res.get("head_sha") in covered:
                if res.get("ok"):
                    hit = (ch["id"], res)
                    break
                if res.get("missing") == ["qa"]:  # D-55: approved, but no QA review of that commit
                    no_qa = (ch["id"], res)
        if hit is None and no_qa is not None:
            return _pg_block(no_qa[0], "qa", "cannot verify the production approval: %s" % no_qa[1].get("reason"))
        if hit is None:
            return _pg_block(None, "approval", "cannot verify the production approval: no change's live production "
                                               "approval covers the run's commit %s (the approved head or a merge of "
                                               "it) on %s" % (sha[:12], branch))
        cid, res = hit
        allow = Decision.allow(stdout=["[karvey] prod-gate ALLOW change=%s by=%s ref=%s commit=%s (pipeline run)"
                                       % (cid, res.get("by"), res.get("ref"), sha[:12])],
                               record={"change": cid, "approver": res.get("by"), "ref": res.get("ref"),
                                       "branch": branch, "reason": "approved-run", "sha": sha}, audit=True)
    return allow


def prod_gate_enabled(ctx):
    """Runs on any command that could be a production merge (cheap test); the per-project
    switch (§3.5) is decided per candidate, so a disabled gate still prints its notice."""
    cmd = ctx.payload.command or ""
    return bool(_RAW_MERGE.search(cmd) or _MAYBE_MERGE.search(cmd) or _RAW_REST.search(cmd))


_RAW_REST = re.compile(r"\b(curl|wget|https?|xhs?|python3?|node|ruby|perl|pwsh|powershell|deno|bun)\b", re.I)


def prod_gate(ctx):
    cmd = ctx.payload.command or ""
    deadline = time.monotonic() + NET_BUDGET_S
    if ctx.parsed.unparsed:
        if ctx.root is not None and _RAW_MERGE.search(cmd):
            return _pg_block(None, "command", "cannot verify the production approval: unparsable command with a "
                                              "merge verb")
        return None
    allow = None
    for c in prod_candidates(ctx):
        d = _evaluate_candidate(ctx, c, deadline)
        if d is None:
            continue
        if d.decision == "block":
            return d
        allow = allow or d
    return allow


# --------------------------------------------------------------------------- approval hook
def _audit(root, record):
    try:
        audit.append(pj.state_dir(root), record)
    except Exception:
        pass


def _prompt_anchors(ctx):
    """Where the approval hook looks for the clone that owns a named change: the prod-gate's anchors (BUG-158)."""
    out = []
    for a in (str(ctx.root) if ctx.root else None, ctx.payload.cwd, ctx.env.get("CLAUDE_PROJECT_DIR")):
        if a and a not in out:
            out.append(a)
    return out


PROD_HINT = ("the agent shows the release proposal (karvey-state.py propose-release) and you reply \u00abapruebo\u00bb; "
             "or name the change: \u00ab%s\u00bb")


def _prod_hint(cleaned, change=None):
    """D-50: how a production approval is given — a plain approval of the listed proposal; naming the change in
    the production phrase is the optional alternative (never a required exact phrase)."""
    return PROD_HINT % approval.suggested_phrase(cleaned, change)


def _session_anchor(ctx):
    return approval.session_anchor(ctx.root, ctx.payload.cwd or ctx.env.get("CLAUDE_PROJECT_DIR"))


def _proposal_approval(ctx, text, vocab):
    """D-50 (REQ-AN-016..022): the human's own approval word approves the live release proposal of this session's
    project. Returns ``(lines, done)``: ``done`` when the proposal was approved; otherwise the message goes the usual
    way (``lines`` then says why a proposal was refused, or is None when none applies).

    Only this path records from a proposal: the agent can only propose. The proposal must be intact (its id is the
    hash of its content), of this project, created before this message, unexpired and, when the transcript can be
    read, shown by the agent. Each listed change gets a prod marker in the clone that holds it, bound to its listed
    commit; the line lists exactly what was recorded."""
    anchor = _session_anchor(ctx)
    p, status = approval.read_proposal(anchor)
    if status == "missing" or (status == "ok" and not approval.proposal_pending(p)):
        return None, False
    verdict = approval.classify(text, vocab)
    if not verdict["approved"]:
        return None, False  # not an approval: the proposal stays pending, nothing printed
    pids = [i.get("change") for i in (p or {}).get("items") or [] if isinstance(i, dict)]
    ids = [c["id"] for c in pj.list_changes(ctx.root)] if ctx.root is not None else []
    if approval._named_ids(verdict["cleaned"], set(ids) | {x for x in pids if isinstance(x, str)}):
        return None, False  # a message naming a change keeps the D-10 path (backward compatible)
    shown = ((p or {}).get("id") or "")[:approval.PROPOSAL_ID_SHOWN]
    ok, why = (False, "forged or corrupt proposal") if status != "ok" else approval.check_proposal(p, anchor)
    if ok and approval.proposal_shown(ctx.payload.transcript_path, shown, change_ids=pids,
                                      since=p.get("created_at")) == "not-shown":
        ok, why = False, "the agent never showed this proposal to you"
    if not ok:  # refused: nothing for production; the message still goes the usual way (a plan approval)
        _audit(anchor, {"guard": "approval", "event": "proposal", "decision": "refused", "reason": why})
        if status == "ok" and why != "the agent never showed this proposal to you":
            approval.close_proposal(anchor, "refused", reason=why)  # forged or changed: it can never be approved
        # BUG-164: an unshown proposal stays pending, so the human's next approval word records it as it is
        return ["[karvey] release proposal %s NOT approved: %s \u2014 nothing recorded for production; the agent "
                "shows that same block once, as printed, and waits: the human's next approval word records it "
                "(never ask in other words)" % (shown or "?", why)], False
    recorded, failed, until = [], [], None
    for item in p["items"]:
        cid, owner, sha = item["change"], item["repo"], item["sha"]
        try:
            if not (Path(owner) / pj.CHANGES_DIR / cid / "spec.json").is_file():
                raise approval.ApprovalError("%s no longer holds it" % owner)
            m = approval.write_marker(owner, "prod", cid, text, session_id=ctx.payload.session_id,
                                      ttl_min=ttl_min(ctx, Path(owner)), compat=ctx.env.get(approval.COMPAT_ENV, ""),
                                      extra={"sha": sha, "proposal": p["id"], "pr": item.get("pr")})
            created = approval.parse_dt(m["created_at"])
            recorded.append("%s@%s" % (cid, sha[:7]))
        except Exception as exc:  # the line says what was not recorded
            failed.append("%s (%s)" % (cid, exc if isinstance(exc, approval.ApprovalError) else type(exc).__name__))
    approval.close_proposal(anchor, "approved", recorded=recorded)
    lines = []
    if recorded:
        lines.append("[karvey] production approval recorded: %s (valid until the change is archived; proposal %s; "
                     "it is also the plan approval)" % (", ".join(recorded), shown))
    if failed:
        lines.append("[karvey] production approval NOT recorded: %s" % ", ".join(failed))
    return lines, True


def _approval_outside_project(ctx, text):
    """REQ-AN-006: a session outside a Karvey project. Only a production approval that names a change held by the
    local clones is acted on; anything else stays silent, as before."""
    try:
        if approval.is_stop(text):  # D-50: a stop cancels the pending release proposal
            if approval.close_proposal(_session_anchor(ctx), "cancelled", reason="stop"):
                return Decision.allow(stdout=["[karvey] release proposal cancelled (stop)"])
            return None
        plines, done = _proposal_approval(ctx, text, approval.default_vocabulary())
        if done or plines:
            return Decision.allow(stdout=plines)
        verdict = approval.classify(text)
        if not verdict["approved"] or verdict["kind"] != "prod":
            return None
        res = approval.resolve_named_elsewhere(verdict["cleaned"], _prompt_anchors(ctx))
        if res is None:
            return None
        if res["scope"] is None:
            cand = res["candidates"][0] if len(res["candidates"]) == 1 else None
            return Decision.allow(stdout=["[karvey] prod approval NOT recorded: %s \u2014 %s"
                                          % (res["why"], _prod_hint(verdict["cleaned"], cand))])
        owner = res["owner"]
        marker = approval.write_marker(owner, "prod", res["scope"], text, session_id=ctx.payload.session_id,
                                       ttl_min=ttl_min(ctx, Path(owner)), compat=ctx.env.get(approval.COMPAT_ENV, ""))
        return Decision.allow(stdout=["[karvey] approval recorded (prod, %s, clone %s, valid until the change is "
                                      "archived; it is also the plan approval)" % (res["scope"], owner)])
    except Exception:  # fail open: no marker is the safe side
        try:
            if approval.production_phrase_attempt(text):
                return Decision.allow(stdout=["[karvey] prod approval NOT recorded: internal error \u2014 %s"
                                              % _prod_hint(approval.normalise(text))])
        except Exception:
            pass
        return None


def approval_hook(ctx):
    """The approval guard plus, once per session, the notice that the session runs an older Karvey than the one
    installed (BUG-163)."""
    dec = _approval_hook_core(ctx)
    try:
        from karvey_lib import pluginver
        line = pluginver.drift_line(ctx.payload.session_id)
    except Exception:
        line = None
    if line:
        if dec is None:
            return Decision.allow(stdout=[line])
        if dec.decision == "allow":
            dec.stdout.append(line)
    return dec


def _approval_hook_core(ctx):
    """UserPromptSubmit (REQ-W1-017, 019; D-01, D-10, D-11; REQ-HF-001..004, 029). Silent unless it records a
    marker or the prompt is production-shaped (one line then); it never blocks the prompt. A production approval naming
    a change of another local clone is recorded in that clone (BUG-158); outside a Karvey project only that case acts
    (REQ-AN-006)."""
    root = ctx.root
    text = ctx.payload.prompt
    if not isinstance(text, str) or not text.strip():
        return None
    if root is None:
        return _approval_outside_project(ctx, text)
    try:
        vocab = approval.vocabulary(reviewed_setting(ctx, "approval_vocabulary"))
        approval.gc(root)
        ttl = ttl_min(ctx)
        lines = []
        # D-16 / F-15: a human confirmation of a changed notification destination
        code = approval.classify_notify(text, vocab)
        if code is not None:
            nm = approval.write_notify_marker(root, code, text, session_id=ctx.payload.session_id, ttl_min=ttl)
            created = approval.parse_dt(nm["created_at"])
            lines.append("[karvey] notification destination confirmation recorded (%s, expires %s)"
                         % (code, (created + approval.timedelta(minutes=nm["ttl_min"])).strftime("%H:%M")))
        if approval.is_stop(text):  # D-47 (REQ-HF-033): "detente" / "stop" withdraws the plan approval
            gone = approval.withdraw_all(root)
            for other in clones.project_paths(str(root)):  # the clones this project lists (D1 on D-47)
                try:
                    if pj.find_root(start=other) is not None:
                        gone += approval.withdraw_all(other)
                except Exception:
                    pass
            lines.append("[karvey] plan approval withdrawn (stop)%s \u2014 a consequential action needs a new "
                         "approval" % ((": " + ", ".join(gone)) if gone else ""))
            if approval.close_proposal(_session_anchor(ctx), "cancelled", reason="stop"):  # D-50
                lines.append("[karvey] release proposal cancelled (stop)")
            return Decision.allow(stdout=lines)
        plines, done = _proposal_approval(ctx, text, vocab)  # D-50: a plain approval of the listed proposal
        lines += plines or []
        if done:
            return Decision.allow(stdout=lines)
        verdict = approval.classify(text, vocab)
        attempt = approval.production_phrase_attempt(text, vocab)  # BUG-162
        if verdict["approved"]:
            ids = [c["id"] for c in pj.list_changes(root)]
            note = ""
            target = None
            if verdict["kind"] == "prod":  # REQ-HF-001..004 (BUG-138)
                res = approval.resolve_prod_scope(root, verdict["cleaned"], ids, active_change(ctx),
                                                  anchors=_prompt_anchors(ctx))
                if res["scope"] is None:
                    cand = res["candidates"][0] if len(res["candidates"]) == 1 else None
                    lines.append("[karvey] prod approval NOT recorded: %s \u2014 %s"
                                 % (res["why"], _prod_hint(verdict["cleaned"], cand)))
                    _audit(root, {"guard": "approval", "event": "prompt", "decision": "not-recorded",
                                  "reason": res["why"]})
                    return Decision.allow(stdout=lines)
                scope = res["scope"]
                if res["implicit"]:
                    note = " \u2014 %s; your message named none" % res["why"]
                if res.get("owner"):  # BUG-158 (REQ-AN-002): the marker and its audit line go to the owning clone
                    target = res["owner"]
                    note = ", clone %s" % target
            else:
                scope = approval.scope_for(verdict["cleaned"], ids, active_change(ctx)["change"])
            target = target if verdict["kind"] == "prod" and target else root
            marker = approval.write_marker(target, verdict["kind"], scope, text, session_id=ctx.payload.session_id,
                                           ttl_min=ttl if target == root else ttl_min(ctx, Path(target)),
                                           compat=ctx.env.get(approval.COMPAT_ENV, ""))
            created = approval.parse_dt(marker["created_at"])
            expires = (created + approval.timedelta(minutes=marker["ttl_min"])).strftime("%H:%M")
            if verdict["kind"] == "plan":  # D-47: no time limit
                line = "[karvey] approval recorded (plan, %s%s, until the plan ends or you say stop)" % (scope, note)
            else:
                line = "[karvey] approval recorded (prod, %s%s, valid until the change is archived; it is also the " \
                    "plan approval)" % (scope, note)
            if verdict["kind"] == "plan" and attempt:  # REQ-HF-029: never let a plan pass for a prod OK
                line += " \u2014 a plan approval, NOT a production one: %s" % _prod_hint(
                    verdict["cleaned"], None if scope == approval.SCOPE_PROJECT else scope)
            lines.append(line)
        elif attempt:  # REQ-HF-029 (BUG-143): a production approval attempt gets its line; BUG-162: talk does not
            cleaned = approval.normalise(approval.strip_quoted(text))
            ids = [c["id"] for c in pj.list_changes(root)]  # BUG-158: never a change other than the one named
            lines.append("[karvey] prod approval NOT recorded: %s \u2014 %s"
                         % (verdict["reason"], _prod_hint(
                             cleaned, approval.phrase_change(cleaned, ids, active_change(ctx)["change"]))))
        return Decision.allow(stdout=lines) if lines else None
    except Exception as exc:  # fail open: no marker is the safe side (§3.2)
        _audit(root, {"guard": "approval", "event": "prompt", "decision": "error",
                      "reason": "approval-hook error: %s: %s" % (type(exc).__name__, exc)})
        try:
            if approval.production_phrase_attempt(text):  # REQ-HF-018/029: say it, even on an error
                return Decision.allow(stdout=["[karvey] prod approval NOT recorded: internal error (%s) \u2014 %s"
                                              % (type(exc).__name__, _prod_hint(approval.normalise(text)))])
        except Exception:
            pass
        return None



# --------------------------------------------------------------------------- subagent-prompt (BUG-25)
# A subagent never writes docs/spec/project.json (management-adapters.md rule 5, REQ-W1-081). The rule in
# the skill text does not reach an orchestrating session that composes a subagent prompt before it loads
# any skill (F-52 rerun), so the prompt itself is checked when the Agent/Task tool is called.
SUBAGENT_TOOLS = frozenset({"Agent", "Task"})
SUBAGENT_BAN = "Do not write `docs/spec/project.json`. If a setting or a status map is missing, return the " \
               "proposed values to me and change no tracker status that needs them."
# BUG-31: only the ban on docs/spec/project.json itself excuses a prompt ("do not edit project.json by hand"
# does not); a target is the Karvey settings, not any "settings" (a settings page, .vscode/settings.json) nor
# another tool's project.json; the verb must govern the target (no "for"/"about"/"from" in between).
_BAN_RE = re.compile(r"\b(do not|don't|never|must not)\s+(write|edit|modify|change|touch)\s+`?docs/spec/project\.json`?",
                     re.I)
_SETTINGS_WRITE_RE = re.compile(
    r"\b(persist\w*|writ(e|es|ing)|sav(e|es|ing)|updat(e|es|ing)|stor(e|es|ing)|record(s|ing)?|"
    r"edit(s|ing)?|modif(y|ies|ying)|chang(e|es|ing)|authori[sz]\w*|set(s|ting)?)\b", re.I)
_SETTINGS_TARGET_RE = re.compile(r"docs/spec/project\.json|(?<![\w/.-])project\.json|management\.statuses|"
                                 r"\b(tracker|team|karvey|management)\s+settings?\b|\bproject'?s\s+settings\b|"
                                 r"\bstatus(es)?\s+map(s|ping)?\b", re.I)
_KARVEY_CONTEXT_RE = re.compile(r"\b(tracker|karvey|management|status(es)?|settings)\b", re.I)
_NOT_THE_OBJECT_RE = re.compile(r"\b(for|about|from)\b", re.I)
_NEGATION_RE = re.compile(r"\b(not|never|no|don't|doesn't|mustn't|cannot|can't|without)\b[\s\w`'-]{0,20}$", re.I)
_WINDOW = 80


def _normalise_quotes(text):
    return text.replace("\u2019", "'").replace("\u2018", "'").replace("\u201c", '"').replace("\u201d", '"')


def _sentences(text):
    return [s for s in re.split(r"(?<=[.;!?])\s+|\n+", text) if s.strip()]


def _is_target(sentence, m):
    """A settings target; a bare ``project.json`` counts only next to tracker/settings words (another
    tool, e.g. a monorepo's ``apps/x/project.json``, has its own)."""
    if m.group(0).lower() == "project.json":
        return bool(_KARVEY_CONTEXT_RE.search(sentence))
    return True


def _allows_writing(sentence):
    """A sentence where a write/persist/authorise verb, not negated just before it, governs a Karvey
    settings target within the next few words ("persist the map to project.json")."""
    for m in _SETTINGS_WRITE_RE.finditer(sentence):
        if _NEGATION_RE.search(sentence[max(0, m.start() - 30):m.start()]):
            continue
        window = sentence[m.end():m.end() + _WINDOW]
        for t in _SETTINGS_TARGET_RE.finditer(window):
            if _is_target(sentence, t) and not _NOT_THE_OBJECT_RE.search(window[:t.start()]):
                return True
    return False


def subagent_prompt(ctx):
    """Block a subagent prompt, in a Karvey project, that lets the subagent write the project settings
    and does not carry the ban line. Fail open: the text rule still applies without this guard."""
    p = ctx.payload
    if p.tool_name not in SUBAGENT_TOOLS or ctx.root is None:
        return None
    prompt = (p.tool_input or {}).get("prompt")
    if not isinstance(prompt, str) or not prompt.strip():
        return None
    prompt = _normalise_quotes(prompt)
    if _BAN_RE.search(prompt):
        return None
    for s in _sentences(prompt):
        if _allows_writing(s):
            return Decision.block(
                "[karvey] BLOCK subagent-prompt: this subagent prompt lets the subagent write the project "
                "settings (\"%s\"). Subagents never write docs/spec/project.json (management-adapters.md "
                "rule 5): the orchestrating session persists settings with the human, on a docs branch. "
                "Re-send the prompt without that permission and with this line: %s"
                % (s.strip()[:160], SUBAGENT_BAN),
                record={"reason": "subagent prompt allows writing project.json"})
    return None


__all__ = ["Decision", "protect_paths", "approval_hook", "plan_gate", "plan_gate_enabled", "git_flow",
           "git_flow_enabled", "prod_gate", "prod_gate_enabled", "prod_gate_setting", "EDIT_TOOLS", "hookio",
           "subagent_prompt"]
