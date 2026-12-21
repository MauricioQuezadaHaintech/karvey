#!/usr/bin/env python3
"""karvey-state.py — the Karvey state tool (architecture §1.2, wave1-hardening).

The one writer of ``spec.json:phase``, ``approvals``, ``skipped``, ``phase_history`` and
``updated_at``. Python >= 3.9, standard library only.

Shared CLI contract (§1.1): ``--root DIR`` (else walk up from the cwd to the git top level),
``--json`` (one envelope on stdout), exit codes 0 ok · 1 findings · 2 usage · 3 refused ·
4 not found / unreadable / corrupt · 5 internal.

Commands:
  validate [PATH…|--all] [--strict]     schema + semantic checks (§2.2, §2.3)
           [--fix [--dry-run] [--accept-proposed]]   legacy migration (§2.5)
  next <change>                         the computed next phase (REQ-W1-005)
  active                                the active change (§5), shared with hooks and dashboard
  advance <change> <to> [--by] [--pipeline-run URL --post-deploy-check pass]
  generated <change> <phase>            approvals.<phase>.generated = true
  skip <change> <phase> --reason R      skipped[phase] = R (skippable phases only)
  reopen <change> <phase> --reason R [--ref]   backward edge for karvey-iterate (spec-gap)
  approve <change> <phase> --by --role human|ceo-delegate --ref [--date] [--write-spec] [--sha REV]
                                        prod → the release ledger (D-03), never spec.json
                                        unless --write-spec (archive branch, REQ-W1-032);
                                        bound to the approved head commit, valid 24 h (D-35)
  check-prod <change> [--sha SHA]       the prod-gate's question (REQ-W1-023; D-34, D-35)
  propose-release --change ID [--repo PATH|NAME] --pr N --sha REV [--effect TEXT] [--change …]…
                                        D-50: one pending release proposal and its «Esta aprobación
                                        implica:» block; the human's next approval word approves all of it
"""
import argparse
import copy
import re
import difflib
import hashlib
import json
import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import karvey_lib as kl  # noqa: E402
from karvey_lib import approval, atomicio, clones, project as pj, schema_lite as sl  # noqa: E402

TOOL = "karvey-state"
SCHEMA_VERSION = 1


class Refused(Exception):
    """A precondition is unmet: exit 3 with this message."""

    def __init__(self, message, code="state.refused", result=None):
        super().__init__(message)
        self.code = code
        self.result = result or {}


class NotFound(Exception):
    """Input not found / unreadable / corrupt: exit 4."""


class Usage(Exception):
    """Usage error: exit 2."""


# --------------------------------------------------------------------------- data files
_CACHE = {}


def _schema_file(name):
    if name not in _CACHE:
        with open(kl.SCHEMAS_DIR / name, encoding="utf-8-sig") as fh:
            _CACHE[name] = json.load(fh)
    return _CACHE[name]


def machine():
    return _schema_file("state-machine.json")


def legacy_map():
    return _schema_file("legacy-phase-map.json")


def registry():
    if "registry" not in _CACHE:
        _CACHE["registry"] = sl.load_registry()
    return _CACHE["registry"]


def validator(kind, file=None):
    reg = registry()
    sid = "karvey:project.schema.json" if kind == "project" else "karvey:spec.schema.json"
    return sl.Validator(reg[sid], reg, file=file)


def phase_ids():
    return [p["id"] for p in machine()["phases"]]


def phase_def(pid):
    for p in machine()["phases"]:
        if p["id"] == pid:
            return p
    return None


def phase_index(pid):
    ids = phase_ids()
    return ids.index(pid) if pid in ids else -1


def map_phase(value):
    """``(phase, tier)``: tier ``enum`` · ``exact`` · ``proposed`` · ``unmappable``."""
    if isinstance(value, str) and value in phase_ids():
        return value, "enum"
    tiers = legacy_map()["tiers"]
    if isinstance(value, str) and value in tiers["exact"]:
        return tiers["exact"][value], "exact"
    if isinstance(value, str) and value in tiers["proposed"]:
        return tiers["proposed"][value], "proposed"
    return None, "unmappable"


def now_iso():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def parse_dt(value):
    if not sl.is_datetime_tz(value):
        return None
    v = value[:-1] + "+00:00" if value.endswith("Z") else value
    if "." in v:
        head, rest = v.split(".", 1)
        digits = "".join(ch for ch in rest if ch.isdigit())
        tail = rest[len(digits):]
        v = head + "." + (digits + "000000")[:6] + tail
    try:
        return datetime.fromisoformat(v)
    except ValueError:
        return None


# --------------------------------------------------------------------------- files
def resolve_root(args):
    root = pj.find_root(start=os.getcwd(), root=getattr(args, "root", None))
    if root is None:
        where = args.root if getattr(args, "root", None) else os.getcwd()
        raise NotFound("not a Karvey project (no docs/spec/project.json or docs/spec/changes/): %s" % where)
    return root


def rel(root, path):
    try:
        return os.path.relpath(str(path), str(root)).replace(os.sep, "/")
    except ValueError:
        return str(path)


def all_files(root):
    """Every ``spec.json`` under ``docs/spec`` (archive included) and ``docs/spec/project.json``."""
    base = Path(root) / pj.SPEC_DIR
    out = sorted(p for p in base.rglob("spec.json") if p.is_file())
    pjson = Path(root) / pj.PROJECT_JSON
    if pjson.is_file():
        out.append(pjson)
    return out


def kind_of(path):
    return "project" if Path(path).name == "project.json" else "spec"


def schema_mode(root, override_strict=False):
    if override_strict:
        return "strict"
    data, _ = pj.load_project_json(root)
    if isinstance(data, dict) and data.get("schema_mode") == "strict":
        return "strict"
    return "advisory"


# --------------------------------------------------------------------------- validation
def _sev(strict):
    return "error" if strict else "warning"


def _is_legacy_transition(entry):
    return isinstance(entry, dict) and "phase" not in entry and "from" in entry and "to" in entry


def embedded_skip(approval):
    """The reason of a legacy embedded skip (``{skipped: true, …}``, ``{na: true}``), or None."""
    if not isinstance(approval, dict):
        return None
    if not any(approval.get(k) is True for k in ("skipped", "na", "not_applicable")):
        return None
    for k in ("skip_reason", "reason", "na_reason", "nota", "note"):
        v = approval.get(k)
        if isinstance(v, str) and v.strip():
            return v.strip()
    return "(legacy: no reason recorded)"


def approval_state(data, phase):
    """``approved`` · ``skipped`` · ``pending`` for an approvable phase of ``data``."""
    pdef = phase_def(phase)
    key = pdef["approval"] if pdef else None
    skipped = data.get("skipped") if isinstance(data.get("skipped"), dict) else {}
    if phase in skipped and isinstance(skipped[phase], str) and skipped[phase].strip():
        return "skipped"
    approvals = data.get("approvals") if isinstance(data.get("approvals"), dict) else {}
    ap = approvals.get(key) if key else None
    if key == "prod":
        if isinstance(ap, dict) and isinstance(ap.get("by"), str) and ap["by"].strip() \
                and ap.get("role") == "human" and isinstance(ap.get("ref"), str) and ap["ref"].strip():
            return "approved"
        return "pending"
    if isinstance(ap, dict) and ap.get("approved") is True:
        return "approved"
    if embedded_skip(ap) is not None and pdef and pdef["skippable"]:
        return "skipped"
    return "pending"


def gate_phases_before(index):
    """Approvable phases strictly before ``index`` that are preconditions (deploy and prod are not)."""
    out = []
    for p in machine()["phases"][:max(index, 0)]:
        if p["approval"] and p["approval"] not in ("deploy", "prod"):
            out.append(p["id"])
    return out


def _legacy_rewrite(issues, data, strict, file):
    """Recognised legacy shapes (§2.5, REQ-W1-003): one ``state.legacy_*`` issue instead of the
    raw schema errors, a warning in advisory mode and an error in strict mode."""
    out = []
    sev = _sev(strict)
    phase = data.get("phase")
    mapped, tier = map_phase(phase)
    legacy_hist = set()
    hist = data.get("phase_history")
    if isinstance(hist, list):
        legacy_hist = {i for i, e in enumerate(hist) if _is_legacy_transition(e)}
    for it in issues:
        p = it.get("path") or ""
        if p == "$.phase" and it["code"] == "schema.enum" and tier in ("exact", "proposed"):
            continue
        if p.startswith("$.phase_history[") and legacy_hist:
            try:
                idx = int(p[len("$.phase_history["):].split("]", 1)[0])
            except ValueError:
                idx = -1
            if idx in legacy_hist:
                continue
        if p == "$.approvals" and it["code"] == "schema.type" and data.get("approvals", 0) is None:
            continue
        out.append(it)
    if tier in ("exact", "proposed"):
        how = "validate --fix" if tier == "exact" else "validate --fix --accept-proposed"
        out.append(kl.issue("state.legacy_phase",
                            "phase %r is outside the enum: legacy value (%s tier) that maps to %r; run %s"
                            % (phase, tier, mapped, how),
                            severity=sev, file=file, path="$.phase", expected=phase_ids(), got=phase))
    for idx in sorted(legacy_hist):
        e = hist[idx]
        out.append(kl.issue("state.legacy_history",
                            "hand-written transition entry {from: %r, to: %r}; run validate --fix"
                            % (e.get("from"), e.get("to")),
                            severity=sev, file=file, path="$.phase_history[%d]" % idx,
                            expected="{phase, entered_at, exited_at?}", got=sorted(e)))
    if "approvals" in data and data["approvals"] is None:
        out.append(kl.issue("state.legacy_approvals_null", "approvals is null (legacy); run validate --fix",
                            severity=sev, file=file, path="$.approvals", expected="object", got=None))
    return out


