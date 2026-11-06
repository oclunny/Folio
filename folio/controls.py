"""Explicitly drawn controls that remain legible across Linux styles."""
from PySide6.QtCore import Qt, QRectF, QVariantAnimation, QEasingCurve, QEvent
from PySide6.QtGui import QPainter, QPalette, QPen, QPainterPath, QRegion
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLineEdit, QCheckBox, QComboBox, QMenu


class RoundedMenu(QMenu):
    """Clip the popup window itself, including its native backing surface."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowFlag(Qt.NoDropShadowWindowHint, True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        outline = QPainterPath()
        outline.addRoundedRect(QRectF(self.rect()), 10, 10)
        # The mask also keeps corners rounded without desktop compositing.
        self.setMask(QRegion(outline.toFillPolygon().toPolygon()))


class GlyphButton(QPushButton):
    """Draw the symbol only; native styles cannot add a button panel."""
    def __init__(self, label):
        super().__init__(label)
        self.setCursor(Qt.PointingHandCursor)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        role = QPalette.Highlight if self.underMouse() or self.hasFocus() else QPalette.Text
        painter.setPen(QPen(self.palette().color(role), 1.7, Qt.SolidLine, Qt.RoundCap))
        x, y = self.width()//2, self.height()//2
        painter.drawLine(x-5, y, x+5, y)
        if self.text() == '+':
            painter.drawLine(x, y-5, x, y+5)
        painter.end()


class OptionCombo(QComboBox):
    """One field and a bare chevron, without a native dropdown button."""
    def paintEvent(self, event):
        from PySide6.QtCore import QPointF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(self.palette().color(QPalette.Base))
        painter.setPen(QPen(self.palette().color(QPalette.Highlight if self.hasFocus() else QPalette.Mid), 1))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), 8, 8)
        painter.setPen(self.palette().color(QPalette.Text))
        icon = self.itemIcon(self.currentIndex())
        left = 12
        if not icon.isNull():
            icon.paint(painter, 12, (self.height()-20)//2, 20, 20)
            left = 40
        painter.drawText(self.rect().adjusted(left, 0, -36, 0), Qt.AlignVCenter | Qt.AlignLeft, self.currentText())
        painter.setPen(QPen(self.palette().color(QPalette.Text), 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = self.width()-19, self.height()/2
        painter.drawPolyline([QPointF(x-4, y-2), QPointF(x, y+2), QPointF(x+4, y-2)])
        painter.end()


class Stepper(QWidget):
    def __init__(self, minimum, maximum, value, suffix, step=1):
        super().__init__()
        self.setObjectName('stepper')
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.minimum, self.maximum = minimum, maximum
        self.step, self.suffix = step, suffix
        self._value = max(minimum, min(maximum, value))
        self.field = QLineEdit()
        self.field.setAccessibleName('Numeric value' + suffix)
        self.field.setAlignment(Qt.AlignCenter)
        self.field.setMinimumWidth(120)
        self.field.setMinimumHeight(42)
        self.field.editingFinished.connect(self.commit)
        self.field.installEventFilter(self)
        self.setValue(self._value)
        for label, callback in [('−', lambda: self.adjust(-self.step)), ('+', lambda: self.adjust(self.step))]:
            button = GlyphButton(label)
            button.setObjectName('stepButton')
            button.setFixedSize(34, 34)
            button.setAccessibleName('Decrease value' if label == '−' else 'Increase value')
            button.clicked.connect(callback)
            if label == '−':
                layout.addWidget(button)
                layout.addWidget(self.field, 1)
            else:
                layout.addWidget(button)

    def commit(self):
        text = self.field.text().strip()
        if self.suffix.strip() and text.endswith(self.suffix.strip()):
            text = text[:-len(self.suffix.strip())].strip()
        try:
            self.setValue(int(text))
        except ValueError:
            self.setValue(self._value)

    def adjust(self, amount):
        self.commit()
        self.setValue(self._value + amount)

    def value(self):
        self.commit()
        return self._value

    def setValue(self, value):
        self._value = max(self.minimum, min(self.maximum, int(value)))
        self.field.setText(f'{self._value}{self.suffix}')

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.adjust(self.step if event.key() == Qt.Key_Up else -self.step)
            return True
        return super().eventFilter(watched, event)


class Toggle(QCheckBox):
    def __init__(self, text):
        super().__init__(text)
        self.setMinimumHeight(36)
        self.setCursor(Qt.PointingHandCursor)
        self.position = 0.0
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(150)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.animate_position)
        self.toggled.connect(self.animate_toggle)

    def animate_position(self, value):
        self.position = float(value)
        self.update()

    def animate_toggle(self, checked):
        self.motion.stop()
        self.motion.setStartValue(self.position)
        self.motion.setEndValue(1.0 if checked else 0.0)
        self.motion.start()

    def showEvent(self, event):
        self.motion.stop()
        self.position = float(self.isChecked())
        super().showEvent(event)

    def hitButton(self, position):
        return self.rect().contains(position)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        palette = self.palette()
        y = (self.height()-22)/2
        painter.setPen(Qt.NoPen)
        painter.setBrush(palette.color(QPalette.Highlight if self.isChecked() else QPalette.Mid))
        painter.drawRoundedRect(QRectF(0, y, 38, 22), 11, 11)
        painter.setBrush(palette.color(QPalette.HighlightedText if self.isChecked() else QPalette.Text))
        painter.drawEllipse(QRectF(3 + 16*self.position, y+3, 16, 16))
        painter.setPen(palette.color(QPalette.Text))
        painter.drawText(self.rect().adjusted(50, 0, 0, 0), Qt.AlignVCenter | Qt.AlignLeft, self.text())
        if self.hasFocus():
            painter.setPen(palette.color(QPalette.Highlight))
            painter.setBrush(Qt.NoBrush)
            painter.drawRoundedRect(QRectF(0, y-3, 41, 28), 12, 12)
        painter.end()


from PySide6.QtWidgets import QScrollBar, QStyleOptionSlider, QStyle


class ScrollBar(QScrollBar):
    """Paint only a rounded thumb; keep Qt's scrolling and drag behavior."""
    def __init__(self, orientation, parent=None):
        super().__init__(orientation, parent)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WA_Hover)
        self.setAutoFillBackground(False)
        self.setStyleSheet('QScrollBar { background: transparent; border: none; margin: 0; padding: 0; }')
        self.wheel_motion = QVariantAnimation(self)
        self.wheel_motion.setDuration(110)
        self.wheel_motion.setEasingCurve(QEasingCurve.OutCubic)
        self.wheel_motion.valueChanged.connect(lambda value: self.setValue(round(value)))
        self.sliderPressed.connect(self.wheel_motion.stop)
        self.opacity = 0.0
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(140)
        self.fade.setEasingCurve(QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.animate_opacity)
        parent.installEventFilter(self)
        parent.viewport().installEventFilter(self)

    def animate_opacity(self, value):
        self.opacity = float(value)
        self.update()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Wheel and self.orientation() == Qt.Vertical and not event.modifiers():
            if not event.pixelDelta().isNull():
                # Touchpads already supply fine-grained pixel motion.
                self.wheel_motion.stop()
                return False
            delta = event.angleDelta().y()
            if delta and self.maximum() > self.minimum():
                running = self.wheel_motion.state() == QVariantAnimation.Running
                end = self.wheel_motion.endValue() if running else self.value()
                if running and (delta > 0) != (end < self.value()):
                    end = self.value()
                distance = max(1, self.singleStep()) * delta / 120
                target = max(self.minimum(), min(self.maximum(), end - distance))
                self.wheel_motion.stop()
                self.wheel_motion.setStartValue(float(self.value()))
                self.wheel_motion.setEndValue(float(target))
                self.wheel_motion.start()
                event.accept()
                return True
        if event.type() in (QEvent.Enter, QEvent.Leave):
            self.fade.stop()
            self.fade.setStartValue(self.opacity)
            self.fade.setEndValue(1.0 if event.type() == QEvent.Enter else 0.0)
            self.fade.start()
        return super().eventFilter(watched, event)


    def paintEvent(self, event):
        if self.maximum() <= self.minimum() or self.opacity <= 0:
            return
        option = QStyleOptionSlider()
        self.initStyleOption(option)
        rect = self.style().subControlRect(QStyle.CC_ScrollBar, option, QStyle.SC_ScrollBarSlider, self)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        color = self.palette().color(QPalette.Text)
        color.setAlpha(int((125 if self.underMouse() else 65) * self.opacity))
        painter.setBrush(color)
        if self.orientation() == Qt.Vertical:
            rect.setLeft(2)
            rect.setWidth(4)
        else:
            rect.setTop(2)
            rect.setHeight(4)
        painter.drawRoundedRect(QRectF(rect), 2, 2)
        painter.end()
