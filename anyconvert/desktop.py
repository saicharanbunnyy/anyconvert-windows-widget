"""Floating desktop widget: a small bubble that opens into a format wheel.

Drag a file onto the bubble, release on a slice, and the result is saved next
to the original. Native Qt window; no browser or local server involved.
"""
import math
import sys
import tempfile
import threading
from pathlib import Path

from PySide6.QtCore import QLockFile, QPoint, QPointF, QRectF, QSettings, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import (QColor, QCursor, QDesktopServices, QFont, QIcon, QPainter,
                           QPainterPath, QPen, QPixmap, QRegion)
from PySide6.QtWidgets import QApplication, QFileDialog, QMenu, QSystemTrayIcon, QWidget

from .core import ConversionError, convert, detect, targets

BUBBLE, WHEEL = 76, 340  # window sizes in pixels
INNER, OUTER = 66, 166
DARK, SLICE = QColor("#10201f"), QColor("#1c3533")
LINE, HOT = QColor("#35605a"), QColor("#ffb44c")
INK, DIM = QColor("#eef6f3"), QColor("#9db5af")
RUN_KEY = r"HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Run"


def common_targets(paths):
    lists = [targets(detect(p)) for p in paths]
    return [t for t in lists[0] if all(t in other for other in lists)] if lists else []


def free_name(source: Path, ext: str) -> Path:
    """Output path next to the source that never overwrites an existing file."""
    stem = source.name[:-7] if source.name.lower().endswith(".tar.gz") else source.stem
    n = 0
    while True:
        dest = source.with_name(f"{stem}{f' ({n})' if n else ''}.{ext}")
        if not dest.exists() and not Path(f"{dest}.zip").exists():
            return dest
        n += 1


def icon():
    pm = QPixmap(64, 64)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(DARK)
    p.setPen(QPen(HOT, 7))
    p.drawEllipse(6, 6, 52, 52)
    p.end()
    return QIcon(pm)


