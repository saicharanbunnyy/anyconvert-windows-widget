import argparse
import sys
from pathlib import Path

from .core import EDGES, ConversionError, convert, detect, fmt, is_lossy, route, targets


def main():
    ap = argparse.ArgumentParser(prog="anyconvert", description="Convert files locally.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("convert", help="convert one or more files")
    c.add_argument("files", nargs="+", type=Path)
    c.add_argument("--to", required=True, help="target format, e.g. pdf")
    c.add_argument("--out", type=Path, help="output folder (default: next to input)")
    c.add_argument("--force", action="store_true", help="overwrite existing files")
    f = sub.add_parser("formats", help="list formats, or targets for one format")
    f.add_argument("source", nargs="?")
    s = sub.add_parser("serve", help="start the browser interface")
    s.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()

    if a.cmd == "serve":
        from .web import serve
        serve(a.port)
    elif a.cmd == "formats":
        for src in [fmt(a.source)] if a.source else sorted(EDGES):
            print(f"{src:8} -> {', '.join(targets(src)) or '(none)'}")
    else:
        failed = 0
        for file in a.files:
            try:
                src, dst_fmt = detect(file), fmt(a.to)
                path = route(src, dst_fmt)
                stem = file.name[:-7] if file.name.lower().endswith(".tar.gz") else file.stem
                dest = (a.out or file.parent) / f"{stem}.{dst_fmt}"
                if not a.force and (dest.exists() or Path(f"{dest}.zip").exists()):
                    raise ConversionError(f"{dest.name} exists (use --force)")
                made = convert(file, dest)
                note = "  [layout/formatting may be lost]" if is_lossy(path) else ""
                print(f"OK   {file} -> {made}  ({' > '.join(path)}){note}")
            except (ConversionError, OSError) as e:
                failed += 1
                print(f"FAIL {file}: {e}", file=sys.stderr)
        sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
