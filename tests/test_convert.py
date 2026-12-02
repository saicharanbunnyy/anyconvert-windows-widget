import json
import shutil
import subprocess
import zipfile

import pytest
from PIL import Image

from anyconvert import ConversionError, convert

need = lambda tool: pytest.mark.skipif(not shutil.which(tool), reason=f"{tool} missing")


def test_data_round_trip(tmp_path):
    a = tmp_path / "a.csv"
    a.write_text('name,note\nAsha,"=1+1"\nRavi,"x, y"\n', "utf-8")
    x = convert(a, tmp_path / "a.xlsx")
    j = convert(x, tmp_path / "a.json")
    assert json.loads(j.read_text()) == [{"name": "Asha", "note": "=1+1"},
                                         {"name": "Ravi", "note": "x, y"}]


def test_transparent_png_to_jpg_is_white(tmp_path):
    Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(tmp_path / "a.png")
    out = convert(tmp_path / "a.png", tmp_path / "a.jpg")
    assert min(Image.open(out).getpixel((0, 0))) > 250


def test_unsafe_archive_rejected(tmp_path):
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        z.writestr("../evil.txt", "x")
    with pytest.raises(ConversionError):
        convert(tmp_path / "a.zip", tmp_path / "a.tar")


def test_unknown_route(tmp_path):
    (tmp_path / "a.xyz").write_text("x")
    with pytest.raises(ConversionError):
        convert(tmp_path / "a.xyz", tmp_path / "a.pdf")


@need("soffice")
@need("pandoc")
@need("pdftoppm")
def test_markdown_chain(tmp_path):
    (tmp_path / "a.md").write_text("# Title\n\nHello world\n")
    pdf = convert(tmp_path / "a.md", tmp_path / "a.pdf")
    assert pdf.read_bytes().startswith(b"%PDF")
    assert "Hello world" in convert(pdf, tmp_path / "a.txt").read_text()
    assert Image.open(convert(pdf, tmp_path / "a.png")).width > 100


@need("ffmpeg")
def test_video_to_audio_and_gif(tmp_path):
    v = tmp_path / "v.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=d=1:s=64x64",
                    "-f", "lavfi", "-i", "sine=d=1", "-shortest", str(v)], check=True)
    for ext in ("mp3", "gif", "webm"):
        assert convert(v, tmp_path / f"v.{ext}").stat().st_size > 0


def test_no_nonsense_routes():
    from anyconvert import targets
    assert not {"mp3", "mp4", "txt", "md"} & set(targets("png"))