def semantic_spec(data, strict, file):
    """§2.3 checks beyond the schema, for a spec.json."""
    out = []
    sev = _sev(strict)
    phase = data.get("phase")
    mapped, tier = map_phase(phase)
    # unknown / unmappable phase: the schema already reports the enum error.
    if mapped is None:
        return out
    idx = phase_index(mapped)
    skipped = data.get("skipped") if isinstance(data.get("skipped"), dict) else {}
    approvals = data.get("approvals") if isinstance(data.get("approvals"), dict) else {}

    # past an approvable phase that is neither approved nor skipped (H-22)
    for ph in gate_phases_before(idx):
        if approval_state(data, ph) == "pending":
            out.append(kl.issue("state.gate_skipped",
                                "phase %r is past %r, which is neither approved nor skipped" % (mapped, ph),
                                severity=sev, file=file, path="$.approvals.%s" % phase_def(ph)["approval"],
                                expected="approved or skipped", got="pending"))
    if mapped == "archived" and approval_state(data, "deployed") == "pending":
        out.append(kl.issue("state.prod_missing", "archived without a human approvals.prod (by, role, ref)",
                            severity="error", file=file, path="$.approvals.prod",
                            expected="{by, role: human, date, ref}", got=approvals.get("prod")))

    # embedded legacy skips
    for key, ap in approvals.items():
        reason = embedded_skip(ap)
        if reason is not None:
            pdef = phase_def(key)
            fix = "validate --fix moves it to skipped" if pdef and pdef["skippable"] else \
                "phase %r is not skippable: the owner decides" % key
            out.append(kl.issue("state.legacy_embedded_skip", "approval %r is an embedded skip (legacy); %s"
                                % (key, fix), severity="warning", file=file, path="$.approvals.%s" % key))

    # skipped and approved at the same time
    for ph in sorted(skipped):
        pdef = phase_def(ph)
        ap = approvals.get(pdef["approval"]) if pdef and pdef["approval"] else None
        if isinstance(ap, dict) and ap.get("approved") is True:
            out.append(kl.issue("state.skipped_and_approved", "phase %r is both skipped and approved" % ph,
                                severity="warning", file=file, path="$.skipped.%s" % ph))

    # management legacy alias
    if data.get("management") == "none":
        out.append(kl.issue("state.legacy_management", "management 'none' is a legacy alias of 'markdown'; "
                            "run validate --fix", severity="warning", file=file, path="$.management",
                            expected="markdown", got="none"))

    # phase_history: order, exited_at >= entered_at, gaps
    hist = data.get("phase_history")
    entries = [e for e in hist if isinstance(e, dict) and "phase" in e] if isinstance(hist, list) else []
    prev = None
    for i, e in enumerate(hist if isinstance(hist, list) else []):
        if not isinstance(e, dict) or "phase" not in e:
            continue
        ent, ext = parse_dt(e.get("entered_at")), parse_dt(e.get("exited_at"))
        if ent and ext and ext < ent:
            out.append(kl.issue("state.history_order", "exited_at is before entered_at", severity="error",
                                file=file, path="$.phase_history[%d].exited_at" % i,
                                expected=">= %s" % e.get("entered_at"), got=e.get("exited_at")))
        if ent and prev and ent < prev:
            out.append(kl.issue("state.history_order", "entry is out of order (entered before the previous one)",
                                severity="error", file=file, path="$.phase_history[%d].entered_at" % i,
                                expected=">= %s" % prev.isoformat(), got=e.get("entered_at")))
        if ent:
            prev = ent
    if not isinstance(hist, list) or not hist:
        if idx > 0:
            out.append(kl.issue("state.history_missing", "no phase_history (legacy file)", severity=sev,
                                file=file, path="$.phase_history", expected="entries up to %r" % mapped))
    else:
        seen = {e.get("phase") for e in entries if isinstance(e.get("phase"), str)}  # BUG-35
        seen |= {map_phase(e.get("to"))[0] for e in hist if _is_legacy_transition(e)}
        seen |= {map_phase(e.get("from"))[0] for e in hist if _is_legacy_transition(e)}
        for p in machine()["phases"][:idx + 1]:
            if p["id"] in skipped or p["id"] in seen:
                continue
            if p["skippable"] and approval_state(data, p["id"]) == "skipped":
                continue
            out.append(kl.issue("state.history_gap", "phase_history has no entry for %r, a phase this change "
                                "went through" % p["id"], severity=sev, file=file, path="$.phase_history",
                                expected=p["id"], got=None))
    return out


def semantic_project(data, strict, file):
    out = []
    if isinstance(data.get("management"), str) and data["management"] == "none":
        out.append(kl.issue("state.legacy_management", "management 'none' is a legacy alias of 'markdown'; "
                            "run validate --fix", severity="warning", file=file, path="$.management"))
    # safe_values (§3.1) joins here when karvey_lib/safe_values.py lands (E1.F7.T1).
    return out


PRE_312_REASON = "pre-3.12 recorded history (D-14)"
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}")


def is_archived_path(file):
    """True for a spec.json under ``docs/spec/changes/archive/``."""
    f = "/" + str(file or "").replace("\\", "/").lstrip("/")
    return "/docs/spec/changes/archive/" in f or f.startswith("/changes/archive/")


def pre_312_history(data, file):
    """D-14 / F-35: an archived change whose recorded approval dates all predate the 3.12.0 release
    (``defaults.json:pre_3_12_history.released_on``; null = not released yet)."""
    if not is_archived_path(file):
        return False
    approvals = data.get("approvals") if isinstance(data.get("approvals"), dict) else {}
    dates = [a.get("date") for a in approvals.values() if isinstance(a, dict) and "date" in a]
    if not dates or not all(isinstance(d, str) and _DATE_PREFIX.match(d) for d in dates):
        return False
    cutoff = (kl.defaults().get("pre_3_12_history") or {}).get("released_on")
    return cutoff is None or all(d[:10] < cutoff for d in dates)


def _downgrade_pre_312(issues, data, file):
    """Approval-format errors of pre-3.12 archived history become warnings with their reason."""
    if not pre_312_history(data, file):
        return issues
    out = []
    for i in issues:
        p = i.get("path") or ""
        if i["severity"] == "error" and p.startswith("$.approvals") and \
                (i["code"].startswith("schema.") or i["code"] == "state.prod_missing"):
            i = dict(i, severity="warning", message="%s (warning: %s)" % (i["message"], PRE_312_REASON))
        out.append(i)
    return out


def validate_data(data, kind, strict, file=None):
    """All issues (schema + semantic) of one parsed file."""
    if not isinstance(data, dict):
        return [kl.issue("schema.type", "the file is not a JSON object", file=file, path="$",
                         expected="object", got=type(data).__name__)]
    issues = validator(kind, file=file).validate(data, strict=strict)
    if kind == "spec":
        issues = _legacy_rewrite(issues, data, strict, file)
        issues += semantic_spec(data, strict, file)
        issues = _downgrade_pre_312(issues, data, file)
    else:
        issues += semantic_project(data, strict, file)
    return issues


def check_schema_version(data, file):
    """exit 4 for a file declaring a higher schema_version than this tool knows (§2.7)."""
    v = data.get("schema_version") if isinstance(data, dict) else None
    if isinstance(v, int) and not isinstance(v, bool) and v > SCHEMA_VERSION:
        raise NotFound("%s declares schema_version %d; this tool knows %d: upgrade Karvey"
                       % (file, v, SCHEMA_VERSION))


def load(path):
    try:
        return atomicio.read_json(path)
    except atomicio.ReadError as exc:
        raise NotFound(str(exc))


# --------------------------------------------------------------------------- migration (§2.5)
class Unmigratable(Exception):
    """A value --fix cannot interpret: the file is not written (exit 3)."""


SKIP_REASON_NONE = "(legacy: no reason recorded)"


def _norm_phase_name(value):
    return value.replace("-", "_") if isinstance(value, str) else value


def with_exited(entry, at):
    """Copy of a history entry with ``exited_at`` placed right after ``entered_at``."""
    out = {}
    for k, v in entry.items():
        if k == "exited_at":
            continue
        out[k] = v
        if k == "entered_at":
            out["exited_at"] = at
    if "exited_at" not in out:
        out["exited_at"] = at
    return out


def _fix_history(hist, accept_proposed, notes):
    """Normalise hand-written ``{from, to, at, by, ref}`` transitions and legacy phase values."""
    if not isinstance(hist, list):
        return hist
    out = []
    for e in hist:
        if _is_legacy_transition(e):
            frm, _ = map_phase(e.get("from"))
            to, tier = map_phase(e.get("to"))
            if to is None or (tier == "proposed" and not accept_proposed):
                notes.append("phase_history: transition to %r left as is (unmappable)" % e.get("to"))
                out.append(e)
                continue
            at = e.get("at")
            for pos in range(len(out) - 1, -1, -1):
                prev = out[pos]
                if isinstance(prev, dict) and prev.get("phase") == frm:
                    if "exited_at" not in prev and at:
                        out[pos] = with_exited(prev, at)
                    break
            else:
                notes.append("phase_history: no open %r entry for the transition to %r" % (e.get("from"), to))
            new = {"phase": to, "entered_at": at}
            for k, v in e.items():  # BUG-44: every other field of the transition is kept
                if k not in ("from", "to", "at", "phase", "entered_at", "exited_at"):
                    new[k] = v
            out.append(new)
            notes.append("phase_history: {from: %r, to: %r} → {phase: %r, entered_at}" % (e.get("from"),
                                                                                         e.get("to"), to))
            continue
        if isinstance(e, dict) and "phase" in e:
            mapped, tier = map_phase(e["phase"])
            if tier == "exact" or (tier == "proposed" and accept_proposed):
                e = dict(e)
                notes.append("phase_history: %r → %r" % (e["phase"], mapped))
                e["phase"] = mapped
        out.append(e)
    return out


def fix_spec(data, accept_proposed=False):
    """``(new_data, notes)`` for a spec.json. Raises :class:`Unmigratable`. Never creates or flips an
    approval: only ``phase``, ``phase_history``, ``skipped``, ``approvals: null`` and
    ``management: "none"`` change."""
    new = copy.deepcopy(data)
    notes = []
    phase = new.get("phase")
    mapped, tier = map_phase(phase)
    if tier == "unmappable":
        raise Unmigratable("phase %r is unmappable: the owner picks the phase (nothing written)" % (phase,))
    if tier == "exact" or (tier == "proposed" and accept_proposed):
        new["phase"] = mapped
        notes.append("phase: %r → %r (%s tier)" % (phase, mapped, tier))
    elif tier == "proposed":
        notes.append("phase: %r → %r not applied: proposed tier, re-run with --accept-proposed" % (phase, mapped))

    if "approvals" in new and new["approvals"] is None:
        new["approvals"] = {}
        notes.append("approvals: null → {}")

    mgmt = new.get("management", None)
    if "management" in new:
        if mgmt == "none":
            new["management"] = "markdown"
            notes.append("management: 'none' → 'markdown'")
        elif not isinstance(mgmt, (str, dict)):
            raise Unmigratable("management %r is not migratable (expected a tool name or an object)" % (mgmt,))

    if "phase_history" in new:
        new["phase_history"] = _fix_history(new["phase_history"], accept_proposed, notes)

    skippable = {p["id"] for p in machine()["phases"] if p["skippable"]}
    skipped = new.get("skipped") if isinstance(new.get("skipped"), dict) else None
    additions = {}
    gs = new.get("gates_skipped")
    if isinstance(gs, dict):
        phases = gs.get("phases") if isinstance(gs.get("phases"), list) else []
        reason = gs.get("reason") if isinstance(gs.get("reason"), str) and gs["reason"].strip() else SKIP_REASON_NONE
        record = ", ".join("%s %s" % (k, gs[k]) for k in sorted(gs)
                           if k not in ("phases", "reason") and isinstance(gs[k], (str, int, float)))
        if record:  # BUG-44: who/when/ref of the legacy skip survive in the reason
            reason = "%s (%s)" % (reason, record)
        rest = []
        for ph in phases:
            name = _norm_phase_name(ph)
            if name in skippable:
                additions.setdefault(name, reason)
            else:
                rest.append(ph)
        if rest:
            notes.append("gates_skipped: %s not skippable, kept for the owner" % ", ".join(map(str, rest)))
        elif phases:
            del new["gates_skipped"]
            notes.append("gates_skipped removed (every phase moved to skipped)")
    approvals = new.get("approvals") if isinstance(new.get("approvals"), dict) else {}
    for key, ap in approvals.items():
        reason = embedded_skip(ap)
        if reason is not None and key in skippable:
            additions.setdefault(key, reason)
    if additions:
        if skipped is None:
            skipped = {}
            new["skipped"] = skipped
        for ph, reason in additions.items():
            if ph not in skipped:
                skipped[ph] = reason
                notes.append("skipped.%s = %r" % (ph, reason))
    return new, notes


