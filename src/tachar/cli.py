"""Command line interface: ``tachar scan | redact | restore | proxy | kinds``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .engine import MODES, Redactor, Vault
from .recognizers import RECOGNIZERS, detect


def _read(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    return Path(path).read_text("utf-8", errors="replace")


def _write(text: str, path: str | None) -> None:
    if path and path != "-":
        Path(path).write_text(text, "utf-8")
    else:
        sys.stdout.write(text)


def _csv(value: str | None) -> list[str] | None:
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


def _line_col(text: str, offset: int) -> tuple[int, int]:
    line = text.count("\n", 0, offset) + 1
    col = offset - (text.rfind("\n", 0, offset) + 1) + 1
    return line, col


def _hide(value: str) -> str:
    keep = 2 if len(value) > 6 else 0
    return value[:keep] + "*" * max(0, len(value) - keep * 2) + (value[-keep:] if keep else "")


def cmd_scan(args: argparse.Namespace) -> int:
    results = []
    for path in args.paths or ["-"]:
        text = _read(path)
        for f in detect(
            text,
            kinds=_csv(args.kinds),
            countries=_csv(args.countries),
            min_score=args.min_score,
        ):
            line, col = _line_col(text, f.start)
            results.append((path, line, col, f))
    if args.format == "json":
        rows = []
        for path, line, col, f in results:
            d = f.to_dict()
            if not args.show_values:
                d["text"] = _hide(f.text)
            rows.append({"path": path, "line": line, "column": col, **d})
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    elif args.format == "sarif":
        print(json.dumps(_sarif(results), ensure_ascii=False, indent=2))
    else:
        for path, line, col, f in results:
            shown = f.text if args.show_values else _hide(f.text)
            check = "checksum ok" if f.validated else "pattern"
            print(f"{path}:{line}:{col}: {f.kind} {shown} ({check}, score {f.score:.2f})")
        if results:
            kinds = sorted({f.kind for *_, f in results})
            print(f"\n{len(results)} finding(s): {', '.join(kinds)}", file=sys.stderr)
        else:
            print("no personal data found", file=sys.stderr)
    return 1 if results and not args.exit_zero else 0


def _sarif(results: list) -> dict:
    rules = sorted({f.kind for *_, f in results})
    return {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "tachar",
                        "version": __version__,
                        "informationUri": "https://github.com/victorbarrera1/tachar",
                        "rules": [
                            {"id": k, "shortDescription": {"text": f"Personal data: {k}"}}
                            for k in rules
                        ],
                    }
                },
                "results": [
                    {
                        "ruleId": f.kind,
                        "level": "warning",
                        "message": {"text": f"{f.kind} found ({_hide(f.text)})"},
                        "locations": [
                            {
                                "physicalLocation": {
                                    "artifactLocation": {"uri": path},
                                    "region": {"startLine": line, "startColumn": col},
                                }
                            }
                        ],
                    }
                    for path, line, col, f in results
                ],
            }
        ],
    }


def _redactor(args: argparse.Namespace) -> Redactor:
    vault = Vault.load(args.vault) if getattr(args, "vault", None) else None
    return Redactor(
        getattr(args, "mode", "pseudonymize"),
        kinds=_csv(getattr(args, "kinds", None)),
        countries=_csv(getattr(args, "countries", None)),
        min_score=getattr(args, "min_score", 0.5),
        vault=vault,
        seed=getattr(args, "seed", "tachar"),
    )


def cmd_redact(args: argparse.Namespace) -> int:
    r = _redactor(args)
    text = _read(args.path)
    if args.json:
        out = json.dumps(r.redact_obj(json.loads(text)), ensure_ascii=False, indent=2) + "\n"
    else:
        out = r.redact(text)
    _write(out, args.output)
    if args.vault and args.mode in ("pseudonymize", "fake"):
        r.vault.save(args.vault)
    if not args.json:
        print(f"{len(r.last_findings)} value(s) replaced", file=sys.stderr)
    return 0


def cmd_restore(args: argparse.Namespace) -> int:
    r = Redactor(vault=Vault.load(args.vault))
    if not len(r.vault):
        print(f"vault {args.vault} is empty or missing", file=sys.stderr)
        return 2
    _write(r.restore(_read(args.path)), args.output)
    return 0


def cmd_proxy(args: argparse.Namespace) -> int:
    from .proxy import serve

    serve(
        args.upstream,
        host=args.host,
        port=args.port,
        mode=args.mode,
        countries=_csv(args.countries),
        vault_path=args.vault,
    )
    return 0


def cmd_kinds(args: argparse.Namespace) -> int:
    seen = set()
    for rec in RECOGNIZERS:
        line = f"{rec.kind:10} {rec.description}"
        if line not in seen:
            seen.add(line)
            print(line)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="tachar",
        description="Find, redact and restore Latin American personal data in text sent to LLMs.",
    )
    p.add_argument("--version", action="version", version=f"tachar {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    def filters(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--countries", help="limit to these countries, e.g. CL,BR,MX")
        sp.add_argument("--kinds", help="limit to these kinds, e.g. CL_RUT,EMAIL")
        sp.add_argument("--min-score", type=float, default=0.5, help="default: 0.5")

    s = sub.add_parser("scan", help="report personal data in files (exit 1 if any)")
    s.add_argument("paths", nargs="*", help="files to scan; '-' or nothing reads stdin")
    s.add_argument("--format", choices=["text", "json", "sarif"], default="text")
    s.add_argument("--show-values", action="store_true", help="print values unmasked")
    s.add_argument("--exit-zero", action="store_true", help="exit 0 even with findings")
    filters(s)
    s.set_defaults(func=cmd_scan)

    r = sub.add_parser("redact", help="replace personal data in a file or stdin")
    r.add_argument("path", nargs="?", default="-")
    r.add_argument("--mode", choices=MODES, default="pseudonymize")
    r.add_argument("--vault", help="JSON file that keeps the mapping, needed to restore")
    r.add_argument("--json", action="store_true", help="input is JSON: redact every string")
    r.add_argument("--seed", default="tachar", help="seed for --mode fake")
    r.add_argument("-o", "--output")
    filters(r)
    r.set_defaults(func=cmd_redact)

    st = sub.add_parser("restore", help="put original values back using a vault")
    st.add_argument("path", nargs="?", default="-")
    st.add_argument("--vault", required=True)
    st.add_argument("-o", "--output")
    st.set_defaults(func=cmd_restore)

    px = sub.add_parser("proxy", help="run a redacting proxy in front of an LLM API")
    px.add_argument(
        "--upstream",
        default="https://api.openai.com",
        help="provider base URL (default: https://api.openai.com)",
    )
    px.add_argument("--host", default="127.0.0.1")
    px.add_argument("--port", type=int, default=8787)
    px.add_argument("--mode", choices=["pseudonymize", "fake"], default="pseudonymize")
    px.add_argument("--countries")
    px.add_argument("--vault", help="share one vault across requests and save it here")
    px.set_defaults(func=cmd_proxy)

    k = sub.add_parser("kinds", help="list the kinds of data tachar recognizes")
    k.set_defaults(func=cmd_kinds)
    return p


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stdin):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = build_parser().parse_args(argv)
    return int(args.func(args) or 0)


if __name__ == "__main__":
    raise SystemExit(main())
