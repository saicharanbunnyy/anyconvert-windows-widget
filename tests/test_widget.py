import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import QMimeData, QPoint, Qt, QUrl  # noqa: E402
from PySide6.QtGui import QDragEnterEvent, QDropEvent  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from anyconvert.desktop import WHEEL, Widget  # noqa: E402


def test_drop_on_slice_saves_next_to_original(tmp_path):
    app = QApplication.instance() or QApplication([])
    src = tmp_path / "data.csv"
    src.write_text("a,b\n1,2\n")
    (tmp_path / "data.json").write_text("keep me")
    w = Widget()
    w.show()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(src))])
    args = (Qt.CopyAction | Qt.MoveAction, mime, Qt.LeftButton, Qt.NoModifier)
    app.sendEvent(w, QDragEnterEvent(QPoint(38, 38), *args))
    assert w.open and "json" in w.formats

    import math
    angle = math.radians(w.formats.index("json") * 360 / len(w.formats))
    point = QPoint(round(WHEEL / 2 + 116 * math.sin(angle)), round(WHEEL / 2 - 116 * math.cos(angle)))
    results = []
    w.finished.connect(lambda m, f: results.append(m))
    app.sendEvent(w, QDropEvent(point.toPointF(), *args))
    for _ in range(500):
        app.processEvents()
        if results:
            break
        __import__("time").sleep(0.01)
    assert results and results[0].startswith("Saved")
    assert (tmp_path / "data (1).json").exists()
    assert (tmp_path / "data.json").read_text() == "keep me"
    assert not w.open and not w.busy