def fix_project(data, accept_proposed=False):
    """``(new_data, notes)`` for a project.json (REQ-W1-010). Raises :class:`Unmigratable`.

    Exact: a ``management`` string → object, ``clickup.backlog_list_id`` → ``management.location``,
    ``notifications.channel: google_chat`` → ``google-chat``. Proposed (``--accept-proposed``, F-38): a
    legacy ``management.status_flow`` keyed by the logical states → ``management.statuses``."""
    new = copy.deepcopy(data)
    notes = []
    nt = new.get("notifications")
    if isinstance(nt, dict) and isinstance(nt.get("channel"), str) and nt.get("channel") in pj.LEGACY_CHANNELS:
        notes.append("notifications.channel %r → %r" % (nt["channel"], pj.LEGACY_CHANNELS[nt["channel"]]))
        nt["channel"] = pj.LEGACY_CHANNELS[nt["channel"]]
    if "management" in new:
        m = new["management"]
        if isinstance(m, str):
            tool = "markdown" if m == "none" else m
            new["management"] = {"tool": tool}
            notes.append("management: %r → {\"tool\": %r}" % (m, tool))
        elif not isinstance(m, dict):
            raise Unmigratable("management %r is not migratable (expected a tool name or an object)" % (m,))
        mg = new["management"]
        cu = new.get("clickup")
        blid = None
        if isinstance(cu, dict) and isinstance(cu.get("backlog_list_id"), (str, int)) and cu["backlog_list_id"] != "":
            blid, src = str(cu["backlog_list_id"]), "clickup"
        elif isinstance(new.get("backlog_list_id"), (str, int)) and new["backlog_list_id"] != "":
            blid, src = str(new["backlog_list_id"]), "top"
        if blid is not None:
            if "location" not in mg:
                mg["location"] = blid
                if src == "clickup":
                    del cu["backlog_list_id"]
                    if not cu:
                        del new["clickup"]
                    notes.append("clickup.backlog_list_id → management.location")
                else:
                    del new["backlog_list_id"]
                    notes.append("backlog_list_id → management.location")
            elif mg["location"] != blid:
                notes.append("backlog_list_id %r kept: management.location is already %r" % (blid, mg["location"]))
        proposed = pj.legacy_status_flow(mg)
        if proposed is not None and accept_proposed:
            mg["statuses"] = proposed
            del mg["status_flow"]
            notes.append("management.status_flow → statuses (proposed, accepted)")
        elif proposed is not None:
            notes.append("management.status_flow can become statuses (proposed tier): run validate --fix "
                         "--accept-proposed")
    return new, notes


def fix_file(path, loaded, accept_proposed):
    if kind_of(path) == "project":
        return fix_project(loaded.data, accept_proposed)
    return fix_spec(loaded.data, accept_proposed)


def unified(before, after, name):
    return "".join(difflib.unified_diff(before.splitlines(True), after.splitlines(True),
                                        fromfile="a/" + name, tofile="b/" + name))


# --------------------------------------------------------------------------- commands
def cmd_validate(args, root):
    strict_mode = schema_mode(root, args.strict)
    strict = strict_mode == "strict"
    if args.all:
        files = all_files(root)
    elif args.paths:
        files = [Path(p) if os.path.isabs(p) else Path(os.getcwd()) / p for p in args.paths]
    else:
        raise Usage("validate needs PATH… or --all")
    if (args.dry_run or args.accept_proposed) and not args.fix:
        raise Usage("--dry-run and --accept-proposed need --fix")
    errors, warnings, report = [], [], []
    worst = kl.EXIT_OK
    refused = False
    for f in files:
        name = rel(root, f)
        entry = {"file": name, "kind": kind_of(f), "errors": 0, "warnings": 0}
        try:
            loaded = load(f)
            check_schema_version(loaded.data, name)
        except NotFound as exc:
            errors.append(kl.issue("state.unreadable", str(exc), file=name))
            entry["unreadable"] = True
            report.append(entry)
            worst = kl.EXIT_NOT_FOUND
            continue
        data = loaded.data
        if args.fix:
            if not isinstance(data, dict):
                errors.append(kl.issue("state.unmigratable", "not a JSON object", file=name))
                entry["refused"] = "not a JSON object"
                report.append(entry)
                refused = True
                continue
            try:
                new, notes = fix_file(f, loaded, args.accept_proposed)
            except Unmigratable as exc:
                errors.append(kl.issue("state.unmigratable", str(exc), file=name))
                entry["refused"] = str(exc)
                report.append(entry)
                refused = True
                continue
            entry["notes"] = notes
            entry["changed"] = new != data
            entry["written"] = False
            if entry["changed"]:
                before = Path(f).read_bytes().decode("utf-8")
                after = atomicio.dumps(new, **loaded.fmt)
                entry["diff"] = unified(before, after, name)
                if not args.json:
                    sys.stdout.write(entry["diff"])  # the diff always comes first (§2.5)
                if not args.dry_run:
                    atomicio.write_json(f, new, loaded=loaded)
                    entry["written"] = True
            data = new
        issues = validate_data(data, kind_of(f), strict, file=name)
        e = [i for i in issues if i["severity"] == "error"]
        w = [i for i in issues if i["severity"] == "warning"]
        entry["errors"], entry["warnings"] = len(e), len(w)
        errors += e
        warnings += w
        report.append(entry)
        if e and worst == kl.EXIT_OK:
            worst = kl.EXIT_FINDINGS
    if refused:
        worst = kl.EXIT_REFUSED
    result = {"mode": strict_mode, "files": report}
    if args.fix:
        result["fix"] = {"dry_run": bool(args.dry_run), "accept_proposed": bool(args.accept_proposed)}
    lines = []
    for r in report:
        if r.get("refused"):
            state = "REFUSED"
        elif r.get("unreadable"):
            state = "unreadable"
        else:
            state = "OK" if not r["errors"] else "INVALID"
        extra = ""
        if args.fix and not r.get("refused") and not r.get("unreadable"):
            extra = " · " + ("fixed" if r.get("written") else ("would fix" if r.get("changed") else "nothing to fix"))
        lines.append("%-10s %s (%d errors, %d warnings)%s" % (state, r["file"], r["errors"], r["warnings"], extra))
        for n in r.get("notes", []):
            lines.append("           - " + n)
    lines.append("mode: %s · %d files · %d errors · %d warnings" % (strict_mode, len(report), len(errors),
                                                                   len(warnings)))
    return worst, result, errors, warnings, "\n".join(lines)


def change_spec_path(root, change):
    """``docs/spec/changes/<change>/spec.json``, else the newest ``changes/archive/*<change>``."""
    if not isinstance(change, str) or not change or "/" in change or "\\" in change or change.startswith("."):
        raise Usage("invalid change id %r" % (change,))
    base = Path(root) / pj.CHANGES_DIR
    p = base / change / "spec.json"
    if p.is_file():
        return p
    arch = base / pj.ARCHIVE_NAME
    if arch.is_dir():
        hits = sorted(d for d in arch.iterdir() if d.is_dir() and (d.name == change or re.match(r"^\d{4}-\d{2}-\d{2}-%s$" % re.escape(change), d.name)))  # QA: not another id ending in -<id>
        if hits and (hits[-1] / "spec.json").is_file():
            return hits[-1] / "spec.json"
    raise NotFound("change %r not found (no %s)" % (change, rel(root, p)))


def load_change(root, change):
    path = change_spec_path(root, change)
    loaded = load(path)
    check_schema_version(loaded.data, rel(root, path))
    if not isinstance(loaded.data, dict):
        raise NotFound("%s is not a JSON object" % rel(root, path))
    return path, loaded


def is_skipped(data, pid):
    pdef = phase_def(pid)
    return bool(pdef and pdef["skippable"] and approval_state(data, pid) == "skipped")


def next_phase_of(data, index):
    ids = phase_ids()
    for pid in ids[index + 1:]:
        if not is_skipped(data, pid):
            return pid
    return None


def release_evidence(ledger):
    """Missing pieces of the release evidence that ``deployed`` needs (REQ-W1-011)."""
    missing = []
    prod = (ledger or {}).get("prod") if isinstance(ledger, dict) else None
    rel_ = (ledger or {}).get("release") if isinstance(ledger, dict) else None
    if not (isinstance(prod, dict) and prod.get("by") and prod.get("role") == "human" and prod.get("ref")):
        missing.append("release ledger has no human prod approval (approve <change> prod)")
    if not (isinstance(rel_, dict) and rel_.get("pipeline_run")):
        missing.append("no pipeline run recorded (--pipeline-run)")
    if not (isinstance(rel_, dict) and rel_.get("post_deploy_check") == "pass"):
        missing.append("post-deploy check not passed (--post-deploy-check pass)")
    return missing


def compute_next(data, ledger=None, ledger_known=False):
    """The next-phase record of §1.2 for a parsed, valid spec.json."""
    raw = data.get("phase")
    mapped, tier = map_phase(raw)
    idx = phase_index(mapped)
    cur = phase_def(mapped)
    nxt = next_phase_of(data, idx)
    res = {"change": data.get("change_id"), "phase": mapped, "status": "in-progress", "next_phase": nxt,
           "skill": cur["skill"], "preconditions": [], "blockers": []}
    if tier in ("exact", "proposed"):
        res["phase_raw"] = raw
    if nxt is None:
        res.update(status="ready", skill=None, terminal=True)
        return res
    for ph in gate_phases_before(phase_index(nxt)):
        st = approval_state(data, ph)
        res["preconditions"].append({"phase": ph, "state": st})
        if st == "pending":
            res["blockers"].append("%s not approved or skipped" % ph)
    key = cur["approval"]
    if nxt == "deployed":
        if ledger_known:
            res["blockers"] += release_evidence(ledger)
        else:
            res["blockers"].append("release evidence is checked by advance deployed (ledger)")
        satisfied = not res["blockers"]
    elif nxt == "archived":
        if approval_state(data, "deployed") != "approved":
            res["blockers"].append("approvals.prod not in spec.json (approve <change> prod --write-spec)")
        satisfied = not res["blockers"]
    elif key and key not in ("deploy", "prod"):
        st = approval_state(data, mapped)
        ap = (data.get("approvals") or {}).get(key) if isinstance(data.get("approvals"), dict) else None
        if st in ("approved", "skipped"):
            satisfied = True
        elif isinstance(ap, dict) and ap.get("generated") is True:
            res["status"] = "awaiting-approval"
            satisfied = False
        else:
            satisfied = False
        if st == "pending":
            res["blockers"].append("%s not approved or skipped" % mapped)
    else:
        satisfied = False  # no approval: the phase's own skill says when it is done
    if satisfied and not [b for b in res["blockers"]]:
        res["status"] = "ready"
        res["skill"] = phase_def(nxt)["skill"]
    elif satisfied:
        res["status"] = "awaiting-approval"
    return res


