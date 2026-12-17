"""Run the bundled synthetic case, a private plan or a separate benefit review."""

import argparse
import json
from pathlib import Path

from .model import InputError, observed, project
from .report import render


def _unique(items):
    result = {}
    for key, value in items:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = value
    return result


def _read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=_unique)


def _destination(path, private):
    target = path.resolve()
    if private and any((parent / ".git").exists() for parent in target.parents):
        raise InputError("store private reports outside Git worktrees")
    if path.exists() or path.is_symlink() or not target.parent.is_dir():
        raise InputError("choose a new file in an existing directory")
    return target


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", nargs="?", type=Path, help="plan JSON (default synthetic)")
    parser.add_argument("--cash", type=Path, help="reconciled ledger JSON for a planning file")
    parser.add_argument("--benefits", type=Path, help="standalone benefit summary JSON")
    parser.add_argument("--html", type=Path, help="create an offline HTML report")
    parser.add_argument("--json", type=Path, help="create a JSON report (default stdout)")
    args = parser.parse_args(argv)
    if args.benefits and (args.plan or args.cash):
        parser.error("review observed benefits separately from scenarios")
    if args.cash and not args.plan:
        parser.error("supply a planning file with the cash export")
    try:
        if args.benefits:
            result = observed(_read(args.benefits))
        else:
            plan = _read(args.plan or Path(__file__).with_name("example.json"))
            cash = _read(args.cash) if args.cash else None
            if args.cash and not isinstance(cash, dict):
                raise InputError("cash export must be a JSON object")
            result = project(plan, cash)
        private = result["kind"] != "synthetic"
        data = json.dumps(result, ensure_ascii=True, allow_nan=False, indent=2) + "\n"
        outputs = []
        if args.html:
            outputs.append((_destination(args.html, private), render(result)))
        if args.json:
            outputs.append((_destination(args.json, private), data))
        if len({path for path, _ in outputs}) != len(outputs):
            raise InputError("choose separate paths for each output")
        if not outputs:
            print(data, end="")
        for path, content in outputs:
            with path.open("x", encoding="utf-8") as handle:
                handle.write(content)
    except InputError as exc:
        parser.error(str(exc))
    except (OSError, ValueError, KeyError, TypeError, AttributeError, OverflowError, RecursionError) as exc:
        parser.error(f"could not process file or input ({type(exc).__name__}) — check format, "
                     "cutoff, coverage and output paths. Private outputs require new paths outside Git.")


if __name__ == "__main__":
    main()
