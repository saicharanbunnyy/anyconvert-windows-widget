"""All converters. To add a format, write f(src, dst) and call register()."""
import csv
import json
import shutil
import subprocess
import tarfile
import tempfile
import tomllib
import zipfile
from pathlib import Path

from PIL import features

from .core import LOSSY, ConversionError, detect, register
from .engines import find

MAX_UNPACKED = 2 * 1024**3
MAX_MEMBERS = 10_000


def run(args):
    args = [find(args[0]) or args[0], *args[1:]]
    p = subprocess.run(args, capture_output=True, timeout=900, stdin=subprocess.DEVNULL,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if p.returncode:
        lines = p.stderr.decode(errors="replace").strip().splitlines()
        raise ConversionError(f"{Path(args[0]).name}: " + " | ".join(lines[-3:]))


# ---------- images (Pillow) ----------
def image(src, dst):
    from PIL import Image, ImageOps, ImageSequence
    kind = detect(dst)
    with Image.open(src) as im:
        frames = getattr(im, "n_frames", 1)
        if frames > 1 and kind in ("gif", "webp", "tiff", "pdf"):
            seq = [f.convert("RGB" if kind == "pdf" else "RGBA")
                   for f in ImageSequence.Iterator(im)]
            extra = {}
            if kind in ("gif", "webp"):
                extra = {"duration": im.info.get("duration", 100),
                         "loop": im.info.get("loop", 0)}
            seq[0].save(dst, save_all=True, append_images=seq[1:], **extra)
            return
        out = ImageOps.exif_transpose(im)
        if kind in ("jpg", "pdf", "bmp"):  # no alpha: flatten onto white
            rgba = out.convert("RGBA")
            out = Image.new("RGB", rgba.size, "white")
            out.paste(rgba, mask=rgba.getchannel("A"))
        elif out.mode not in ("RGB", "RGBA", "L"):
            out = out.convert("RGBA")
        out.save(dst)


IMAGES = ["png", "jpg", "webp", "gif", "bmp", "tiff"]
if features.check("avif"):
    IMAGES.append("avif")
register(IMAGES, IMAGES + ["ico", "pdf"], image)


# ---------- audio / video (ffmpeg) ----------
def media(src, dst):
    # protocol whitelist stops crafted files from making ffmpeg open URLs
    args = ["ffmpeg", "-nostdin", "-v", "error", "-y",
            "-protocol_whitelist", "file,pipe", "-i", str(src)]
    kind = detect(dst)
    if kind == "gif":
        args += ["-vf", "fps=12,scale='min(640,iw)':-2:flags=lanczos"]
    elif kind in ("mp4", "mov", "mkv"):
        args += ["-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-pix_fmt", "yuv420p"]
    elif kind in AUDIO:
        args += ["-vn"]
    run(args + [str(dst)])


AUDIO = ["mp3", "wav", "flac", "ogg", "m4a", "aac", "opus"]
VIDEO = ["mp4", "mov", "mkv", "webm", "avi"]
register(AUDIO, AUDIO, media, tool="ffmpeg")
register(VIDEO, VIDEO + ["gif"], media, tool="ffmpeg")
register(VIDEO, AUDIO, media, tool="ffmpeg")
register(["gif"], ["mp4", "webm"], media, tool="ffmpeg")


# ---------- office documents (LibreOffice) ----------
def office(src, dst):
    kind = detect(dst)
    with tempfile.TemporaryDirectory() as tmp:
        profile = Path(tmp, "profile").as_uri()  # allows parallel runs
        args = ["soffice", f"-env:UserInstallation={profile}", "--headless"]
        if detect(src) == "pdf":
            args.append("--infilter=writer_pdf_import")
        run(args + ["--convert-to", kind, "--outdir", tmp, str(src)])
        made = Path(tmp, f"{src.stem}.{kind}")
        if not made.exists():
            raise ConversionError("LibreOffice could not convert this file")
        shutil.move(made, dst)


register(["docx", "doc", "odt", "rtf"], ["pdf", "docx", "odt", "rtf", "txt"], office, 2, "soffice")
register(["xlsx", "xls", "ods"], ["pdf", "xlsx", "ods"], office, 2, "soffice")
register(["xls", "ods"], ["csv"], office, 3, "soffice")  # first sheet only
register(["pptx", "ppt", "odp"], ["pdf", "pptx", "odp"], office, 2, "soffice")


# ---------- markup (pandoc) ----------
def pandoc(src, dst):
    names = {"md": "markdown", "txt": "plain", "tex": "latex"}
    source, target = detect(src), detect(dst)
    source, target = names.get(source, source), names.get(target, target)
    try:
        run(["pandoc", "--sandbox", "-s", "-f", source, "-t", target, str(src), "-o", str(dst)])
    except ConversionError as e:
        if "Could not find data file" not in str(e):
            raise
        # Some distro builds cannot write docx/odt/epub in sandbox mode. Read the
        # untrusted input sandboxed, then write from a tree with no file references.
        tree = dst.with_suffix(".ast.json")
        run(["pandoc", "--sandbox", "-f", source, "-t", "json", str(src), "-o", str(tree)])
        doc = json.loads(tree.read_text("utf-8"))
        doc["meta"] = {k: v for k, v in doc["meta"].items() if k in ("title", "author", "date")}
        tree.write_text(json.dumps(strip_refs(doc)), "utf-8")
        run(["pandoc", "-s", "-f", "json", "-t", target, str(tree), "-o", str(dst)])


def strip_refs(node):
    """Replace images with their alt text and drop raw markup."""
    if isinstance(node, list):
        out = []
        for item in node:
            kind = item.get("t") if isinstance(item, dict) else None
            if kind == "Image":
                out.extend(strip_refs(item["c"][1]))
            elif kind not in ("RawInline", "RawBlock"):
                out.append(strip_refs(item))
        return out
    if isinstance(node, dict):
        return {k: strip_refs(v) for k, v in node.items()}
    return node


register(["md", "html", "rst", "tex", "docx", "odt", "epub"],
         ["md", "html", "rst", "tex", "docx", "odt", "epub"], pandoc, 3, "pandoc")
register(["md", "html", "rst", "tex", "epub"], ["txt"], pandoc, LOSSY, "pandoc")


def text_to_md(src, dst):
    text = src.read_text(encoding="utf-8-sig", errors="replace")
    escaped = "".join("\\" + c if c in "\\`*_{}[]()<>#+-.!|~^$" else c for c in text)
    dst.write_text("\n".join(l + "\\" if l.strip() else "" for l in escaped.splitlines()),
                   encoding="utf-8")


register(["txt"], ["md"], text_to_md, 3)


# ---------- PDF (poppler) ----------
def pdf_text(src, dst):
    run(["pdftotext", "-layout", str(src), str(dst)])


def pdf_images(src, dst):
    kind = detect(dst)
    flag = {"png": "-png", "jpg": "-jpeg"}[kind]
    with tempfile.TemporaryDirectory() as tmp:
        run(["pdftoppm", flag, "-r", "150", str(src), str(Path(tmp, "page"))])
        pages = sorted(Path(tmp).iterdir())
        if len(pages) == 1:
            dst.write_bytes(pages[0].read_bytes())
        else:
            with zipfile.ZipFile(str(dst) + ".zip", "w") as z:
                for p in pages:
                    z.write(p, p.name)


register(["pdf"], ["txt"], pdf_text, LOSSY, "pdftotext")
register(["pdf"], ["png", "jpg"], pdf_images, 4, "pdftoppm")


# ---------- structured data ----------
def load(src):
    kind = detect(src)
    if kind == "xlsx":
        import openpyxl
        wb = openpyxl.load_workbook(src, read_only=True, data_only=True)
        rows = wb.worksheets[0].iter_rows(values_only=True)
        head = [str(h) if h is not None else f"column{i+1}"
                for i, h in enumerate(next(rows, []))]
        if len(set(head)) != len(head):
            raise ConversionError("Duplicate column names in header row")
        return [dict(zip(head, r)) for r in rows]
    text = src.read_text(encoding="utf-8-sig")
    if kind == "json":
        return json.loads(text)
    if kind == "jsonl":
        return [json.loads(l) for l in text.splitlines() if l.strip()]
    if kind == "yaml":
        import yaml
        return yaml.safe_load(text)
    if kind == "toml":
        return tomllib.loads(text)
    delim = "\t" if kind == "tsv" else ","
    reader = csv.DictReader(text.splitlines(keepends=True), delimiter=delim)
    if reader.fieldnames and len(set(reader.fieldnames)) != len(reader.fieldnames):
        raise ConversionError("Duplicate column names in header row")
    return list(reader)


def table(data):
    rows = data if isinstance(data, list) else [data]
    if not all(isinstance(r, dict) for r in rows):
        raise ConversionError("Table output needs a list of objects (records)")
    head = list(dict.fromkeys(k for r in rows for k in r))
    cell = lambda v: json.dumps(v, default=str) if isinstance(v, (dict, list)) else v
    return head, [[cell(r.get(k)) for k in head] for r in rows]


def data(src, dst):
    value, kind = load(src), detect(dst)
    if kind == "json":
        dst.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str), "utf-8")
    elif kind == "jsonl":
        items = value if isinstance(value, list) else [value]
        dst.write_text("".join(json.dumps(v, ensure_ascii=False, default=str) + "\n"
                               for v in items), "utf-8")
    elif kind == "yaml":
        import yaml
        dst.write_text(yaml.safe_dump(value, sort_keys=False, allow_unicode=True), "utf-8")
    elif kind == "xlsx":
        import openpyxl
        head, rows = table(value)
        wb = openpyxl.Workbook()
        for row in [head] + rows:
            wb.active.append(row)
            for c in wb.active[wb.active.max_row]:
                if c.data_type == "f":  # keep text such as "=1+1" as text
                    c.data_type = "s"
        wb.save(dst)
    else:
        head, rows = table(value)
        with open(dst, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f, delimiter="\t" if kind == "tsv" else ",")
            w.writerows([head] + rows)