def cmd_next(args, root):
    path, loaded = load_change(root, args.change)
    name = rel(root, path)
    strict = schema_mode(root) == "strict"
    issues = validate_data(loaded.data, "spec", strict, file=name)
    errs = [i for i in issues if i["severity"] == "error"]
    warns = [i for i in issues if i["severity"] == "warning"]
    mapped, _ = map_phase(loaded.data.get("phase"))
    if errs or mapped is None:
        res = {"change": args.change, "phase": loaded.data.get("phase"), "status": "invalid", "next_phase": None,
               "skill": None, "preconditions": [], "blockers": ["%s fails validation" % name], "file": name}
        return kl.EXIT_FINDINGS, res, errs, warns, "%s: invalid — fix the validation errors first" % args.change
    ledger, known = read_ledger_safe(root, args.change)
    res = compute_next(loaded.data, ledger, known)
    res["file"] = name
    human = "%s: phase %s · %s · next %s%s" % (
        args.change, res["phase"], res["status"], res["next_phase"] or "—",
        (" (" + res["skill"] + ")") if res.get("skill") else "")
    for b in res["blockers"]:
        human += "\n  blocker: " + b
    return kl.EXIT_OK, res, [], warns, human


def read_ledger_safe(root, change):
    """``(ledger, known)``: known is False when the release ledger cannot be located."""
    try:
        ledger, status = approval.read_ledger(root, change)
    except (approval.ApprovalError, OSError):
        return None, False
    return (ledger if status == "ok" else None), True


def cmd_active(args, root):
    res = pj.active_change(root)
    if res["change"]:
        human = "active: %s (%s)" % (res["change"], res["reason"])
    elif res["reason"] == "several":
        human = "several active: %s" % ", ".join(res["candidates"])
    else:
        human = "no active change"
    return kl.EXIT_OK, res, [], [], human


# --------------------------------------------------------------------------- transitions
def _approvals(data):
    if not isinstance(data.get("approvals"), dict):
        data["approvals"] = {}
    return data["approvals"]


def _normalise_owned(data):
    """Bring the fields the tool owns to their normal form (§1.2 legacy files): an exact-tier
    phase and hand-written history transitions; every other legacy field is left as is."""
    mapped, tier = map_phase(data.get("phase"))
    if tier == "unmappable":
        raise Refused("phase %r is unmappable legacy: run validate --fix --dry-run" % (data.get("phase"),),
                      code="state.unmappable")
    if tier == "proposed":
        raise Refused("phase %r is a proposed-tier legacy value (→ %r): run validate --fix --dry-run "
                      "--accept-proposed" % (data.get("phase"), mapped), code="state.unmappable")
    data["phase"] = mapped
    if "phase_history" in data:
        data["phase_history"] = _fix_history(data["phase_history"], False, [])
    return mapped


def _last_entry_ok(data):
    hist = data.get("phase_history")
    if hist is None:
        data["phase_history"] = []
        return
    if not isinstance(hist, list):
        raise Refused("phase_history is not a list: run validate", code="state.history_corrupt")
    if not hist:
        return
    last = hist[-1]
    if not isinstance(last, dict) or not isinstance(last.get("phase"), str) or not last.get("entered_at"):
        raise Refused("phase_history last entry is corrupt (no phase/entered_at): %s"
                      % json.dumps(last, ensure_ascii=False)[:120], code="state.history_corrupt")


def _move_history(data, to, now, by=None, ref=None, evidence=None):
    hist = data["phase_history"]
    if hist and "exited_at" not in hist[-1]:
        hist[-1] = with_exited(hist[-1], now)
    entry = {"phase": to, "entered_at": now}
    if by:
        entry["by"] = by
    if ref:
        entry["ref"] = ref
    if evidence:
        entry["evidence"] = evidence
    hist.append(entry)


def _key_of(phase):
    """The approval key of a phase id (or an approval key itself, e.g. ``deploy``)."""
    pdef = phase_def(phase)
    if pdef and pdef["approval"]:
        return pdef["approval"]
    keys = {p["approval"] for p in machine()["phases"] if p["approval"]}
    return phase if phase in keys else None


def transact(root, change, mutate):
    """Read → mutate a copy → check the write keeps the owned fields valid → atomic CAS write."""
    path, loaded = load_change(root, change)
    before = loaded.data
    data = copy.deepcopy(before)
    result = mutate(data)
    if data == before:
        return path, result, False
    name = rel(root, path)
    old = {(i["code"], i["path"]) for i in validate_data(before, "spec", False, name) if i["severity"] == "error"}
    new = [i for i in validate_data(data, "spec", False, name) if i["severity"] == "error"
           and (i["code"], i["path"]) not in old]
    if new:
        raise Refused("the write would make %s invalid: %s" % (name, "; ".join(
            "%s %s" % (i["path"], i["message"]) for i in new[:3])), code="state.invalid_write")
    atomicio.write_json(path, data, loaded=loaded)
    return path, result, True


def consume_on_close(root, change, data, closing):
    """BUG-157 (REQ-HF-037, D-47): a phase close never consumes a plan approval — an approved plan runs until the
    change is archived or the human says stop. The close is audited; the markers are untouched. Returns ``[]``."""
    try:
        approval._audit(root, {"guard": "approval", "event": "phase-close", "decision": "kept", "change": change,
                               "reason": "plan approval kept at the close of %s (D-47)" % closing})
        approval.gc(root)
    except (approval.ApprovalError, atomicio.AtomicIOError, OSError):
        pass
    return []


def consume_on_archive(root, change):
    """BUG-157: the change's own approval (plan or prod marker) ends when the change is archived. A session-wide
    approval (``_project``) is not the change's and is kept (it ends with its session or a stop)."""
    consumed = []
    try:
        m, status = approval.read_marker(root, change)
        if status == "ok" and m.get("consumed_at") is None and approval.consume(root, change):
            consumed.append(change)
    except (approval.ApprovalError, atomicio.AtomicIOError, OSError):
        pass
    return consumed


def cmd_advance(args, root):
    to = args.to
    if to not in phase_ids():
        raise Usage("unknown phase %r (one of %s)" % (to, ", ".join(phase_ids())))
    if (args.pipeline_run or args.post_deploy_check) and to != "deployed":
        raise Usage("--pipeline-run and --post-deploy-check are only for 'deployed'")
    now = now_iso()
    info = {}

    def mutate(data):
        cur = _normalise_owned(data)
        _last_entry_ok(data)
        ci, ti = phase_index(cur), phase_index(to)
        if ti == ci:
            raise Refused("%s is already in %s" % (args.change, to), code="state.edge")
        if ti < ci:
            raise Refused("edge not in the graph: %s → %s (backward: use reopen)" % (cur, to), code="state.edge")
        for ph in gate_phases_before(ti):
            if approval_state(data, ph) == "pending":
                raise Refused("%s not approved or skipped" % ph, code="state.precondition")
        for p in machine()["phases"][ci + 1:ti]:
            if is_skipped(data, p["id"]) or (p["approval"] and approval_state(data, p["id"]) == "approved"):
                continue
            raise Refused("edge not in the graph: %s → %s (%s not passed)" % (cur, to, p["id"]), code="state.edge")
        evidence = None
        if to == "deployed":
            ledger, _ = read_ledger_safe(root, args.change)
            missing = []
            prod = (ledger or {}).get("prod") if ledger else None
            if not (isinstance(prod, dict) and prod.get("by") and prod.get("role") == "human" and prod.get("ref")):
                missing.append("release ledger has no human prod approval (approve %s prod)" % args.change)
            if not args.pipeline_run:
                missing.append("--pipeline-run <url> (the green production pipeline)")
            if args.post_deploy_check != "pass":
                missing.append("--post-deploy-check pass")
            if missing:
                raise Refused("deployed needs release evidence: " + "; ".join(missing), code="state.evidence")
            evidence = {"pipeline_run": args.pipeline_run, "post_deploy_check": "pass"}
            info["ledger"] = "release"
        if to == "archived" and approval_state(data, "deployed") != "approved":
            raise Refused("archived needs approvals.prod in spec.json (by, role human, ref): run "
                          "approve %s prod --write-spec on the archive branch" % args.change, code="state.precondition")
        _move_history(data, to, now, by=args.by, evidence=evidence)
        data["phase"] = to
        data["updated_at"] = now
        info.update({"from": cur, "to": to})
        return info

    path, loaded = load_change(root, args.change)  # exit 4 before touching the ledger
    if to == "deployed":
        # validate first, then write the ledger, then spec.json (a re-run is idempotent)
        mutate(copy.deepcopy(loaded.data))
        approval.record_release(root, args.change, args.pipeline_run, "pass", at=now)
    info.clear()
    path, res, _ = transact(root, args.change, mutate)
    res["consumed"] = consume_on_close(root, args.change, loaded.data, res["from"])
    if res.get("to") == "archived":
        res["consumed"] += consume_on_archive(root, args.change)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], [], "%s: %s → %s" % (args.change, res["from"], res["to"])


def cmd_init(args, root):
    """Create the state of a new change: ``phase: init`` with its ``phase_history`` entry (REQ-W1-013).

    A missing ``spec.json`` is created; an existing one without ``phase`` (the skill wrote its descriptive
    fields first) gets the state fields added and keeps every other key. A file that already has a phase is
    refused: use ``advance``, ``reopen`` or ``validate --fix``."""
    change = args.change
    if not isinstance(change, str) or not re.match(r"^[a-z0-9][a-z0-9._-]*$", change):
        raise Usage("invalid change id %r (lowercase letters, digits, . _ -)" % (change,))
    now = now_iso()
    entry = {"phase": "init", "entered_at": now}
    if args.by:
        entry["by"] = args.by
    state_fields = {"schema_version": SCHEMA_VERSION, "change_id": change, "phase": "init",
                    "phase_history": [entry], "approvals": {}}
    path = Path(root) / pj.CHANGES_DIR / change / "spec.json"
    if not path.is_file():
        data = dict(state_fields, created_at=now, updated_at=now)
        path.parent.mkdir(parents=True, exist_ok=True)
        atomicio.write_text_atomic(str(path), atomicio.dumps(data))
        return kl.EXIT_OK, {"change": change, "created": True, "file": rel(root, path)}, [], [], \
            "%s: created in init" % change

    def mutate(data):
        if data.get("phase") is not None:
            raise Refused("%s already has phase %r: use advance, reopen or validate --fix" % (change, data["phase"]),
                          code="state.exists")
        if data.get("change_id") not in (None, change):
            raise Refused("%s holds change_id %r" % (rel(root, path), data["change_id"]), code="state.exists")
        for k, v in state_fields.items():
            if k == "approvals" and isinstance(data.get("approvals"), dict):
                continue
            data[k] = v
        data.setdefault("created_at", now)
        data["updated_at"] = now
        return {"change": change, "created": False}

    path, res, _ = transact(root, change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], [], "%s: state initialised in init" % change


