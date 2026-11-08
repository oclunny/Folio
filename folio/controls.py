"""Explicitly drawn controls that remain legible across Linux styles."""
from PySide6.QtCore import Qt, QPoint, QRectF, QVariantAnimation, QEasingCurve, QEvent, QObject, Signal, QTimer
from PySide6.QtGui import QPainter, QPalette, QPen, QPainterPath, QRegion
from PySide6.QtWidgets import QWidget, QHBoxLayout, QPushButton, QLineEdit, QCheckBox, QComboBox, QMenu, QTabBar, QScrollArea, QSizePolicy
from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QHeaderView, QListView, QListWidget, QListWidgetItem, QStyledItemDelegate, QStyleOptionViewItem, QVBoxLayout
from .themes import CONTROL_RADIUS, POPUP_RADIUS


class InteractiveCursor(QObject):
    """Use a hand over clickable controls and populated rows."""

    def eventFilter(self, widget, event):
        kind = event.type()
        if (kind == QEvent.Show and isinstance(widget, (QAbstractItemView, QTabBar))
                and not isinstance(widget, QHeaderView)):
            widget.setMouseTracking(True)
        if kind not in (QEvent.Enter, QEvent.MouseMove, QEvent.Leave, QEvent.EnabledChange):
            return False
        if not isinstance(widget, QWidget) or isinstance(widget, Toggle):
            return False

        if isinstance(widget, (QAbstractButton, QComboBox)):
            clickable = widget.isEnabled() and kind != QEvent.Leave
            if kind == QEvent.EnabledChange:
                clickable = clickable and widget.underMouse()
        elif kind == QEvent.EnabledChange:
            return False
        else:
            parent = widget.parentWidget()
            position = event.position().toPoint() if kind != QEvent.Leave else None
            clickable = False
            if isinstance(widget, QTabBar):
                index = widget.tabAt(position) if position is not None else -1
                clickable = index >= 0 and widget.isTabEnabled(index)
            elif isinstance(widget, QMenu):
                action = widget.actionAt(position) if position is not None else None
                clickable = action is not None and action.isEnabled() and not action.isSeparator()
            elif (isinstance(parent, QAbstractItemView) and not isinstance(parent, QHeaderView)
                    and parent.viewport() is widget):
                if position is not None:
                    index = parent.indexAt(position)
                    clickable = index.isValid() and bool(index.flags() & Qt.ItemIsEnabled)
            else:
                return False

        if clickable and widget.isEnabled():
            if widget.cursor().shape() != Qt.PointingHandCursor:
                widget.setCursor(Qt.PointingHandCursor)
        elif widget.testAttribute(Qt.WA_SetCursor):
            widget.unsetCursor()
        return False


class FileTabBar(QTabBar):
    def tabSizeHint(self, index):
        size = super().tabSizeHint(index)
        size.setWidth(220)
        return size


class FileTabStrip(QWidget):
    """Scroll a full-width tab bar without changing the selected file."""
    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        self.area = QScrollArea()
        self.area.setObjectName('tabViewport')
        self.area.setFrameShape(QScrollArea.NoFrame)
        self.area.setWidgetResizable(True)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.area.setHorizontalScrollBar(ScrollBar(Qt.Horizontal, self.area))
        self.bar = FileTabBar()
        self.bar.setUsesScrollButtons(False)
        self.bar.setElideMode(Qt.ElideNone)
        self.bar.setSizePolicy(QSizePolicy.Minimum, QSizePolicy.Fixed)
        self.area.setWidget(self.bar)
        self.area.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        layout.addWidget(self.area, 1)

        self.scroll = self.area.horizontalScrollBar()
        self.motion = QVariantAnimation(self)
        self.motion.setDuration(135)
        self.motion.setEasingCurve(QEasingCurve.OutCubic)
        self.motion.valueChanged.connect(self.scroll.setValue)
        self.scroll.sliderPressed.connect(self.motion.stop)
        self.arrows = []
        for label, direction, name in [('‹', -1, 'left'), ('›', 1, 'right')]:
            button = QPushButton(label)
            button.setObjectName('tabScrollArrow')
            button.setAccessibleName('Scroll tabs '+name)
            button.setFixedSize(22, 28)
            policy = button.sizePolicy()
            policy.setRetainSizeWhenHidden(True)
            button.setSizePolicy(policy)
            button.clicked.connect(lambda _, step=direction: self.glide(step * 180))
            layout.addWidget(button)
            self.arrows.append(button)
        self.scroll.rangeChanged.connect(self.update_arrows)
        self.scroll.valueChanged.connect(self.update_arrows)
        self.update_arrows()
        self.bar.installEventFilter(self)
        self.reveal_timer = QTimer(self)
        self.reveal_timer.setSingleShot(True)
        self.reveal_timer.timeout.connect(self.reveal_current)
        self.area.viewport().installEventFilter(self)
        self.scroll.rangeChanged.connect(lambda *_: self.reveal_timer.start(0))
        self.bar.currentChanged.connect(lambda _: self.queue_reveal())

    def update_arrows(self, *_):
        overflow = self.scroll.maximum() > 0
        # Reserve space consistently while overflowing so the scroll range
        # does not change as the two arrows become enabled or disabled.
        for button in self.arrows:
            button.setVisible(overflow)
        self.arrows[0].setEnabled(self.scroll.value() > 0)
        self.arrows[1].setEnabled(self.scroll.value() < self.scroll.maximum())

    def glide(self, distance):
        value = self.scroll.value()
        end = self.motion.endValue() if self.motion.state() == QVariantAnimation.Running else value
        if (end - value) * distance < 0:
            end = value
        self.motion.stop()
        self.motion.setStartValue(value)
        self.motion.setEndValue(max(0, min(self.scroll.maximum(), end + distance)))
        self.motion.start()

    def eventFilter(self, watched, event):
        if watched is self.area.viewport() and event.type() == QEvent.Resize:
            self.reveal_timer.start(0)
        if event.type() == QEvent.Wheel and self.scroll.maximum():
            self.reveal_timer.stop()
            pixels = event.pixelDelta()
            angles = event.angleDelta()
            if not pixels.isNull():
                self.motion.stop()
                self.scroll.setValue(self.scroll.value() - (pixels.x() or pixels.y()))
            elif not angles.isNull():
                self.glide(round(-(angles.x() or angles.y()) * 96 / 120))
            return True
        return super().eventFilter(watched, event)

    def queue_reveal(self):
        height = self.bar.sizeHint().height() + self.scroll.sizeHint().height()
        self.area.setFixedHeight(height)
        self.setFixedHeight(height)
        self.reveal_timer.start(0)

    def reveal_current(self):
        self.motion.stop()
        rect = self.bar.tabRect(self.bar.currentIndex())
        left = self.scroll.value()
        width = self.area.viewport().width()
        if rect.left() < left or rect.width() > width:
            self.scroll.setValue(rect.left())
        elif rect.right() >= left + width:
            self.scroll.setValue(rect.right() - width + 1)


