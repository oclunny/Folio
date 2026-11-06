"""A fit-to-panel image preview independent of source image dimensions."""
from pathlib import Path
from collections import OrderedDict
from PySide6.QtCore import Qt, QRectF, QUrl, QObject, Signal, QRunnable, QThreadPool
from PySide6.QtGui import QImageReader, QPixmap, QPainter, QPainterPath, QDesktopServices
from PySide6.QtWidgets import QWidget, QFrame, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy


def decode_image(path, maximum=2048):
    reader = QImageReader(str(path))
    reader.setAutoTransform(True)
    original = reader.size()
    if max(original.width(), original.height()) > maximum:
        reader.setScaledSize(original.scaled(maximum, maximum, Qt.KeepAspectRatio))
    image = reader.read()
    if image.isNull():
        raise ValueError('Unable to preview this image: ' + reader.errorString())
    return image, original


class ImageSignals(QObject):
    finished = Signal(int, object)


class ImageJob(QRunnable):
    def __init__(self, generation, path):
        super().__init__()
        self.generation, self.path = generation, path
        self.signals = ImageSignals()

    def run(self):
        try:
            result = decode_image(self.path)
        except (OSError, ValueError) as error:
            result = str(error)
        self.signals.finished.emit(self.generation, result)


class ImageCanvas(QWidget):
    def __init__(self):
        super().__init__()
        self.pixmap = QPixmap()
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def image_rect(self):
        available = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        if self.pixmap.isNull() or available.width() <= 0 or available.height() <= 0:
            return QRectF()
        scale = min(1.0, available.width()/self.pixmap.width(), available.height()/self.pixmap.height())
        width, height = self.pixmap.width()*scale, self.pixmap.height()*scale
        return QRectF(available.center().x()-width/2, available.center().y()-height/2, width, height)

    def paintEvent(self, event):
        target = self.image_rect()
        if target.isEmpty():
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        clip = QPainterPath()
        clip.addRoundedRect(target, 8, 8)
        painter.setClipPath(clip)
        painter.drawPixmap(target, self.pixmap, QRectF(self.pixmap.rect()))
        painter.end()


class ImagePreview(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName('imagePanel')
        self.path = None
        self.generation = 0
        self.pending = None
        self.job = None
        self.cache = OrderedDict()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(16, 16, 16, 14)
        layout.setSpacing(12)
        self.canvas = ImageCanvas()
        layout.addWidget(self.canvas, 1)
        footer = QHBoxLayout()
        self.metadata = QLabel()
        self.metadata.setObjectName('muted')
        footer.addWidget(self.metadata, 1)
        self.open_button = QPushButton('Open original ↗')
        self.open_button.clicked.connect(self.open_original)
        footer.addWidget(self.open_button)
        layout.addLayout(footer)

    def load(self, path):
        self.clear()
        image, original = decode_image(path, 4096)
        self.display(path, image, original)

    def display(self, path, image, original):
        self.open_button.setEnabled(True)
        self.path = Path(path)
        self.canvas.pixmap = QPixmap.fromImage(image)
        self.metadata.setText(f'{original.width():,} × {original.height():,} px  ·  Fit to view')
        self.canvas.update()

    def request(self, path):
        """Follow keyboard selection without blocking it on image decoding."""
        self.generation += 1
        path = Path(path)
        try:
            stat = path.stat()
            key = (str(path), stat.st_mtime_ns, stat.st_size)
        except OSError as error:
            self.clear()
            self.metadata.setText(str(error))
            return
        self.pending = (self.generation, path, key)
        if key in self.cache:
            image, original = self.cache.pop(key)
            self.cache[key] = image, original
            self.pending = None
            self.display(path, image, original)
        else:
            self.path = None
            self.open_button.setEnabled(False)
            self.metadata.setText('Loading selected image…')
            self.start_pending()

    def start_pending(self):
        if self.job is not None or self.pending is None:
            return
        generation, path, key = self.pending
        self.pending = None
        self.job = ImageJob(generation, path)
        self.job.signals.finished.connect(self.image_finished)
        self.job_path, self.job_key = path, key
        QThreadPool.globalInstance().start(self.job)

    def image_finished(self, generation, result):
        path, key = self.job_path, self.job_key
        self.job = None
        if not isinstance(result, str):
            self.cache[key] = result
            # At most four 2048px previews (~64 MiB of decoded pixels).
            while len(self.cache) > 4:
                self.cache.popitem(last=False)
        if generation == self.generation:
            if isinstance(result, str):
                self.canvas.pixmap = QPixmap()
                self.canvas.update()
                self.metadata.setText(result)
            else:
                self.display(path, *result)
        self.start_pending()

    def clear(self):
        self.generation += 1
        self.pending = None
        self.open_button.setEnabled(False)
        self.path = None
        self.canvas.pixmap = QPixmap()
        self.metadata.clear()
        self.canvas.update()

    def open_original(self):
        if self.path:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.path)))