def cmd_generated(args, root):
    key = _key_of(args.phase)
    if key is None or key == "prod":
        raise Refused("unknown or non-generable phase %r" % args.phase, code="state.unknown_phase")

    def mutate(data):
        ap = _approvals(data)
        cur = ap.get(key) if isinstance(ap.get(key), dict) else {"generated": False, "approved": False}
        cur = dict(cur)
        cur["generated"] = True
        cur.setdefault("approved", False)
        ap[key] = cur
        data["updated_at"] = now_iso()
        return {"change": args.change, "approval": key, "generated": True}

    path, res, changed = transact(root, args.change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], [], "%s: approvals.%s.generated = true" % (args.change, key)


def cmd_skip(args, root):
    pdef = phase_def(args.phase)
    skippable = [p["id"] for p in machine()["phases"] if p["skippable"]]
    if not pdef or not pdef["skippable"]:
        raise Refused("phase %r is not skippable (skippable: %s)" % (args.phase, ", ".join(skippable)),
                      code="state.not_skippable")
    reason = (args.reason or "").strip()
    if not reason:
        raise Refused("a skip needs a non-empty --reason", code="state.reason")
    warnings = []

    def mutate(data):
        sk = data.get("skipped")
        if not isinstance(sk, dict):
            sk = {}
            data["skipped"] = sk
        sk[args.phase] = reason
        data["updated_at"] = now_iso()
        if approval_state(dict(data, skipped={}), args.phase) == "approved":
            warnings.append(kl.issue("state.skipped_and_approved", "phase %r is also approved" % args.phase,
                                     severity="warning", path="$.skipped.%s" % args.phase))
        return {"change": args.change, "skipped": args.phase, "reason": reason}

    path, res, _ = transact(root, args.change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], warnings, "%s: skipped.%s = %r" % (args.change, args.phase, reason)


def cmd_reopen(args, root):
    targets = machine()["reopen_targets"]
    if args.phase not in targets:
        raise Refused("%r is not a reopen target (%s)" % (args.phase, ", ".join(targets)), code="state.edge")
    reason = (args.reason or "").strip()
    if not reason:
        raise Refused("a reopen needs a non-empty --reason", code="state.reason")
    now = now_iso()
    ledger, lstatus = approval.read_ledger(root, args.change) if approval.valid_scope(args.change) else (None, "")
    ledger_prod = ledger.get("prod") if lstatus == "ok" and isinstance(ledger.get("prod"), dict) else None

    def mutate(data):
        cur = _normalise_owned(data)
        _last_entry_ok(data)
        ci, ti = phase_index(cur), phase_index(args.phase)
        if ci > phase_index("qa"):
            raise Refused("reopen is allowed up to qa; %s is in %s" % (args.change, cur), code="state.edge")
        if ti > ci:
            raise Refused("cannot reopen forward: %s is in %s" % (args.change, cur), code="state.edge")
        ap = _approvals(data)
        superseded = {}
        for p in machine()["phases"][ti:]:
            key = p["approval"]
            if key and key != "prod" and isinstance(ap.get(key), dict):
                superseded[key] = copy.deepcopy(ap[key])
                ap[key] = {"generated": ap[key].get("generated", False) is True, "approved": False}
        if ledger_prod is not None:  # D-36: the release-ledger prod approval is superseded too
            superseded["prod"] = copy.deepcopy(ledger_prod)
            # BUG-49: the ledger first, under the change lock; if it fails, spec.json is not reopened
            try:
                approval.supersede_prod(root, args.change, now, "reopen %s: %s" % (args.phase, reason), args.ref)
            except (approval.ApprovalError, atomicio.AtomicIOError, OSError) as exc:
                raise Refused("cannot supersede the release-ledger prod approval (%s); nothing reopened" % exc,
                              code="state.ledger")
        rh = data.get("revision_history")
        if not isinstance(rh, list):
            rh = []
            data["revision_history"] = rh
        entry = {"at": now, "reopened": args.phase, "from_phase": cur, "reason": reason}
        if args.ref:
            entry["ref"] = args.ref
        entry["superseded_approvals"] = superseded
        rh.append(entry)
        _move_history(data, args.phase, now, ref=args.ref)
        data["phase"] = args.phase
        data["updated_at"] = now
        return {"change": args.change, "from": cur, "to": args.phase, "superseded": sorted(superseded)}

    path, res, _ = transact(root, args.change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], [], "%s: reopened %s (from %s); superseded: %s" % (
        args.change, res["to"], res["from"], ", ".join(res["superseded"]) or "none")


# --------------------------------------------------------------------------- approvals (§1.2, D-03, D-10)
PROD_REF = re.compile(r"^(D-\d+|https://\S+)$")
SHA_RE = re.compile(r"^[0-9a-f]{40}([0-9a-f]{24})?$")


def resolve_commit(root, rev):
    """The full SHA of ``rev`` in the repository of ``root`` (D-35), or None."""
    if not isinstance(rev, str) or not rev.strip() or rev.strip().startswith("-"):
        return None
    rc, out = pj.git(["rev-parse", "--verify", "--quiet", rev.strip() + "^{commit}"], root)
    return out if rc == 0 and SHA_RE.match(out or "") else None
ROLES = ("human", "ceo-delegate")


def reviewed_ttl(root):
    """``plan_marker_ttl_min`` from the reviewed line (``origin/{production}``), else the default (§3.5)."""
    data, status = pj.read_reviewed_project_json(root)
    enf = data.get("enforcement") if status == "ok" and isinstance(data.get("enforcement"), dict) else {}
    return approval.clamp_ttl(enf.get("plan_marker_ttl_min"))


def _date_arg(value):
    if value is None:
        return now_iso()
    if not sl.is_datetime_tz(value):
        raise Refused("--date must be ISO 8601 with time and zone (got %r)" % value, code="state.date")
    return value


def decision_exists(root, ref):
    """A ``D-NN`` recorded in ``docs/spec/decisions.md`` (heading or table row)."""
    p = Path(root) / pj.SPEC_DIR / "decisions.md"
    try:
        text = p.read_text(encoding="utf-8-sig")
    except OSError:
        return False
    pat = re.compile(r"^(#+\s*%s\b|\|\s*%s\s*\|)" % (re.escape(ref), re.escape(ref)), re.M)
    return bool(pat.search(text))


def _require(args, fields):
    missing = ["--" + f for f in fields if not (getattr(args, f, None) or "").strip()]
    if missing:
        raise Refused("an approval needs %s (missing: %s)" % (", ".join("--" + f for f in fields),
                                                              ", ".join(missing)), code="state.fields")


def check_prod(root, change, sha=None, now=None, repo=None, qa=True):
    """The prod-gate's question, in-process (§1.2 check-prod). Raises :class:`NotFound`.

    A ledger approval counts only when its evidence names this change's marker and the approval
    hook's audit line of that marker exists (D-34), it names the approved head commit and has not
    expired (D-35), and — when ``sha`` is given — ``sha`` is that commit. With ``qa`` (the release question), a QA
    review must also cover the released commit (D-55); carrying or binding the approval itself does not ask it."""
    path, loaded = load_change(root, change)
    name = rel(root, path)
    res = {"ok": False, "change": change, "by": None, "role": None, "ref": None, "date": None,
           "source": None, "missing": [], "head_sha": None, "expires_at": None}
    errs = [i for i in validate_data(loaded.data, "spec", False, name) if i["severity"] == "error"]
    if errs:
        res["missing"].append("valid spec.json")
        res["reason"] = "cannot verify the production approval: %s fails validation (%s %s)" % (
            name, errs[0]["path"], errs[0]["message"])
        return res
    ledger, status = approval.read_ledger(root, change)
    prod = ledger.get("prod") if ledger and isinstance(ledger.get("prod"), dict) else None
    if status == "corrupt":
        res["missing"].append("ledger")
        res["reason"] = "cannot verify the production approval: the release ledger is corrupt"
        return res
    if prod:
        res.update({"by": prod.get("by"), "role": prod.get("role"), "ref": prod.get("ref"),
                    "date": prod.get("date"), "source": "ledger", "head_sha": prod.get("head_sha"),
                    "expires_at": prod.get("expires_at")})
        reasons = []
        if not (isinstance(prod.get("by"), str) and prod["by"].strip()):
            res["missing"].append("by")
        if prod.get("role") != "human":
            res["missing"].append("role")
        if not (isinstance(prod.get("ref"), str) and PROD_REF.match(prod["ref"])):
            res["missing"].append("ref")
        ev = prod.get("evidence") if isinstance(prod.get("evidence"), dict) else {}
        # D-54 (BUG-168): a plan approved for the whole project is the production approval of each change in it
        ev_scope = approval.SCOPE_PROJECT if ev.get("marker") == approval.marker_rel(approval.SCOPE_PROJECT) else change
        if ev.get("marker") != approval.marker_rel(ev_scope):
            res["missing"].append("evidence")
        elif not approval.audit_record_of(root, ev_scope, ev):  # D-34
            res["missing"].append("audit")
            reasons.append("no audit record of the approval hook matches its marker (prompt hash, session, time): "
                           "the approval was not given through the human's own message")
        elif ev_scope == approval.SCOPE_PROJECT:  # BUG-168 (QA M1, M2): the plan of this change, still standing
            hist = loaded.data.get("phase_history") if isinstance(loaded.data.get("phase_history"), list) else []
            born = approval.parse_dt(hist[0].get("entered_at")) if hist and isinstance(hist[0], dict) else None
            given = approval.parse_dt(ev.get("marker_created_at"))
            if approval.withdrawn_since(root, ev_scope, ev.get("marker_created_at")):
                res["missing"].append("evidence")
                reasons.append("the human said stop after the plan approval it rests on; the next approved plan "
                               "that includes this release is the production approval")
            elif born is not None and (given is None or given < born):
                res["missing"].append("evidence")
                reasons.append("the plan approval it rests on predates change %s; the plan approved for it is the "
                               "production approval" % change)
        head = prod.get("head_sha")
        if not (isinstance(head, str) and SHA_RE.match(head)):  # D-35
            res["missing"].append("sha")
            reasons.append("it names no approved commit")
        elif ev.get("proposal_sha") is not None and ev.get("proposal_sha") != head and \
                head not in _followup_heads(prod):  # D-50; BUG-163: a follow-up commit of the same change
            res["missing"].append("sha")
            reasons.append("the approved commit %s is not the one the release proposal listed (%s)"
                           % (head[:12], str(ev.get("proposal_sha"))[:12]))
        elif repo is not None:  # REQ-HF-007/009: a declared repo releases the commit bound for it
            bound = (prod.get("repos") or {}).get(repo) if isinstance(prod.get("repos"), dict) else None
            if not (isinstance(bound, str) and SHA_RE.match(bound)):
                res["missing"].append("repo")
                reasons.append("the repo %s is not bound to a commit in this approval; run, in the owning repo: "
                               "approve %s prod --by <human> --role human --ref %s --repo %s --sha <its PR head>"
                               % (repo, change, prod.get("ref") or "<D-NN>", repo))
            elif sha is not None and sha != bound:
                res["missing"].append("repo")
                reasons.append("the released commit %s of %s is not the bound commit %s; if it is a follow-up of "
                               "the same change, carry it without asking the human: approve %s prod --by <the "
                               "approver> --role human --ref %s --repo %s --sha %s (BUG-163)"
                               % (str(sha)[:12], repo, bound[:12], change, prod.get("ref") or "<D-NN>", repo, sha))
            else:
                res["repo_sha"] = bound
        elif sha is not None and sha != head:
            res["missing"].append("sha")
            reasons.append("the released commit %s is not the approved commit %s; if it is a follow-up of the same "
                           "change, carry it without asking the human: approve %s prod --by <the approver> --role "
                           "human --ref %s --sha %s (BUG-163)"
                           % (str(sha)[:12], head[:12], change, prod.get("ref") or "<D-NN>", sha))
        # D-54 (BUG-164): no clock; the approval of the change lasts until the change is archived
        if qa and not res["missing"]:  # D-55: no production without a QA review of the released commit
            target = res.get("repo_sha") if repo is not None else (sha or head)
            if not qa_covers(root, ledger, target, repo):
                res["missing"].append("qa")
                reasons.append("no QA review covers the released commit %s: run /karvey-qa on the PR diff and record "
                               "it with karvey-state.py qa-pass %s --sha %s --review <its qa/REVISION_PR_*.md>%s "
                               "(D-55; the agent does it, the human is not asked)"
                               % (str(target)[:12], change, target, (" --repo %s" % repo) if repo else ""))
        res["ok"] = not res["missing"]
        if not res["ok"]:
            res["reason"] = "release ledger prod approval incomplete" + (": " + "; ".join(reasons) if reasons else "")
        return res
    sp = (loaded.data.get("approvals") or {}).get("prod") if isinstance(loaded.data.get("approvals"), dict) else None
    if isinstance(sp, dict) and isinstance(sp.get("by"), str) and sp["by"].strip():
        res.update({"by": sp.get("by"), "role": sp.get("role"), "ref": sp.get("ref"), "date": sp.get("date"),
                    "source": "spec", "missing": ["ledger"],
                    "reason": "approval not recorded through the state tool"})
        return res
    res["missing"] = ["by", "role", "ref"]
    res["reason"] = "no production approval recorded"
    return res


