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
        self.zoom = None
        self.original_width = 0
        self.offset = None
        self.drag_position = None
        self.setMinimumSize(0, 0)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)

    def image_rect(self):
        available = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        if self.pixmap.isNull() or available.width() <= 0 or available.height() <= 0:
            return QRectF()
        scale = min(1.0, available.width()/self.pixmap.width(), available.height()/self.pixmap.height()) if self.zoom is None else self.zoom * self.original_width/self.pixmap.width()
        width, height = self.pixmap.width()*scale, self.pixmap.height()*scale
        from PySide6.QtCore import QPointF
        offset = self.offset or QPointF()
        x = max(-max(0, (width-available.width())/2), min(max(0, (width-available.width())/2), offset.x()))
        y = max(-max(0, (height-available.height())/2), min(max(0, (height-available.height())/2), offset.y()))
        self.offset = QPointF(x, y)
        return QRectF(available.center().x()-width/2+x, available.center().y()-height/2+y, width, height)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.zoom is not None:
            self.drag_position = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self.drag_position is not None:
            from PySide6.QtCore import QPointF
            self.offset = (self.offset or QPointF()) + event.position()-self.drag_position
            self.drag_position = event.position()
            self.update()

    def mouseReleaseEvent(self, event):
        self.drag_position = None
        self.setCursor(Qt.OpenHandCursor if self.zoom is not None else Qt.ArrowCursor)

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
        zoom_row = QHBoxLayout()
        self.zoom_label = QLabel('Fit')
        for label, callback in [('−', lambda: self.change_zoom(.8)), ('+', lambda: self.change_zoom(1.25)), ('Fit', lambda: self.set_zoom(None)), ('100%', lambda: self.set_zoom(1.0))]:
            button = QPushButton(label)
            button.setToolTip('Image zoom '+label)
            button.clicked.connect(callback)
            zoom_row.addWidget(button)
        zoom_row.addStretch()
        zoom_row.addWidget(self.zoom_label)
        layout.addLayout(zoom_row)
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

    def set_zoom(self, value):
        self.canvas.zoom = None if value is None else max(.05, min(8.0, value))
        self.canvas.offset = None
        self.canvas.setCursor(Qt.ArrowCursor if value is None else Qt.OpenHandCursor)
        zoom_text = 'Fit' if value is None else f'{self.canvas.zoom:.0%}'
        self.zoom_label.setText(zoom_text)
        if self.path is not None:
            status = 'Fit to view' if value is None else zoom_text
            self.metadata.setText(f'{self.original_size.width():,} × {self.original_size.height():,} px  ·  {status}')
        self.canvas.update()

    def change_zoom(self, factor):
        value = self.canvas.zoom
        if value is None:
            target = self.canvas.image_rect()
            value = target.width()/max(1, self.canvas.original_width)
        self.set_zoom(value*factor)

    def load(self, path, view=None):
        self.clear()
        image, original = decode_image(path, 4096)
        self.display(path, image, original, view)

    def display(self, path, image, original, view=None):
        self.open_button.setEnabled(True)
        self.path = Path(path)
        self.original_size = original
        self.canvas.pixmap = QPixmap.fromImage(image)
        self.canvas.original_width = original.width()
        zoom, offset = view or (None, None)
        self.set_zoom(zoom)
        self.canvas.offset = offset
        self.canvas.update()

    def request(self, path, view=None):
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
        self.pending = (self.generation, path, key, view)
        if key in self.cache:
            image, original = self.cache.pop(key)
            self.cache[key] = image, original
            self.pending = None
            self.display(path, image, original, view)
        else:
            self.path = None
            self.open_button.setEnabled(False)
            self.metadata.setText('Loading selected image…')
            self.start_pending()

    def start_pending(self):
        if self.job is not None or self.pending is None:
            return
        generation, path, key, view = self.pending
        self.pending = None
        self.job = ImageJob(generation, path)
        self.job.signals.finished.connect(self.image_finished)
        self.job_path, self.job_key, self.job_view = path, key, view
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
                self.display(path, *result, self.job_view)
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
