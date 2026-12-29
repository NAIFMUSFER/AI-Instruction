"""The run of the reading harness: many descriptions through the reading, one by one, and their score.

    python3 tests/reading/run_reading.py --texts PATH… --out RUNS/<name> [--service text|design] [--first N]
            [--fault KIND:RATE] [--live --stop-at USD [--new-runs]] [--replay DIR [--false N[:M]]] [--hidden | --show]

Without ``--live`` nothing is sent: every provider key leaves the environment before the first worker starts,
and the answers are made from the labels (fake_reader.py). ``--fault`` spoils a share of them.

``--live`` sends paid requests, through the product's own process runner, and needs ``--stop-at``. The money
of all runs together is the sum of every paid record in every folder beside ``--out``: they all stand in one
folder of runs, which the first of them opens with ``--new-runs`` and which every later one must find. A
record is on the disk before its request leaves, and counts at the most it can cost until its price is
known: a crash, a kill or a restart cannot make it cheaper. One folder sends no text twice; another folder
pays for it again. Three requests in a row without an answer end the run; started again, it goes on with the
next text. Every label is tried before the first request.

A line of a reading on words that no label covers waits for a reader: the verdict is held back until
``--replay DIR --false N:M`` says that N of them are false, M of these in plot, storeys or ruled out.

Only the 330 texts of corpus/ show their words here. Of every other file (``--hidden``, or without
``--show``) counts alone are printed and stored outside the folder of the run; ``unseen`` is never shown.
"""
from __future__ import annotations

import argparse
import contextlib
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
sys.path[:0] = [p for p in (str(HERE.parents[1]), str(HERE)) if p not in sys.path]

import acs_facts as F
import fake_reader as FAKE
import labels as L
import score as S

CEILING_USD = 9.0                                          # the owner's, for all runs together
UNKNOWN_CENTS = 20.0                                       # the most one request can cost: a record nobody can read
LOCK = ".lock"                                             # held by a run, and left as the mark of a folder of runs
PAID = ".paid"                                             # the mark of the one folder whose runs share the owner's money


class Stop(SystemExit):
    """The run cannot start: said in one line."""

    def __init__(self, words):
        print("[reading] refused: " + words, file=sys.stderr)
        super().__init__(2)


# ── the records and their money ──────────────────────────────────────────────
def _records(folder):
    return sorted((p for p in folder.glob("*.json") if p.stem.isdigit()), key=lambda p: int(p.stem))


def _load(path):
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        return record if isinstance(record, dict) else None
    except (OSError, ValueError):
        return None


def _amount(value):
    return float(value) if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def not_sent(record):
    """Did the service say that it took nothing? Only then may the text be asked again."""
    return bool(record) and record.get("state") == "done" and isinstance(record.get("error"), dict) and record["error"].get("sent") is False


def cents(record):
    """What a record counts: its usage, nothing when nothing was sent, else the most it can cost."""
    if record is None:
        return UNKNOWN_CENTS
    if not_sent(record):
        return 0.0
    used = record.get("usage") if record.get("state") == "done" else None
    known = _amount(used.get("cents")) if isinstance(used, dict) else None
    if known is not None:
        return known
    worst = _amount(record.get("worst_cents"))
    return UNKNOWN_CENTS if worst is None else worst


def _is_dry(record):
    return bool(record) and str(record.get("by")).startswith(Fake.word)


def spent(runs, live=False):
    """Cents of every record in every folder of ``runs``, read from the disk each time. ``live``: without
    those of the dry runs, which nobody paid."""
    records = [_load(path) for folder in runs.iterdir() if folder.is_dir() for path in _records(folder)]
    return sum(cents(record) for record in records if not (live and _is_dry(record)))


def _write(path, record):
    """The record is on the disk, whole, before this returns."""
    part = path.with_suffix(".part")
    with open(part, "w", encoding="utf-8") as out:
        json.dump(record, out, ensure_ascii=False)
        out.flush()
        os.fsync(out.fileno())
    os.replace(part, path)
    folder = os.open(path.parent, os.O_RDONLY)
    try:
        os.fsync(folder)
    finally:
        os.close(folder)