DOCS_ONLY = re.compile(r"^(docs/.+|[^/]+\.md)$")  # D-55: a delta of only these (docs/**, a root *.md) needs no new QA
QA_OPEN = re.compile(r"^\s*-?\s*Open blocking findings[^:]*:\s*(\d+)\s*$", re.M | re.I)
QA_SHA = re.compile(r"^\s*-?\s*Reviewed commit:\s*`?([0-9a-f]{7,64})`?\s*$", re.M | re.I)


def qa_covers(root, ledger, target, repo=None):
    """D-55: a QA review recorded for ``target``, or for an ancestor of it whose delta touches only docs."""
    if not (isinstance(target, str) and SHA_RE.match(target)):
        return False
    entries = [e for e in (ledger.get("qa") if isinstance(ledger.get("qa"), list) else [])
               if isinstance(e, dict) and isinstance(e.get("head_sha"), str) and e.get("repo") == repo]
    if any(e["head_sha"] == target for e in entries):
        return True
    if repo is not None:  # another repo's commit: no history here, only an exact match
        return False
    for e in entries:
        rc, _ = pj.git(["merge-base", "--is-ancestor", e["head_sha"], target], root)
        if rc != 0:
            continue
        rc, out = pj.git(["diff", "--name-only", "--no-renames", e["head_sha"], target], root)  # a rename = delete + add
        if rc == 0 and all(DOCS_ONLY.match(f) for f in (out or "").splitlines() if f.strip()):
            return True
    return False


def cmd_qa_pass(args, root):
    """D-55: record that a QA review (karvey-qa) covers one commit of the change, with no open blocking findings."""
    _, loaded = load_change(root, args.change)
    if args.repo:
        declared = loaded.data.get("repos") if isinstance(loaded.data.get("repos"), list) else []
        if args.repo not in declared:
            raise Refused("the repo %r is not declared by %s (spec.json repos: %s)"
                          % (args.repo, args.change, ", ".join(declared) or "none"), code="state.repo_undeclared")
        sha = (args.sha or "").strip().lower()
        if not SHA_RE.match(sha):
            raise Usage("--repo needs --sha with the full commit id of that repo")
    else:
        sha = resolve_commit(root, args.sha or "HEAD")
        if sha is None:
            raise Usage("--sha %r is not a commit of this repository" % args.sha)
    qa_dir = os.path.normpath(os.path.join(os.path.dirname(rel(root, change_spec_path(root, args.change))), "qa"))  # BUG-173
    review = os.path.normpath(args.review or "")
    try:
        if os.path.isabs(review):
            review = os.path.relpath(review, str(root))
    except ValueError:  # another drive (Windows)
        review = args.review or ""
    full = os.path.join(str(root), review)
    inside = os.path.realpath(full).startswith(os.path.realpath(os.path.join(str(root), qa_dir)) + os.sep)
    if not review.startswith(qa_dir + os.sep) or not inside or os.path.islink(full) or not os.path.isfile(full):
        raise Refused("the QA review must be a file under %s/ (got %r)" % (qa_dir, args.review), code="state.qa_review")
    with open(full, "rb") as fh:
        raw = fh.read()
    text = raw.decode("utf-8", "replace")
    named = QA_SHA.findall(text)
    if not any(sha.startswith(n.lower()) for n in named):
        raise Refused("%s does not name the reviewed commit %s (line «- Reviewed commit: <sha>»)" % (review, sha[:12]),
                      code="state.qa_sha")
    opened = QA_OPEN.findall(text)
    if len(opened) != 1:
        raise Refused("%s needs exactly one «- Open blocking findings (critical/high): N» line (found %d)"
                      % (review, len(opened)), code="state.qa_open")
    if int(opened[-1]) != 0:
        raise Refused("%s has %s open blocking findings: route them with /karvey-iterate and review again"
                      % (review, opened[-1]), code="state.qa_blocking")
    entry = {"head_sha": sha, "review": review.replace(os.sep, "/"), "date": now_iso(),
             "review_sha256": hashlib.sha256(raw).hexdigest()}
    if args.repo:
        entry["repo"] = args.repo
    try:
        approval.record_qa(root, args.change, entry)
    except (approval.ApprovalError, OSError) as exc:
        raise Refused("the QA review is not recorded: %s" % exc, code="state.ledger")
    return kl.EXIT_OK, {"change": args.change, "qa": entry}, [], [], \
        "%s: QA review %s recorded for commit %s (D-55)" % (args.change, entry["review"], sha[:12])


def cmd_check_prod(args, root):
    sha = None
    if args.sha:
        sha = resolve_commit(root, args.sha) or args.sha.strip()
    if args.repo:  # another repo's commit: never resolved here
        sha = (args.sha or "").strip().lower() or None
    res = check_prod(root, args.change, sha=sha, repo=args.repo or None)
    human = ("prod approval OK: %s by %s ref %s (%s)" % (args.change, res["by"], res["ref"], res["source"])
             if res["ok"] else "prod approval MISSING for %s: %s (%s)" % (
                 args.change, ", ".join(res["missing"]), res.get("reason", "")))
    return (kl.EXIT_OK if res["ok"] else kl.EXIT_FINDINGS), res, [], [], human


def _approve_prod_write_spec(args, root):
    ledger, status = approval.read_ledger(root, args.change)
    prod = ledger.get("prod") if ledger and isinstance(ledger.get("prod"), dict) else None
    if prod:
        rec = {k: prod[k] for k in ("by", "role", "date", "ref", "evidence", "head_sha", "expires_at")
               if k in prod}
        source = "ledger"
    else:
        _require(args, ("by", "role", "ref"))
        if args.role != "human":
            raise Refused("production approval is never delegated", code="state.delegated")
        ref = args.ref.strip()
        if not PROD_REF.match(ref) or (ref.startswith("D-") and not decision_exists(root, ref)):
            raise Refused("the production approval is not recorded: no release-ledger entry, and %r is not a "
                          "D-NN in docs/spec/decisions.md nor a PR approval URL" % ref, code="state.prod_unrecorded")
        rec = {"by": args.by.strip(), "role": "human", "date": _date_arg(args.date), "ref": ref}
        source = "decision"
    if rec.get("role") != "human":
        raise Refused("production approval is never delegated", code="state.delegated")

    def mutate(data):
        _approvals(data)["prod"] = rec
        data["updated_at"] = now_iso()
        return {"change": args.change, "phase": "prod", "source": source, "written": "spec.json", "prod": rec}

    path, res, _ = transact(root, args.change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], [], "%s: approvals.prod written to spec.json from the %s (ref %s)" % (
        args.change, source, rec.get("ref"))


def marker_report(root, change):
    """BUG-144 (REQ-HF-030): the markers this clone holds and the piece a production approval misses."""
    found = approval.describe_markers(root, ttl_min=reviewed_ttl(root))
    items = ["%s %s %s min (%s)" % (m["kind"], m["scope"], "?" if m["age_min"] is None else m["age_min"], m["state"])
             for m in found]
    mine = [m for m in found if m["scope"] == change]
    if any(m["kind"] == "prod" and m["state"] == "expired" for m in mine):
        why = "the prod marker for %s expired" % change
    elif any(m["kind"] == "prod" and m["state"] == "consumed" for m in mine):
        why = "the prod marker for %s was already used by an approval" % change
    elif any(m["kind"] == "plan" for m in mine):
        why = "the marker for %s is a plan approval (no production word)" % change
    elif any(m["kind"] == "prod" for m in found):
        why = "the prod marker found is for another change"
    else:
        why = "no prod marker was recorded"
    # BUG-159: only the approval word, the production word and the change id count (D-10); the approval binds to
    # the commit passed with --sha (D-35), so a PR number or a version is never part of the phrase
    # D-50: the agent runs propose-release, shows its block and the human replies with a plain approval word
    return "found: %s \u2014 missing: a live prod marker for %s (%s); run propose-release --change %s --pr <n> " \
           "--sha <head>, show its \u00abEsta aprobaci\u00f3n implica:\u00bb block and ask for a plain approval " \
           "(\u00abapruebo\u00bb); naming it also works: \u00abaprobado para producci\u00f3n %s\u00bb" % (
               "; ".join(items) if items else "no approval marker", change, why, change, change)


def _followup_heads(prod):
    """The commits a live production approval was carried to after its first one (BUG-163)."""
    fol = prod.get("followups") if isinstance(prod, dict) and isinstance(prod.get("followups"), list) else []
    return {f.get("to") for f in fol if isinstance(f, dict) and isinstance(f.get("to"), str)}


