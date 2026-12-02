<p align="center"><img src="docs/banner.png" alt="anyconvert: drop a file, pick a format, done"></p>

# anyconvert

A floating desktop widget (Windows) that converts files on your own computer.
Drag a file onto the bubble, release it on a format, and the result is saved
next to the original. Nothing is uploaded anywhere.

**Download:** see the Releases page for `anyconvert-setup.exe`.

Converts files on your own computer, from the command line or a browser page.

## Windows desktop app
See [WINDOWS.md](WINDOWS.md) to build the installer.

## Install from source
Needs Python 3.11+. In this folder:

    python -m venv .venv
    source .venv/bin/activate        # Windows: .venv\Scripts\activate
    pip install .

Install the engines you need (formats whose engine is missing are hidden):

| Engine | Used for | macOS (Homebrew) | Ubuntu/Debian |
|---|---|---|---|
| FFmpeg | audio, video | brew install ffmpeg | sudo apt install ffmpeg |
| LibreOffice | office files | brew install --cask libreoffice | sudo apt install libreoffice |
| Pandoc | markdown, HTML, EPUB | brew install pandoc | sudo apt install pandoc |
| Poppler | reading PDFs | brew install poppler | sudo apt install poppler-utils |

On Windows, install each one and make sure `ffmpeg`, `soffice`, `pandoc`,
`pdftotext` and `pdftoppm` are on PATH.

## Use

    anyconvert convert photo.png --to webp
    anyconvert convert *.docx --to pdf --out converted/
    anyconvert formats docx
    anyconvert serve                 # then open http://127.0.0.1:8765

In the browser, drag a file in: a wheel of target formats opens. Release on a
slice to convert and download. If the browser cannot tell the file type while
dragging, release anywhere and then click a slice. AVIF needs Pillow 11.3+.

## Limits
- On some Linux Pandoc builds, images are replaced by their alt text when writing DOCX/ODT/EPUB.
- PDF to editable formats goes through plain text, so layout is lost. No OCR.
- Spreadsheet to CSV/JSON takes the first sheet only; xlsx gives saved formula values.
- Archive repacking keeps regular files only (no links, empty folders or permissions).
- No HEIC, SVG, RAW, 7z, RAR, CAD or 3D formats yet.
- The web page is for one person on one machine. Do NOT expose it to the internet:
  it has no login, rate limits or sandboxing. LibreOffice in particular may follow
  external links inside a document, so be careful with untrusted files.

## Add a format
In `anyconvert/converters.py`, write `f(src, dst)` and call
`register([sources], [targets], f)`. Routing picks up multi-step chains itself.