class Widget(QWidget):
    finished = Signal(str, str)  # message, folder of the last result

    def __init__(self):
        super().__init__(None, Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAcceptDrops(True)
        self.setMouseTracking(True)
        self.setWindowTitle("anyconvert")
        self.files, self.formats, self.hot = [], [], -1
        self.open, self.busy, self.status, self.folder = False, False, "", ""
        self.press = None
        self.closer = QTimer(self, singleShot=True, interval=700, timeout=self.collapse)
        self.finished.connect(self.done)
        screen = QApplication.primaryScreen().availableGeometry()
        self.center = QSettings("anyconvert", "widget").value(
            "center", screen.bottomRight() - QPoint(WHEEL // 2, WHEEL // 2))
        self.place(BUBBLE)

    # ---------- window ----------
    def place(self, size):
        screen = (QApplication.screenAt(self.center) or QApplication.primaryScreen()).availableGeometry()
        half = WHEEL // 2  # keep room for the open wheel, so it never goes off screen
        x = max(screen.left() + half, min(self.center.x(), screen.right() - half))
        y = max(screen.top() + half, min(self.center.y(), screen.bottom() - half))
        self.center = QPoint(x, y)
        # Never resize: Windows cancels a drag if the target window changes size
        # mid-drag. Only the visible/clickable shape (the mask) changes.
        self.setFixedSize(WHEEL, WHEEL)
        self.move(x - half, y - half)
        r = size // 2 + (4 if size == WHEEL else 0)
        self.setMask(QRegion(half - r, half - r, 2 * r, 2 * r, QRegion.Ellipse))
        self.update()

    def expand(self, paths):
        self.closer.stop()
        self.files, self.formats, self.hot = paths, common_targets(paths), -1
        self.open = True
        self.place(WHEEL)

    def collapse(self):
        self.open, self.hot, self.files, self.formats = False, -1, [], []
        self.place(BUBBLE)

    # ---------- drawing ----------
    def paintEvent(self, _):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QPointF(self.width() / 2, self.height() / 2)
        if not self.open:
            p.setBrush(DARK)
            p.setPen(QPen(HOT if self.busy or self.status else LINE, 4))
            p.drawEllipse(c, 34, 34)
            self.text(p, c, "…" if self.busy else self.status or "⇄", 18, INK)
            return
        # almost invisible backing disc: gaps between slices still receive the drag
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(16, 32, 31, 40))
        p.drawEllipse(c, OUTER + 3, OUTER + 3)
        step = 360 / max(len(self.formats), 1)
        outer = QRectF(c.x() - OUTER, c.y() - OUTER, OUTER * 2, OUTER * 2)
        inner = QRectF(c.x() - INNER, c.y() - INNER, INNER * 2, INNER * 2)
        for i, name in enumerate(self.formats):
            start = 90 + step / 2 - i * step  # Qt angles run counter-clockwise
            path = QPainterPath()
            path.arcMoveTo(outer, start)
            path.arcTo(outer, start, -step)
            path.arcTo(inner, start - step, step)
            path.closeSubpath()
            p.setPen(QPen(LINE, 1.5))
            p.setBrush(HOT if i == self.hot else SLICE)
            p.drawPath(path)
            a = math.radians(i * step)
            mid = (INNER + OUTER) / 2
            self.text(p, c + QPointF(mid * math.sin(a), -mid * math.cos(a)), name.upper(),
                      10 if len(self.formats) > 12 else 11, DARK if i == self.hot else INK)
        p.setPen(QPen(LINE, 1.5))
        p.setBrush(DARK)
        p.drawEllipse(c, INNER - 5, INNER - 5)
        if not self.formats:
            title = "Not supported"
        elif len(self.files) > 1:
            title = f"{len(self.files)} files"
        else:
            title = f"1 {detect(self.files[0]).upper()}"
        self.text(p, c - QPointF(0, 8), title, 12, INK)
        self.text(p, c + QPointF(0, 14), "Esc to close", 8, DIM)

    @staticmethod
    def text(p, point, value, size, color):
        font = QFont("Segoe UI")
        font.setPointSizeF(size)
        font.setBold(size > 9)
        p.setFont(font)
        p.setPen(color)
        p.drawText(QRectF(point.x() - 60, point.y() - 14, 120, 28), Qt.AlignCenter, value)

    def slice_at(self, pos) -> int:
        dx, dy = pos.x() - self.width() / 2, pos.y() - self.height() / 2
        if not self.open or not self.formats or not INNER <= math.hypot(dx, dy) <= OUTER:
            return -1
        step = 360 / len(self.formats)
        return int((math.degrees(math.atan2(dx, -dy)) + step / 2) % 360 // step)

    def hover(self, pos):
        index = self.slice_at(pos)
        if index != self.hot:
            self.hot = index
            self.update()

    # ---------- drag and drop ----------
    @staticmethod
    def dropped(event):
        paths = [Path(u.toLocalFile()) for u in event.mimeData().urls() if u.isLocalFile()]
        return [p for p in paths if p.is_file()]

    def dragEnterEvent(self, e):
        paths = self.dropped(e)
        if paths and not self.busy:
            e.setDropAction(Qt.CopyAction)  # never let Explorer move the original
            e.accept()
            self.expand(paths)

    def dragMoveEvent(self, e):
        self.closer.stop()
        e.setDropAction(Qt.CopyAction)
        e.accept()
        self.hover(e.position())

    def dragLeaveEvent(self, _):
        self.hot = -1
        self.update()
        self.closer.start()

    def dropEvent(self, e):
        paths = self.dropped(e)
        if not paths:
            return
        e.setDropAction(Qt.CopyAction)
        e.accept()
        index = self.slice_at(e.position())
        if index >= 0:
            self.start(paths, self.formats[index])
        else:  # released in the middle: keep the wheel open for a click
            self.expand(paths)

    # ---------- mouse and keyboard ----------
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.press = (e.globalPosition().toPoint(), self.center, False)

    def mouseMoveEvent(self, e):
        if self.press and not self.open:
            start, center, moved = self.press
            delta = e.globalPosition().toPoint() - start
            if moved or delta.manhattanLength() > 6:
                self.press = (start, center, True)
                self.center = center + delta
                self.place(BUBBLE)
        else:
            self.hover(e.position())

    def mouseReleaseEvent(self, e):
        if e.button() != Qt.LeftButton or not self.press:
            return
        moved, self.press = self.press[2], None
        if moved:
            QSettings("anyconvert", "widget").setValue("center", self.center)
        elif self.open:
            index = self.slice_at(e.position())
            if index >= 0:
                self.start(self.files, self.formats[index])
            else:
                self.collapse()
        elif not self.busy:
            self.choose()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.collapse()

    def choose(self):
        names, _ = QFileDialog.getOpenFileNames(self, "Choose files to convert")
        if names:
            self.expand([Path(n) for n in names])
            self.activateWindow()

    def contextMenuEvent(self, _):
        self.menu().exec(QCursor.pos())

    def menu(self):
        menu = QMenu(self)
        menu.addAction("Choose files…", self.choose)
        if self.folder:
            menu.addAction("Open output folder",
                           lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.folder)))
        menu.addAction("Show widget", lambda: (self.show(), self.raise_()))
        menu.addAction("Hide widget", self.hide)
        if sys.platform == "win32" and getattr(sys, "frozen", False):
            run = QSettings(RUN_KEY, QSettings.NativeFormat)
            action = menu.addAction("Start with Windows")
            action.setCheckable(True)
            action.setChecked(run.contains("anyconvert"))
            action.toggled.connect(lambda on: run.setValue("anyconvert", f'"{sys.executable}"')
                                   if on else run.remove("anyconvert"))
        menu.addSeparator()
        menu.addAction("Quit", QApplication.quit)
        return menu

    # ---------- converting ----------
    def start(self, paths, ext):
        self.collapse()
        self.busy, self.status = True, ""
        self.update()

        def work():  # off the UI thread so the widget stays responsive
            ok, errors, folder = 0, [], ""
            for path in paths:
                try:
                    made = convert(path, free_name(path, ext))
                    ok, folder = ok + 1, str(made.parent)
                except Exception as e:  # always report back, or the widget stays busy
                    errors.append(f"{path.name}: {e}")
            message = "\n".join(errors) if errors else f"Saved {ok} file(s) next to the original."
            self.finished.emit(("Failed\n" if errors else "") + message, folder)

        threading.Thread(target=work, daemon=True).start()

    def done(self, message, folder):
        failed = message.startswith("Failed")
        self.busy, self.status = False, "!" if failed else "✓"
        self.folder = folder or self.folder
        self.setToolTip(message)
        self.update()
        if getattr(self, "tray", None):
            self.tray.showMessage("anyconvert", message[:250])
        QTimer.singleShot(4000, self.clear_status)

    def clear_status(self):
        self.status = ""
        self.update()


def smoke_test():
    """Used by the build to prove the packaged app can start and convert."""
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp, "a.csv")
        src.write_text("a,b\n1,2\n")
        for ext in ("xlsx", "yaml"):
            convert(src, Path(tmp, f"a.{ext}"))
    Widget().grab()


def main():
    app = QApplication(sys.argv)
    if "--smoke-test" in sys.argv:
        return smoke_test()
    lock = QLockFile(str(Path(tempfile.gettempdir(), "anyconvert-widget.lock")))
    if not lock.tryLock(100):
        return  # already running
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icon())
    widget = Widget()
    widget.tray = QSystemTrayIcon(icon(), app)
    widget.tray.setToolTip("anyconvert")
    tray_menu = widget.menu()

    def refresh():
        nonlocal tray_menu
        tray_menu = widget.menu()
        widget.tray.setContextMenu(tray_menu)

    widget.tray.setContextMenu(tray_menu)
    widget.finished.connect(refresh)
    widget.tray.activated.connect(
        lambda reason: widget.show() if reason == QSystemTrayIcon.Trigger else None)
    widget.tray.show()
    widget.show()
    app.exec()


if __name__ == "__main__":
    main()
