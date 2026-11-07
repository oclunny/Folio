"""Local video playback with a position that can be restored per tab."""
from PySide6.QtCore import Qt, QRectF, QSignalBlocker, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QKeySequence, QPainter, QPainterPath, QPalette, QShortcut
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer, QVideoFrame, QVideoSink
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from .watch import signature


def timestamp(milliseconds):
    minutes, seconds = divmod(milliseconds // 1000, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}:{minutes:02}:{seconds:02}' if hours else f'{minutes}:{seconds:02}'


class VideoCanvas(QWidget):
    toggle_requested = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName('videoCanvas')
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAccessibleName('Video preview')
        self.setToolTip('Click or press Space to play or pause')
        self.setMouseTracking(True)
        self.pointer = None
        self.pressed_frame = False
        self.playing = False
        self.can_toggle = False
        self.frame = QVideoFrame()
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self.set_frame)

    def set_frame(self, frame):
        # The sink can emit an empty frame at the end of playback. Keep the
        # last picture until Folio unloads the clip.
        if not frame.isValid():
            return
        geometry_changed = not self.frame.isValid() or frame.size() != self.frame.size()
        self.frame = frame
        if geometry_changed:
            self.update_hover()
        else:
            self.update()

    def clear_frame(self):
        self.frame = QVideoFrame()
        self.pressed_frame = False
        self.update_hover()

    def set_playback_state(self, playing, can_toggle):
        self.playing = playing
        self.can_toggle = can_toggle
        self.update_hover()

    def is_over_frame(self, position):
        return self.can_toggle and position is not None and self.frame_rect().contains(position)

    def update_hover(self):
        cursor = Qt.PointingHandCursor if self.is_over_frame(self.pointer) else Qt.ArrowCursor
        self.setCursor(cursor)
        self.update()

    def enterEvent(self, event):
        self.pointer = event.position()
        self.update_hover()

    def leaveEvent(self, event):
        self.pointer = None
        self.update_hover()

    def mouseMoveEvent(self, event):
        self.pointer = event.position()
        self.update_hover()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.is_over_frame(event.position()):
            self.pressed_frame = True
            self.setFocus(Qt.MouseFocusReason)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.pressed_frame:
            self.pressed_frame = False
            if self.is_over_frame(event.position()):
                self.toggle_requested.emit()
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Space and event.modifiers() == Qt.NoModifier:
            if self.can_toggle and not event.isAutoRepeat():
                self.toggle_requested.emit()
            event.accept()
        else:
            super().keyPressEvent(event)

    def frame_rect(self):
        available = QRectF(self.rect()).adjusted(12, 12, -12, -12)
        if not self.frame.isValid() or available.isEmpty():
            return QRectF()
        size = self.frame.size()
        rotation = self.frame.rotation() if hasattr(self.frame, 'rotation') else self.frame.rotationAngle()
        surface = self.frame.surfaceFormat()
        angle = rotation.value + (surface.rotation().value if hasattr(surface, 'rotation') else 0)
        if angle % 180:
            size.transpose()
        fitted = size.scaled(available.size().toSize(), Qt.KeepAspectRatio)
        target = QRectF(0, 0, fitted.width(), fitted.height())
        target.moveCenter(available.center())
        return target

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setRenderHint(QPainter.SmoothPixmapTransform)
        target = self.frame_rect()
        if target.isEmpty():
            painter.setPen(self.palette().color(QPalette.PlaceholderText))
            painter.drawText(self.rect(), Qt.AlignCenter, 'Video preview')
            return
        clip = QPainterPath()
        clip.addRoundedRect(target, 10, 10)
        painter.setClipPath(clip)
        options = QVideoFrame.PaintOptions()
        options.aspectRatioMode = Qt.KeepAspectRatio
        self.frame.paint(painter, target, options)
        if self.is_over_frame(self.pointer):
            self.paint_playback_icon(painter, target)

    def paint_playback_icon(self, painter, target):
        center = target.center()
        radius = min(30, target.width() / 2, target.height() / 2)
        painter.save()
        painter.translate(center)
        painter.scale(radius / 30, radius / 30)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(0, 0, 0, 175))
        painter.drawEllipse(QRectF(-30, -30, 60, 60))
        painter.setBrush(Qt.white)
        if self.playing:
            painter.drawRoundedRect(QRectF(-9, -11, 6, 22), 2, 2)
            painter.drawRoundedRect(QRectF(3, -11, 6, 22), 2, 2)
        else:
            play = QPainterPath()
            play.moveTo(-7, -12)
            play.lineTo(12, 0)
            play.lineTo(-7, 12)
            play.closeSubpath()
            painter.drawPath(play)
        painter.restore()