def clip_popup(widget, frame=None):
    outline = QPainterPath()
    outline.addRoundedRect(QRectF(widget.rect()) if frame is None else frame, POPUP_RADIUS, POPUP_RADIUS)
    # The mask also keeps corners rounded without desktop compositing.
    widget.setMask(QRegion(outline.toFillPolygon().toPolygon()))


class RoundedMenu(QMenu):
    """Clip the popup window itself, including its native backing surface."""
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowFlag(Qt.FramelessWindowHint, True)
        self.setWindowFlag(Qt.NoDropShadowWindowHint, True)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        clip_popup(self)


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
    def __init__(self, parent=None, *, swap_selected=False):
        super().__init__(parent)
        self.setObjectName('optionCombo')
        self.options = OptionPopup(self) if swap_selected else None
        if self.options:
            return
        view = QListView()
        view.setObjectName('optionList')
        view.setMouseTracking(True)
        self.setView(view)
        self.popup = view.window()
        self.popup.setAttribute(Qt.WA_TranslucentBackground)
        self.popup.setWindowFlag(Qt.FramelessWindowHint, True)
        self.popup.setWindowFlag(Qt.NoDropShadowWindowHint, True)
        self.popup.installEventFilter(self)

    def showPopup(self):
        if self.options:
            self.options.open()
        else:
            super().showPopup()

    def hidePopup(self):
        if self.options:
            self.options.hide()
        super().hidePopup()

    def eventFilter(self, watched, event):
        if self.options is None and watched is self.popup and event.type() in (QEvent.Resize, QEvent.Paint):
            # Leave transparent space inside the native popup. The compositor
            # can still anchor the window flush to either edge of the field.
            frame = QRectF(self.popup.rect()).adjusted(0, 6, 0, -6)
            if event.type() == QEvent.Resize:
                clip_popup(self.popup, frame)
            else:
                painter = QPainter(self.popup)
                painter.setRenderHint(QPainter.Antialiasing)
                painter.setBrush(self.palette().color(QPalette.Base))
                painter.setPen(self.palette().color(QPalette.Mid))
                painter.drawRoundedRect(frame.adjusted(.5, .5, -.5, -.5), POPUP_RADIUS, POPUP_RADIUS)
                painter.end()
                return True
        return super().eventFilter(watched, event)

    def paintEvent(self, event):
        from PySide6.QtCore import QPointF
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(self.palette().color(QPalette.Base))
        painter.setPen(QPen(self.palette().color(QPalette.Highlight if self.hasFocus() else QPalette.Mid), 1))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(.5, .5, -.5, -.5), CONTROL_RADIUS, CONTROL_RADIUS)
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