def _followup(root, change, new_sha, by, repo=None):
    """BUG-163 (D-47, D-52): the human approves the change, not one merge. While the change's production approval
    is complete and unexpired and the change is not archived, a later commit of the same change (a follow-up PR, a
    missing file) is carried into it without asking the human again. Each move is kept in ``followups`` and in the
    audit log. Returns the updated record, or None when the approval cannot carry it."""
    _, loaded = load_change(root, change)
    if loaded.data.get("phase") == "archived":
        return None
    res = check_prod(root, change, qa=False)
    if not res["ok"]:
        return None
    ledger, _ = approval.read_ledger(root, change)
    prod = dict(ledger["prod"])
    fol = list(prod.get("followups") or []) if isinstance(prod.get("followups"), list) else []
    if repo is None:
        old = prod.get("head_sha")
        if old == new_sha:
            return prod
        prod["head_sha"] = new_sha
    else:
        repos = dict(prod.get("repos") or {}) if isinstance(prod.get("repos"), dict) else {}
        old = repos.get(repo)
        if old == new_sha:
            return prod
        repos[repo] = new_sha
        prod["repos"] = repos
    entry = {"from": old, "to": new_sha, "at": approval.iso(approval.now_dt()), "by": by}
    if repo is not None:
        entry["repo"] = repo
    fol.append(entry)
    prod["followups"] = fol
    approval.record_prod(root, change, prod)
    approval._audit(root, {"guard": "approval", "event": "prod-followup", "decision": "carried", "change": change,
                           "reason": "%s -> %s%s" % (str(old)[:12], new_sha[:12], (" (%s)" % repo) if repo else "")})
    return prod


def _approve_prod_bind_repo(args, root):
    """REQ-HF-006: bind a declared repo's release commit into the change's live production approval."""
    repo = args.repo.strip()
    sha = (args.sha or "").strip().lower()
    _, loaded = load_change(root, args.change)
    declared = loaded.data.get("repos") if isinstance(loaded.data.get("repos"), list) else []
    if repo not in declared:
        raise Refused("the repo %r is not declared by %s (spec.json repos: %s)"
                      % (repo, args.change, ", ".join(declared) or "none"), code="state.repo_undeclared")
    if not SHA_RE.match(sha):
        raise Refused("--sha must be the full commit id of the %s PR head (40 or 64 hex), got %r" % (repo, args.sha),
                      code="state.prod_sha")
    res = check_prod(root, args.change, qa=False)
    if not res["ok"]:
        raise Refused("no complete, unexpired production approval of %s to bind %s into (%s: %s)"
                      % (args.change, repo, ", ".join(res["missing"]), res.get("reason", "")),
                      code="state.no_prod_approval")
    ledger, _ = approval.read_ledger(root, args.change)
    prod = dict(ledger["prod"])
    repos = dict(prod.get("repos") or {}) if isinstance(prod.get("repos"), dict) else {}
    if repos.get(repo) not in (None, sha):  # BUG-163: a follow-up commit of the same change, no new OK
        moved = _followup(root, args.change, sha, args.by.strip() if args.by else "agent", repo=repo)
        if moved is None:
            raise Refused("%s is already bound to %s and the approval cannot carry a new commit (incomplete "
                          "approval or archived change)" % (repo, repos[repo][:12]), code="state.repo_bound")
        return kl.EXIT_OK, {"change": args.change, "phase": "prod", "source": "ledger", "written": "ledger",
                            "repo": repo, "sha": sha, "followup": True, "expires_at": moved.get("expires_at")}, [], [], \
            "%s: %s moved to %s within the same production approval (follow-up; the human is not asked again)" % (
                args.change, repo, sha[:12])
    repos[repo] = sha
    prod["repos"] = repos
    approval.record_prod(root, args.change, prod)
    out = {"change": args.change, "phase": "prod", "source": "ledger", "written": "ledger", "repo": repo,
           "sha": sha, "expires_at": prod.get("expires_at")}
    return kl.EXIT_OK, out, [], [], "%s: %s bound to %s in the production approval" % (
        args.change, repo, sha[:12])


def cmd_approve(args, root):
    key = "prod" if args.phase in ("prod", "deployed") else _key_of(args.phase)
    if key is None:
        raise Refused("unknown phase %r" % args.phase, code="state.unknown_phase")
    if args.write_spec and key != "prod":
        raise Usage("--write-spec is only for prod")
    if args.sha and key != "prod":
        raise Usage("--sha is only for prod")
    if getattr(args, "repo", None) and (key != "prod" or args.write_spec):
        raise Usage("--repo is only for prod (without --write-spec)")
    change_spec_path(root, args.change)  # exit 4 if the change does not exist
    if key == "prod" and args.write_spec:
        return _approve_prod_write_spec(args, root)
    _require(args, ("by", "role", "ref"))
    if args.role not in ROLES:
        raise Refused("--role must be human or ceo-delegate", code="state.role")
    date = _date_arg(args.date)
    by, ref = args.by.strip(), args.ref.strip()
    if key == "prod":
        if args.role != "human":
            raise Refused("production approval is never delegated", code="state.delegated")
        if not PROD_REF.match(ref):
            raise Refused("prod --ref must be a D-NN or a PR approval URL (got %r)" % ref, code="state.ref")
        if args.repo:
            return _approve_prod_bind_repo(args, root)
        marker, scope, reasons = approval.find_valid(root, args.change, kinds=("prod",), ttl_min=reviewed_ttl(root),
                                                     project_scope=False)  # BUG-41
        plan_ok = False
        if marker is None:  # D-54 (BUG-164): the human's approved plan is the production approval; one approval
            pm, pscope, _ = approval.find_valid(root, args.change, kinds=("plan",), ttl_min=reviewed_ttl(root))
            if pm is not None and pm.get("kind") == "plan":
                marker, scope, plan_ok = pm, pscope, True
        if marker is None:  # BUG-163: the change's live approval carries a follow-up commit
            cand = resolve_commit(root, args.sha or "HEAD")
            moved = _followup(root, args.change, cand, by) if cand else None
            if moved is not None:
                return kl.EXIT_OK, {"change": args.change, "phase": "prod", "source": "ledger", "written": "ledger",
                                    "prod": moved, "followup": True}, [], [], \
                    "%s: commit %s carried into the existing production approval (follow-up of the same change); " \
                    "the human is not asked again" % (args.change, cand[:12])
            raise Refused("production approval needs a prod-kind approval marker: the human's own approval of the "
                          "release proposal, or a message with an approval word and a production word naming the "
                          "change (D-10, D-50); none is valid for %s (%s). %s"
                          % (args.change, ", ".join("%s: %s" % kv for kv in sorted(reasons.items())),
                             marker_report(root, args.change)), code="state.no_prod_marker")
        listed = marker.get("sha") if isinstance(marker.get("sha"), str) and SHA_RE.match(marker["sha"]) else None
        head_sha = resolve_commit(root, args.sha or listed or "HEAD")  # D-35
        if head_sha is None:
            raise Refused("cannot bind the production approval to a commit: %r is not a commit of this repository "
                          "(D-35; pass --sha with the head the human approved)" % (args.sha or listed or "HEAD"),
                          code="state.prod_sha")
        carry = None
        if listed is not None and head_sha != listed:  # D-50: the human approved the commit the proposal listed;
            carry, head_sha = head_sha, listed       # BUG-163: a later commit of the change is carried as a follow-up
        rec = approval.prod_record(marker, scope, by, ref, date, head_sha)
        approval.record_prod(root, args.change, rec)
        # BUG-41: one production approval, one change; D-47: the same message stays the plan approval
        if not plan_ok:  # D-54: a plan approval is never consumed by a release; it lasts until the plan ends
            approval.mark_prod_used(root, scope, created_at=marker.get("created_at"))
        if carry is not None:
            rec = _followup(root, args.change, carry, by) or rec
            head_sha = rec.get("head_sha") or head_sha
        res = {"change": args.change, "phase": "prod", "source": "ledger", "written": "ledger", "prod": rec}
        return kl.EXIT_OK, res, [], [], "%s: prod approval recorded in the release ledger (ref %s, commit %s, " \
                                        "valid until the change is archived); spec.json untouched (D-03)" % (
                                            args.change, ref, head_sha[:12])
    marker, scope, _ = approval.find_valid(root, args.change, kinds=("plan", "prod"), ttl_min=reviewed_ttl(root))
    warnings = []
    if marker is not None:  # BUG-157 D1: a message evidences only the phase that was current when it was typed
        _, loaded_now = load_change(root, args.change)
        entered = None
        for e in reversed(loaded_now.data.get("phase_history") or []):
            if isinstance(e, dict) and _key_of(e.get("phase")) == key:
                entered = parse_dt(e.get("entered_at"))
                break
        created = parse_dt(marker.get("created_at"))
        if entered is not None and created is not None and created < entered:
            warnings.append(kl.issue("state.marker_predates_phase", "the approval marker of %s was typed before %s "
                                     "began (it approved an earlier step): recorded with evidence.marker = none; it "
                                     "still counts as the plan approval for the plan-gate (D-47)" % (scope, key),
                                     severity="warning", path="$.approvals.%s.evidence" % key))
            marker, scope = None, None
    if marker is None and not warnings:
        warnings.append(kl.issue("state.no_marker", "no valid approval marker for %s: recorded with "
                                 "evidence.marker = none (a warning in 3.12.0)" % args.change,
                                 severity="warning", path="$.approvals.%s.evidence" % key))
    ev = approval.evidence(marker, scope)

    def mutate(data):
        aps = _approvals(data)
        old = aps.get(key) if isinstance(aps.get(key), dict) else {}
        aps[key] = {"generated": old.get("generated", True) if isinstance(old.get("generated"), bool) else True,
                    "approved": True, "by": by, "role": args.role, "date": date, "ref": ref, "evidence": ev}
        data["updated_at"] = now_iso()
        return {"change": args.change, "phase": key, "written": "spec.json", "approval": aps[key]}

    path, res, _ = transact(root, args.change, mutate)
    res["file"] = rel(root, path)
    return kl.EXIT_OK, res, [], warnings, "%s: approvals.%s approved by %s (%s, ref %s)" % (
        args.change, key, by, args.role, ref)


# --------------------------------------------------------------------------- release proposal (D-50)
class _ItemStart(argparse.Action):
    """``--change`` opens a new item; the options after it (``--repo --pr --sha --effect``) belong to it."""

    def __call__(self, parser, ns, values, option_string=None):
        items = list(getattr(ns, "items", None) or [])
        items.append({"change": values})
        ns.items = items


class _ItemField(argparse.Action):
    def __call__(self, parser, ns, values, option_string=None):
        items = getattr(ns, "items", None) or []
        if not items:
            parser.error("%s comes after the --change it belongs to" % option_string)
        if self.dest in items[-1]:
            parser.error("%s given twice for --change %s" % (option_string, items[-1]["change"]))
        items[-1][self.dest] = values