class VideoPreview(QFrame):
    def __init__(self):
        super().__init__()
        self.setObjectName('videoPanel')
        self.pending_position = 0
        self.source_signature = None
        self.priming = False
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.start_frame_preview)
        self.player = QMediaPlayer(self)
        # Previewing a paused frame needs no audio device. Open it only when
        # the user starts playback of a clip with an audio track.
        self.audio = None
        self.muted = False
        self.video = VideoCanvas()
        self.player.setVideoSink(self.video.sink)
        self.video.sink.videoFrameChanged.connect(self.pause_on_first_frame)
        self.video.toggle_requested.connect(self.toggle_playback)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 14, 14, 12)
        layout.addWidget(self.video, 1)
        controls = QHBoxLayout()
        self.play_button = QPushButton('Play')
        self.play_button.clicked.connect(self.toggle_playback)
        controls.addWidget(self.play_button)
        self.skip_buttons = []
        for label, key, amount in [('↶ 5s', 'Left', -5000), ('5s ↷', 'Right', 5000)]:
            button = QPushButton(label)
            direction = 'back' if amount < 0 else 'forward'
            button.setToolTip(f'Skip {direction} 5 seconds ({key})')
            button.setAccessibleName(f'Skip {direction} 5 seconds')
            button.clicked.connect(lambda _, step=amount: self.skip(step))
            controls.addWidget(button)
            self.skip_buttons.append(button)
            shortcut = QShortcut(QKeySequence(key), self)
            shortcut.setContext(Qt.WidgetWithChildrenShortcut)
            shortcut.activated.connect(lambda step=amount: self.skip(step))
        self.seek = QSlider(Qt.Horizontal)
        self.seek.setObjectName('videoSeek')
        self.seek.setRange(0, 10_000)
        self.seek.setAccessibleName('Playback position')
        self.seek.valueChanged.connect(self.seek_to)
        controls.addWidget(self.seek, 1)
        self.time = QLabel('0:00 / 0:00')
        controls.addWidget(self.time)
        self.mute = QPushButton('Mute')
        self.mute.clicked.connect(self.toggle_mute)
        controls.addWidget(self.mute)
        layout.addLayout(controls)

        footer = QHBoxLayout()
        self.status = QLabel()
        self.status.setObjectName('muted')
        self.status.setWordWrap(True)
        footer.addWidget(self.status, 1)
        original = QPushButton('Open original ↗')
        original.clicked.connect(lambda: QDesktopServices.openUrl(self.player.source()))
        footer.addWidget(original)
        layout.addLayout(footer)

        self.player.positionChanged.connect(self.update_timeline)
        self.player.durationChanged.connect(self.update_timeline)
        self.player.seekableChanged.connect(self.update_timeline)
        self.player.playbackStateChanged.connect(self.update_play_button)
        self.player.mediaStatusChanged.connect(self.update_status)
        self.player.errorOccurred.connect(self.show_error)
        self.update_timeline()
        self.update_play_button()

    def load(self, path, position=0):
        source = QUrl.fromLocalFile(str(path))
        source_signature = signature(path)
        if (self.player.source() == source and source_signature is not None
                and source_signature == self.source_signature
                and self.player.mediaStatus() != QMediaPlayer.EndOfMedia
                and self.video.frame.isValid() and self.position() == position):
            self.video.update()
            return
        self.clear()
        self.pending_position = position
        self.source_signature = source_signature
        self.player.setSource(source)

    def suspend(self):
        self.preview_timer.stop()
        self.priming = False
        if self.player.playbackState() == QMediaPlayer.PlayingState:
            self.player.pause()

    def clear(self):
        self.preview_timer.stop()
        self.pending_position = 0
        self.source_signature = None
        self.priming = False
        self.player.stop()
        self.player.setSource(QUrl())
        self.video.clear_frame()
        self.status.clear()

    def position(self):
        return self.pending_position or self.player.position()

    def toggle_playback(self):
        if not self.play_button.isEnabled():
            return
        self.preview_timer.stop()
        if self.player.playbackState() == QMediaPlayer.PlayingState and not self.priming:
            self.player.pause()
        else:
            self.priming = False
            if self.audio is None and self.player.hasAudio():
                self.audio = QAudioOutput(self)
                self.audio.setVolume(0.5)
                self.audio.setMuted(self.muted)
            if self.audio is not None and self.player.audioOutput() != self.audio:
                self.player.setAudioOutput(self.audio)
            self.player.play()
            self.update_play_button()

    def toggle_mute(self):
        self.muted = not self.muted
        if self.audio is not None:
            self.audio.setMuted(self.muted)
        self.mute.setText('Unmute' if self.muted else 'Mute')

    def update_play_button(self, *_):
        playing = self.player.playbackState() == QMediaPlayer.PlayingState and not self.priming
        available = self.player.mediaStatus() not in (
            QMediaPlayer.NoMedia, QMediaPlayer.LoadingMedia, QMediaPlayer.InvalidMedia)
        self.play_button.setText('Pause' if playing else 'Play')
        self.play_button.setEnabled(available)
        self.video.set_playback_state(playing, available)

    def update_timeline(self, *_):
        duration = self.player.duration()
        seekable = self.player.isSeekable() and duration > 0
        if (seekable and self.pending_position and self.player.mediaStatus() in
                (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia)):
            position, self.pending_position = self.pending_position, 0
            # Seeking exactly to EOF cannot produce a preview frame. Reopen
            # finished clips on their first frame, ready to play again.
            self.player.setPosition(position if position < duration else 0)
        position = self.player.position()
        with QSignalBlocker(self.seek):
            self.seek.setValue(round(position * self.seek.maximum() / duration) if duration else 0)
        self.seek.setEnabled(seekable)
        for button in self.skip_buttons:
            button.setEnabled(seekable)
        self.time.setText(f'{timestamp(position)} / {timestamp(duration)}')

    def seek_to(self, value):
        if self.player.isSeekable():
            self.player.setPosition(round(value * self.player.duration() / self.seek.maximum()))

    def skip(self, milliseconds):
        if self.player.isSeekable():
            position = max(0, min(self.player.duration(), self.player.position() + milliseconds))
            self.player.setPosition(position)

    def update_status(self, status):
        if status == QMediaPlayer.LoadingMedia:
            self.status.setText('Loading video…')
        elif status in (QMediaPlayer.LoadedMedia, QMediaPlayer.BufferedMedia):
            self.status.clear()
        elif status == QMediaPlayer.InvalidMedia:
            self.show_error()
        self.update_timeline()
        self.update_play_button()
        if status == QMediaPlayer.LoadedMedia and not self.video.frame.isValid():
            self.preview_timer.start(0)

    def start_frame_preview(self):
        if self.player.playbackState() != QMediaPlayer.StoppedState or not self.player.hasVideo():
            return
        # Wait for the load callback to finish before asking the backend to
        # decode one frame silently. Pausing alone may never produce a frame.
        self.priming = True
        self.player.setAudioOutput(None)
        self.player.play()

    def pause_on_first_frame(self, frame):
        if self.priming and frame.isValid():
            self.priming = False
            self.player.pause()

    def show_error(self, *_):
        self.preview_timer.stop()
        self.priming = False
        self.status.setText('This video could not be played in Folio. Try Open original.')
        self.play_button.setEnabled(False)
        self.video.set_playback_state(False, False)