@contextlib.contextmanager
def _alone(runs):
    """One run at a time in a folder of runs: two would each spend the money the other counted on."""
    with open(runs / LOCK, "w", encoding="utf-8") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise Stop("another run is at work in this folder of runs") from None
        yield


def text_key(text):
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()


# ── who answers ──────────────────────────────────────────────────────────────
class Fake:
    """The dry run's service."""
    target, live, word = FAKE.TARGET, False, "fake "

    def __init__(self, service, fault=None):
        self.service, self.fault = service, fault
        self.name = self.word + "%s%s" % (service, " %s:%g" % fault if fault else "")

    def worst(self, text):
        return FAKE.WORST_CENTS

    def request(self, row):
        reply, kind, rate = L.as_reply(row), *(self.fault or ("", 0))
        chance = int(text_key(kind + row["text"])[:8], 16) / 2 ** 32
        if kind in ("cut", "slow"):
            raw = json.dumps(reply, ensure_ascii=False)
            hit = chance < rate
            return {"raw": raw[:len(raw) // 2] if hit and kind == "cut" else raw, "seconds": 30 if hit and kind == "slow" else 0.5}
        return {"raw": json.dumps(FAKE.spoil(reply, kind, rate, row["text"])[0] if kind else reply, ensure_ascii=False)}


class Live:
    """The product's own reading (acs_facts_read), paid."""
    live = True

    def __init__(self, service):
        import acs_facts_read as R
        self.reader, self.service, self.target = R, service, R.TARGET
        self.name = "%s %s %s" % (R.TARGET, service, hashlib.sha256(R.system().encode()).hexdigest()[:12])

    def worst(self, text):
        return self.reader.plan(text, self.service)["worst_cents"]

    def request(self, row):
        return {}


# ── one request ──────────────────────────────────────────────────────────────
def _failure(exc):
    """(usage or None, what is kept of an error: its class and code, never its words). ``sent`` False only
    where nothing left: any doubt is money."""
    from acs_generation_job import JobRejected
    from acs_plan_review import PlanError
    told = getattr(exc, "upstream", None)
    told = told if isinstance(told, dict) else {}
    error = {"class": type(exc).__name__, "code": getattr(exc, "code", None)}
    usage = told.get("usage") if isinstance(told.get("usage"), dict) else None
    if usage is None and (told.get("sent") is False or isinstance(exc, (JobRejected, PlanError))):
        error["sent"] = False
    return usage, error


def ask(answers, row, path, worst):
    """Sends one text and keeps what came. The record says «sent» before the request leaves."""
    from acs_facts_read import wall
    from acs_generation_job import default_runner
    record = {"text_key": text_key(row["text"]), "by": answers.name, "state": "sent", "worst_cents": worst}
    _write(path, record)
    began, raw, usage, error = time.monotonic(), None, None, None
    try:
        got = default_runner().run(answers.target, {"text": row["text"], "max_provider_calls": 1, "service": answers.service, **answers.request(row)},
                                   timeout_s=wall(row["text"]))
        raw, usage = got.get("raw"), got.get("usage")
        FAKE.asked_outside.extend([1] * got.get("asked_outside", 0))    # what the worker of a dry run tried
    except Exception as exc:                               # noqa: BLE001 - every failure is a record with its money
        usage, error = _failure(exc)
    seconds = time.monotonic() - began
    if isinstance(usage, dict):
        seconds = max(seconds, _amount(usage.get("seconds")) or 0)
    record = {**record, "state": "done", "raw": raw, "usage": usage, "seconds": round(seconds, 2), "error": error}
    _write(path, record)
    return record


# ── from records to a score ──────────────────────────────────────────────────
def item(row, record, found=True):
    """What score.py takes: a reading, a failure with its error, or a text that was never tried."""
    if not found or not_sent(record) and record["error"].get("code") != "FACTS_TOO_LONG":
        return {"row": row, "reading": None, "seconds": None, "cents": 0, "error": None}
    record = record or {}
    out = {"row": row, "reading": None, "seconds": record.get("seconds"), "cents": cents(record or None), "error": None}
    if record.get("state") != "done" or record.get("error"):
        return {**out, "error": (record.get("error") or {}).get("code") or (record.get("error") or {}).get("class") or "no answer"}
    try:
        return {**out, "reading": F.check(row["text"], F.parse(record.get("raw")))}
    except F.FactsError:
        return {**out, "error": "FACTS_UNREADABLE"}


def items(rows, folder):
    out = []
    for n, row in enumerate(rows, 1):
        path = folder / ("%d.json" % n)
        record = _load(path) if path.exists() else None
        if record is not None and record.get("text_key") != text_key(row["text"]):
            raise Stop("record %d of the folder is of another text" % n)
        out.append(item(row, record, path.exists()))
    return out


def checked(rows):
    """How many of the texts have a label out of the prompt's shape. A label that cannot be scored stops the
    run here: once the requests are paid it is too late."""
    out = 0
    for n, row in enumerate(rows, 1):
        try:
            S.score([{"row": row, "reading": F.check(row["text"], F.parse(json.dumps(L.as_reply(row)))), "error": None}])
            out += bool(L.problems(row))
        except Exception as exc:                           # noqa: BLE001 - its message may hold his words
            raise Stop("the labels of text %d cannot be scored: %s" % (n, type(exc).__name__)) from None
    return out


def _folded(part, known):
    """The numbers of a table without the names that only a label has, nor the number of a storey."""
    out = {}
    for name, numbers in part.items():
        name = "storey" if name.startswith("storey:") else name if name in known else "other shape"
        out[name] = {k: n + out.get(name, {}).get(k, 0) for k, n in numbers.items()}
    return sorted(out.items())


def _verdict(scored, by_hand):
    passed, missed = S.gate(scored, by_hand)
    if passed is not None:
        return "passed" if passed else "missed: " + "; ".join(missed)
    lines = scored["extra"]["no_label"] if by_hand is None else 0
    waits = [words % n for n, words in ((scored["left_out"], "%d texts of the files were left out"), (scored["not_read"], "%d texts were never tried"),
                                        (lines, "%d lines stand on no label and wait for a reader (details of the run, then --replay with --false)")) if n]
    return "no verdict: " + "; ".join(waits) + ("; missed so far: " + "; ".join(missed) if missed else "")


def summary(scored, by_hand=None):
    """The score in lines that hold no word of any text."""
    share = lambda n: "%d (%.1f %%)" % (n, 100 * n / scored["facts"]) if scored["facts"] else str(n)
    lines = ["texts %(texts)d: read %(read)d, failed %(failed)d, never tried %(not_read)d" % scored,
             "facts %d: %s" % (scored["facts"], ", ".join("%s %s" % (name, share(scored[name])) for name in S.CLASSES)),
             "of them told %(told)d, under a near name %(near)d" % scored,
             "wrong where none may be: " + ", ".join("%s %d" % x for x in scored["hard"].items()),
             "beside them: " + ", ".join("%s %d" % x for x in scored["extra"].items()),
             "seconds: half within %(p50)s, nine of ten within %(p90)s" % scored["seconds"], "cost: %.2f$" % (scored["cents"] / 100)]
    for title, known in (("by_kind", {"type", *F.KINDS}), ("by_scope", {"building", *F.SPEC["scopes"]})):
        lines += ["%s %s" % (title, name) + "".join("  %s %d" % (k, n) for k, n in part.items() if n) for name, part in _folded(scored[title], known)]
    if by_hand:
        lines.append("read by hand: %d of the lines on no label are false, %d of them in plot, storeys or ruled out" % by_hand)
    lines.append("gate: " + _verdict(scored, by_hand))
    return lines


def details(all_items):
    """Each fact that is not right, and each line that serves none, for the eye. It holds his words."""
    out = []
    for one in all_items:
        name = one["row"].get("id", "?")
        if one["reading"] is None:
            out.append("%s %s" % (name, "FAILED " + str(one["error"]) if one["error"] else "never tried"))
            continue
        judged = S.Judged(one["row"], one["reading"])
        show = lambda fact: json.dumps({k: v for k, v in fact.items() if k not in L._MARKS}, ensure_ascii=False)
        for fact in judged.facts:
            if fact["state"] != "right" or fact["why"]:
                out.append("%s %s %s %s%s" % (name, fact["state"], fact["why"] and "[" + fact["why"] + "]", show(fact["fact"]),
                                              " <- " + " + ".join(show(judged.lines[i]) for i in fact["lines"]) if fact["lines"] else ""))
        for line in judged.more:
            out.append("%s %s [%s] %s" % (name, "one more wrong" if line.get("counted", True) else "no label", line["why"], show(line["line"])))
        state, why = judged.type()
        if state not in ("right", None):
            out.append("%s type %s [%s]" % (name, state, why))
    return out


# ── the run ──────────────────────────────────────────────────────────────────
def run(rows, folder, answers, stop_usd, say=print):
    """Asks for every text that has no record, or one that says nothing was sent. True when none is left."""
    runs, silent = folder.parent, 0
    for n, row in enumerate(rows, 1):
        path = folder / ("%d.json" % n)
        known = _load(path) if path.exists() else None
        if path.exists() and known is None:
            continue                                       # unreadable: it counts at the most, and is a failed reading
        if known and known.get("text_key") != text_key(row["text"]):
            raise Stop("record %d of the folder is of another text" % n)
        if known and known.get("by") != answers.name:
            raise Stop("record %d of the folder was answered by another service, prompt or fault" % n)
        if known and (not not_sent(known) or known["error"].get("code") == "FACTS_TOO_LONG"):
            continue
        so_far = spent(runs, answers.live)
        try:
            worst = _amount(answers.worst(row["text"]))
        except ValueError as exc:                          # PlanError: there is no request to send
            code = getattr(exc, "code", None)
            if code != "FACTS_TOO_LONG":
                say("[reading] ended: no request can be made (%s)" % (code or type(exc).__name__))
                return False
            _write(path, {"text_key": text_key(row["text"]), "by": answers.name, "state": "done", "worst_cents": 0, "raw": None, "usage": None,
                          "seconds": 0, "error": {"class": "PlanError", "code": code, "sent": False}})
            continue
        worst = UNKNOWN_CENTS if worst is None else worst
        if stop_usd is not None and so_far + worst > stop_usd * 100 + 1e-9:
            say("[reading] ended by the money: spent=%.2f$ and this one's worst=%.1fc pass stop=%.2f$; %d texts were not asked"
                % (so_far / 100, worst, stop_usd, len(rows) - n + 1))
            return False
        say("[reading] %d/%d service=%s chars=%d worst=%.1fc spent=%.2f$ stop=%s"
            % (n, len(rows), answers.service, len(row["text"]), worst, so_far / 100, "none" if stop_usd is None else "%.2f$" % stop_usd))
        silent = silent + 1 if ask(answers, row, path, worst)["error"] else 0
        if silent == 3 and n < len(rows):                  # a wrong setting or an outage would spend every text for nothing
            say("[reading] ended: the last three requests brought no answer; look at their records, then start it again")
            return False
    return True


def _arguments(argv):
    parse = argparse.ArgumentParser(description="Score the reading of descriptions against their labels.")
    parse.add_argument("--texts", nargs="+", required=True, type=Path)
    parse.add_argument("--out", type=Path)
    parse.add_argument("--service", choices=("text", "design"), default="text")
    parse.add_argument("--first", type=int)
    parse.add_argument("--fault")
    parse.add_argument("--live", action="store_true")
    parse.add_argument("--stop-at", type=float)
    parse.add_argument("--new-runs", action="store_true")
    parse.add_argument("--replay", type=Path)
    parse.add_argument("--false")
    parse.add_argument("--hidden", action="store_true")
    parse.add_argument("--show", action="store_true")
    return parse.parse_args(argv)


def _fault(words):
    if not words:
        return None
    kind, _, rate = words.partition(":")
    try:
        rate = float(rate)
    except ValueError:
        rate = -1
    if kind not in FAKE.FAULTS or not 0 < rate <= 1:
        raise Stop("--fault takes KIND:RATE, a rate over 0 up to 1 and one of " + ", ".join(FAKE.FAULTS))
    return kind, rate


def _by_hand(words, scored):
    """(how many lines on no label are false, how many of them in plot, storeys or ruled out), or None."""
    if words is None:
        return None
    false, _, hard = words.partition(":")
    lines, worst = scored["extra"]["no_label"], scored["extra"]["no_label_hard"]
    if not false.isdecimal() or hard and not hard.isdecimal():
        raise Stop("--false takes N or N:M, M of the N in plot, storeys or ruled out")
    if int(false) and worst and not hard:
        raise Stop("%d of the lines on no label are in plot, storeys or ruled out: --false N:M says how many of the N are" % worst)
    false, hard = int(false), int(hard or 0)
    if false > lines or hard > min(false, worst) or false - hard > lines - worst:
        raise Stop("there are %d lines on no label, %d of them in plot, storeys or ruled out" % (lines, worst))
    return false, hard


def main(argv=None):
    args = _arguments(argv)
    ours = {p.resolve() for p in L.CORPUS}
    args.hidden = args.hidden or any(p.stem == "unseen" for p in args.texts) or not (args.show or all(p.resolve() in ours for p in args.texts))
    try:
        return _main(args)
    except Exception as exc:                               # noqa: BLE001
        if not args.hidden:
            raise
        print("[reading] failed: %s" % type(exc).__name__, file=sys.stderr)    # its message may hold his words
        return 1


def _main(args):
    fault = _fault(args.fault)
    if args.live:
        if os.environ.get("ACS_ENV") == "test" or os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"):
            raise Stop("a paid run never starts in a test or in CI")
        if args.stop_at is None or not 0 < args.stop_at <= CEILING_USD:
            raise Stop("--live needs --stop-at, over 0 and at most %g dollars for all runs together" % CEILING_USD)
        if fault or args.replay:
            raise Stop("--live takes neither --fault nor --replay")
    elif args.stop_at is not None and not args.stop_at > 0:
        raise Stop("--stop-at is an amount over 0")
    if args.false is not None and not args.replay:
        raise Stop("--false counts what a reader found in the lines of a run: it goes with --replay")
    if not args.live:
        FAKE.without_keys()                                # before any worker starts: it inherits this environment
        FAKE.shut_the_network()
    if not (args.replay or args.out):
        raise Stop("--out names the folder of the run")
    texts = [row for path in args.texts for row in L.load(path)]
    rows = texts[:args.first]
    if not rows:
        raise Stop("the files hold no text")
    print("[reading] %d texts of %d, %d of them with a label out of the prompt's shape" % (len(rows), len(texts), checked(rows)))
    if args.replay:
        if not args.replay.is_dir():
            raise Stop("there is no such folder to score again")
        folder, whole = args.replay.resolve(), True
    else:
        folder = args.out.resolve()
        if (folder / LOCK).exists() or (folder.parent.parent / LOCK).exists():
            raise Stop("--out is itself a folder of runs, or stands inside a run: the money of the others would not be counted")
        if args.live and args.new_runs == (folder.parent / PAID).exists():
            raise Stop("the paid runs stand in this folder already: --new-runs would be for another" if args.new_runs else
                       "no paid run stands beside --out, so what was spent elsewhere would not be counted; --new-runs opens the folder of the first one")
        folder.mkdir(parents=True, exist_ok=True)
        with _alone(folder.parent):
            if args.live:
                (folder.parent / PAID).touch()
            print("[reading] runs=%s spent=%.2f$ in %d folders" % (folder.parent, spent(folder.parent, args.live) / 100, sum(p.is_dir() for p in folder.parent.iterdir())))
            whole = run(rows, folder, Live(args.service) if args.live else Fake(args.service, fault), args.stop_at)
    every = items(rows, folder)
    scored = {**S.score(every), "left_out": len(texts) - len(rows)}
    print("\n".join(summary(scored, _by_hand(args.false, scored))))
    if not args.live and not args.replay:
        print("requests outside the fake: %d" % len(FAKE.asked_outside))
    if not args.replay:
        (folder / "score").write_text(json.dumps(scored, ensure_ascii=False, indent=1), encoding="utf-8")
        (folder / "details").write_text("\n".join(details(every)) + "\n", encoding="utf-8")
    if not args.hidden:
        print("\n".join(details(every)))
    return 0 if whole and not scored["not_read"] and not scored["left_out"] else 3


if __name__ == "__main__":
    sys.exit(main())