def _proposal_owner(session_root, anchor, cid, repo):
    """The clone (top level) that holds change ``cid``: ``--repo`` (a path, or a clone name the prod-gate's
    discovery finds), else the session's project, else the one local clone that holds it committed."""
    anchors = [a for a in (session_root and str(session_root), anchor, os.environ.get("CLAUDE_PROJECT_DIR"),
                           os.getcwd()) if a]
    if repo:
        if os.path.isdir(os.path.expanduser(repo)):
            top = clones.toplevel(os.path.expanduser(repo))
            if not top:
                raise Refused("--repo %s is not a git clone" % repo, code="state.proposal_repo")
            cands = [top]
        else:
            cands = clones.find_clones(anchors, repo)
            if not cands:
                raise Refused("no local clone answers to --repo %s" % repo, code="state.proposal_repo")
        held = [t for t in cands if (Path(t) / pj.CHANGES_DIR / cid / "spec.json").is_file()]
        if not held:
            raise Refused("change %s is not in %s" % (cid, ", ".join(cands)), code="state.proposal_change")
        if len(held) > 1:
            raise Refused("change %s is held by %d clones named %s (%s); pass --repo with the path"
                          % (cid, len(held), repo, ", ".join(held)), code="state.proposal_change")
        return held[0]
    if session_root is not None and (Path(session_root) / pj.CHANGES_DIR / cid / "spec.json").is_file():
        return clones.toplevel(str(session_root)) or os.path.realpath(str(session_root))
    index, searched = approval.clones_holding(anchors, [cid])
    owners = sorted((index.get(cid) or {}).values())
    if len(owners) == 1:
        return owners[0]
    if len(owners) > 1:
        raise Refused("change %s is held by %d clones (%s); pass --repo with the one you mean"
                      % (cid, len(owners), ", ".join(owners)), code="state.proposal_change")
    loose = (getattr(approval.clones_holding, "uncommitted", {}) or {}).get(cid)
    raise Refused("change %s is not in this project nor committed in any of the %d local clones searched%s; pass "
                  "--repo" % (cid, searched, (" (uncommitted in %s)" % ", ".join(loose)) if loose else ""),
                  code="state.proposal_change")


def cmd_propose_release(args, root):
    items = getattr(args, "items", None) or []
    if not items:
        raise Usage("propose-release needs at least one --change")
    anchor = approval.session_anchor(root, os.getcwd())
    seen, out = set(), []
    for it in items:
        cid = (it.get("change") or "").strip()
        if not approval.valid_scope(cid) or cid == approval.SCOPE_PROJECT:
            raise Usage("invalid change id %r" % cid)
        missing = [f for f in ("pr", "sha") if not (it.get(f) or "").strip()]
        if missing:
            raise Usage("--change %s needs %s" % (cid, " and ".join("--" + f for f in missing)))
        pr = it["pr"].strip().lstrip("#")
        if not re.match(r"^[0-9]{1,9}$", pr):
            raise Usage("--pr must be the PR number (got %r)" % it["pr"])
        owner = _proposal_owner(root, anchor, cid, (it.get("repo") or "").strip() or None)
        if (cid, owner) in seen:
            raise Usage("change %s is listed twice" % cid)
        seen.add((cid, owner))
        sha = resolve_commit(owner, it["sha"])
        if sha is None:
            raise Refused("--sha %s is not a commit of %s (fetch the PR head there first)" % (it["sha"], owner),
                          code="state.prod_sha")
        effect = (it.get("effect") or "").strip() or (
            "merge a producci\u00f3n; el pipeline despliega" if args.lang == "es" else
            "merge to production; the pipeline deploys")
        out.append({"change": cid, "repo": owner, "pr": int(pr), "sha": sha, "effect": effect[:200]})
    p = approval.write_proposal(anchor, out, ttl_min=args.expires_min)
    block = approval.proposal_block(p, lang=args.lang)
    res = {"proposal": p["id"], "shown_id": p["id"][:approval.PROPOSAL_ID_SHOWN], "expires_at": None,
           "items": p["items"], "block": block}
    note = ("\n\nShow the block above to the human verbatim (as printed, in a code block), once, then wait: it never "
            "expires, so do not regenerate it unless a commit changes. Their next own message "
            "with an approval word records a production approval for every change listed; the agent cannot "
            "approve it.")
    return kl.EXIT_OK, res, [], [], block + note


COMMANDS = {"validate": cmd_validate, "init": cmd_init, "next": cmd_next, "active": cmd_active, "advance": cmd_advance,
            "generated": cmd_generated, "skip": cmd_skip, "reopen": cmd_reopen, "approve": cmd_approve,
            "check-prod": cmd_check_prod, "propose-release": cmd_propose_release, "qa-pass": cmd_qa_pass}


def build_parser():
    top = argparse.ArgumentParser(add_help=False)
    top.add_argument("--root", help="Karvey project root (default: walk up from the cwd)")
    top.add_argument("--json", action="store_true", help="print one JSON envelope")
    # the same options after the command; SUPPRESS keeps a value given before the command
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--root", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    common.add_argument("--json", action="store_true", default=argparse.SUPPRESS, help="print one JSON envelope")
    p = argparse.ArgumentParser(prog="karvey-state.py", description="Karvey state tool (architecture §1.2)",
                                parents=[top])
    sub = p.add_subparsers(dest="command")
    v = sub.add_parser("validate", parents=[common], help="validate spec.json / project.json")
    v.add_argument("paths", nargs="*", metavar="PATH")
    v.add_argument("--all", action="store_true", help="every spec.json and project.json under docs/spec")
    v.add_argument("--strict", action="store_true", help="strict mode (overrides project.json:schema_mode)")
    v.add_argument("--fix", action="store_true", help="migrate legacy shapes (§2.5); the diff is printed first")
    v.add_argument("--dry-run", action="store_true", help="with --fix: show the diff, write nothing")
    v.add_argument("--accept-proposed", action="store_true", help="with --fix: also apply the proposed tier (D-09)")
    it = sub.add_parser("init", parents=[common], help="create a change's state: phase init + phase_history")
    it.add_argument("change")
    it.add_argument("--by", help="who opens the change (recorded in phase_history)")
    n = sub.add_parser("next", parents=[common], help="the computed next phase of a change")
    n.add_argument("change")
    sub.add_parser("active", parents=[common], help="the active change (§5)")
    a = sub.add_parser("advance", parents=[common], help="apply a forward edge of the phase graph")
    a.add_argument("change")
    a.add_argument("to")
    a.add_argument("--by", help="who applies it (recorded in phase_history)")
    a.add_argument("--pipeline-run", help="deployed only: URL of the green production pipeline run")
    a.add_argument("--post-deploy-check", choices=["pass"], help="deployed only: the post-deploy check passed")
    gnr = sub.add_parser("generated", parents=[common], help="approvals.<phase>.generated = true")
    gnr.add_argument("change")
    gnr.add_argument("phase")
    sk = sub.add_parser("skip", parents=[common], help="record a skipped phase with its reason")
    sk.add_argument("change")
    sk.add_argument("phase")
    sk.add_argument("--reason")
    ro = sub.add_parser("reopen", parents=[common], help="backward edge (karvey-iterate, spec-gap)")
    ro.add_argument("change")
    ro.add_argument("phase")
    ro.add_argument("--reason")
    ro.add_argument("--ref")
    apv = sub.add_parser("approve", parents=[common], help="record an approval (prod → the release ledger)")
    apv.add_argument("change")
    apv.add_argument("phase")
    apv.add_argument("--by")
    apv.add_argument("--role")
    apv.add_argument("--ref")
    apv.add_argument("--date", help="ISO 8601 with time and zone (default: now)")
    apv.add_argument("--write-spec", action="store_true", help="prod only: copy the ledger/D-NN approval into spec.json")
    apv.add_argument("--sha", help="prod only: the head commit the human approved (default HEAD; D-35)")
    apv.add_argument("--repo", help="prod only: bind this declared repo's release commit (--sha, full id) into "
                                    "the change's live production approval (REQ-HF-006)")
    pr_ = sub.add_parser("propose-release", parents=[common],
                         help="D-50: list what a production approval carries out (one pending proposal)")
    pr_.add_argument("--change", action=_ItemStart, dest="items", metavar="ID", help="a change to release (repeat)")
    pr_.add_argument("--repo", action=_ItemField, metavar="PATH|NAME", help="the clone that holds that change")
    pr_.add_argument("--pr", action=_ItemField, metavar="N", help="its pull request number")
    pr_.add_argument("--sha", action=_ItemField, metavar="REV", help="its PR head commit")
    pr_.add_argument("--effect", action=_ItemField, metavar="TEXT", help="what the approval carries out")
    pr_.add_argument("--lang", choices=["es", "en"], default="es", help="language of the block (default es)")
    pr_.add_argument("--expires-min", type=int, default=approval.PROPOSAL_TTL_MIN,
                     help="ignored since 3.13.3: a proposal never expires by time (D-54)")
    qp = sub.add_parser("qa-pass", parents=[common], help="D-55: a QA review covers this commit (needed for prod)")
    qp.add_argument("change")
    qp.add_argument("--sha", help="the reviewed commit (default HEAD)")
    qp.add_argument("--review", help="the review document under docs/spec/changes/<id>/qa/")
    qp.add_argument("--repo", help="a declared repo: --sha is that repo's full commit id")
    cp = sub.add_parser("check-prod", parents=[common], help="is a human prod approval recorded? (prod-gate)")
    cp.add_argument("change")
    cp.add_argument("--sha", help="the commit being released; it must be the approved one (D-35)")
    cp.add_argument("--repo", help="a declared repo: its bound commit must be --sha (REQ-HF-009)")
    return p


def main(argv=None):
    parser = build_parser()
    as_json = "--json" in (argv if argv is not None else sys.argv[1:])
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        code = exc.code if isinstance(exc.code, int) else kl.EXIT_USAGE
        if code != 0 and as_json:
            kl.emit(kl.envelope(TOOL, kl.EXIT_USAGE, errors=[kl.issue("usage", "invalid arguments")]), True)
        return kl.EXIT_USAGE if code != 0 else 0
    if not args.command:
        parser.print_help(sys.stderr)
        return kl.EXIT_USAGE
    try:
        if args.command == "propose-release":  # D-50: a session outside a Karvey project may release one
            root = pj.find_root(start=os.getcwd(), root=getattr(args, "root", None))
        else:
            root = resolve_root(args)
        code, result, errors, warnings, human = COMMANDS[args.command](args, root)
    except Usage as exc:
        return kl.emit(kl.envelope(TOOL, kl.EXIT_USAGE, errors=[kl.issue("usage", str(exc))]), args.json)
    except Refused as exc:
        return kl.emit(kl.envelope(TOOL, kl.EXIT_REFUSED, result=exc.result,
                                   errors=[kl.issue(exc.code, str(exc))]), args.json, human=None)
    except NotFound as exc:
        return kl.emit(kl.envelope(TOOL, kl.EXIT_NOT_FOUND, errors=[kl.issue("state.not_found", str(exc))]),
                       args.json)
    except (atomicio.LockBusy, atomicio.CASConflict) as exc:
        return kl.emit(kl.envelope(TOOL, kl.EXIT_REFUSED, errors=[kl.issue("state.concurrent", str(exc))]),
                       args.json)
    except Exception as exc:  # pragma: no cover - last resort, exit 5
        return kl.emit(kl.envelope(TOOL, kl.EXIT_INTERNAL,
                                   errors=[kl.issue("internal", "%s: %s" % (type(exc).__name__, exc))]),
                       args.json)
    return kl.emit(kl.envelope(TOOL, code, result=result, errors=errors, warnings=warnings), args.json,
                   human=human)


if __name__ == "__main__":
    from karvey_lib import pluginver  # noqa: E402
    pluginver.maybe_reexec(__file__)  # BUG-163: an older cached copy runs the installed version
    sys.exit(main())