DATA = ["json", "jsonl", "yaml", "csv", "tsv", "xlsx"]
register(DATA + ["toml"], DATA, data)


# ---------- archives ----------
def archive(src, dst):
    """Repack in memory/temp only; member paths are never extracted to disk."""
    modes = {"tar": "w", "tar.gz": "w:gz"}
    zin = zipfile.ZipFile(src) if detect(src) == "zip" else None
    tin = None if zin else tarfile.open(src)
    members = ([m for m in zin.infolist() if not m.is_dir()] if zin
               else [m for m in tin.getmembers() if m.isfile()])
    size = lambda m: m.file_size if zin else m.size
    if len(members) > MAX_MEMBERS or sum(map(size, members)) > MAX_UNPACKED:
        raise ConversionError("Archive is too large to repack safely")
    zout = zipfile.ZipFile(dst, "w", zipfile.ZIP_DEFLATED) if detect(dst) == "zip" else None
    tout = None if zout else tarfile.open(dst, modes[detect(dst)])
    try:
        for m in members:
            name = (m.filename if zin else m.name).replace("\\", "/")
            if name.startswith("/") or ".." in name.split("/"):
                raise ConversionError(f"Unsafe path in archive: {name}")
            with (zin.open(m) if zin else tin.extractfile(m)) as f:
                if zout:
                    with zout.open(name, "w", force_zip64=True) as out:
                        while chunk := f.read(1 << 20):
                            out.write(chunk)
                else:
                    info = tarfile.TarInfo(name)
                    info.size = size(m)
                    tout.addfile(info, f)
    finally:
        for h in (zin, tin, zout, tout):
            if h:
                h.close()


ARCHIVES = ["zip", "tar", "tar.gz"]
register(ARCHIVES, ARCHIVES, archive)