class SwapOptionRows(QStyledItemDelegate):
    def __init__(self, popup):
        super().__init__(popup.list)
        self.popup = popup

    def paint(self, painter, option, index):
        row = index.row()
        if row not in self.popup.swap:
            super().paint(painter, option, index)
            return
        progress = self.popup.progress
        option = QStyleOptionViewItem(option)
        option.rect.translate(0, round(self.popup.swap[row] * progress))
        painter.save()
        if row == 0:
            painter.setOpacity(1 - 0.7 * (1 - abs(2 * progress - 1)))
        super().paint(painter, option, index)
        painter.restore()


class OptionPopup(QWidget):
    """A popup with its own list, independent of the combo's saved indexes."""
    def __init__(self, combo):
        super().__init__(combo, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.combo = combo
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.order = []
        self.swap = {}
        self.progress = 0
        self.list = QListWidget()
        self.list.setObjectName('optionList')
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.list.setItemDelegate(SwapOptionRows(self))
        self.list.itemClicked.connect(self.choose)
        self.list.itemActivated.connect(self.choose)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 6, 0, 6)
        layout.addWidget(self.list)
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.0)
        self.animation.setEndValue(1.0)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(QEasingCurve.InOutCubic)
        self.animation.valueChanged.connect(self.update_swap)
        self.animation.finished.connect(self.finish_swap)

    def open(self):
        if self.isVisible() or self.swap or self.combo.count() == 0:
            return
        indexes = list(range(self.combo.count()))
        if sorted(self.order) != indexes:
            self.order = indexes
        selected = self.order.index(max(0, self.combo.currentIndex()))
        self.order[0], self.order[selected] = self.order[selected], self.order[0]
        self.list.clear()
        for index in self.order:
            item = QListWidgetItem(self.combo.itemIcon(index), self.combo.itemText(index))
            self.list.addItem(item)
        self.list.setCurrentRow(0)
        self.list.ensurePolished()
        row_height = sum(self.list.sizeHintForRow(i) for i in range(self.list.count()))
        list_margins = self.list.contentsMargins()
        height = row_height + list_margins.top() + list_margins.bottom() + 12
        below = self.combo.mapToGlobal(QPoint(0, self.combo.height()))
        above = below.y() - self.combo.height()
        screen = self.combo.screen().availableGeometry()
        below_space = screen.bottom() + 1 - below.y()
        above_space = above - screen.top()
        open_above = below_space < height and above_space > below_space
        available = above_space if open_above else below_space
        self.resize(self.combo.width(), min(height, available))
        self.move(below.x(), above - self.height() if open_above else below.y())
        self.show()
        self.list.scrollToTop()
        self.list.setFocus()

    def choose(self, item):
        if self.swap:
            return
        row = self.list.row(item)
        if row == 0:
            self.combo.hidePopup()
            return
        first, last = self.list.visualItemRect(self.list.item(0)), self.list.visualItemRect(item)
        if not self.list.viewport().rect().contains(first):
            self.commit(row)
            return
        distance = last.top() - first.top()
        self.target_row = row
        self.list.setCurrentRow(row)
        self.swap = {0: distance, row: -distance}
        self.animation.start()

    def update_swap(self, progress):
        self.progress = progress
        self.list.viewport().update()

    def finish_swap(self):
        self.swap.clear()
        self.commit(self.target_row)

    def commit(self, row):
        self.order[0], self.order[row] = self.order[row], self.order[0]
        self.combo.hidePopup()
        self.combo.setCurrentIndex(self.order[0])
        self.combo.activated.emit(self.order[0])

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setBrush(self.palette().color(QPalette.Base))
        painter.setPen(self.palette().color(QPalette.Mid))
        frame = QRectF(self.rect()).adjusted(.5, 6.5, -.5, -6.5)
        painter.drawRoundedRect(frame, POPUP_RADIUS, POPUP_RADIUS)


class Stepper(QWidget):
    valueChanged = Signal(int)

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
        previous = self._value
        self._value = max(self.minimum, min(self.maximum, int(value)))
        self.field.setText(f'{self._value}{self.suffix}')
        if self._value != previous:
            self.valueChanged.emit(self._value)

    def eventFilter(self, watched, event):
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            self.adjust(self.step if event.key() == Qt.Key_Up else -self.step)
            return True
        return super().eventFilter(watched, event)


class Toggle(QCheckBox):
    def __init__(self, text):
        super().__init__(text)
        self.setMinimumHeight(36)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.TabFocus)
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

    def switch_rect(self):
        return QRectF(0, (self.height()-22)/2, 38, 22)

    def hitButton(self, position):
        return self.switch_rect().contains(position)

    def mouseMoveEvent(self, event):
        if self.hitButton(event.position()):
            self.setCursor(Qt.PointingHandCursor)
        else:
            self.unsetCursor()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event):
        self.unsetCursor()
        super().leaveEvent(event)

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        palette = self.palette()
        track = self.switch_rect()
        y = track.y()
        painter.setPen(Qt.NoPen)
        painter.setBrush(palette.color(QPalette.Highlight if self.isChecked() else QPalette.Mid))
        painter.drawRoundedRect(track, 11, 11)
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
        self.installEventFilter(self)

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
