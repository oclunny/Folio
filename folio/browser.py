"""Vault browser presentation and stable sibling sorting."""
from PySide6.QtCore import Qt, QSize, QRectF, Signal, QMimeData, QPersistentModelIndex, QUrl
from PySide6.QtGui import QPainter, QColor, QPalette, QPen, QDrag
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem, QStyle, QTreeWidgetItem, QTreeWidget

from .themes import ROW_RADIUS

COLORS = {'Default': None, 'Amber': '#d8a657', 'Sage': '#a9b665',
          'Blue': '#7daea3', 'Lavender': '#b4a0d8', 'Rose': '#d3869b', 'Coral': '#e78a6e'}


class Entry(QTreeWidgetItem):
    def __lt__(self, other):
        return self.data(0, Qt.UserRole + 2) < other.data(0, Qt.UserRole + 2)


class EntryDelegate(QStyledItemDelegate):
    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QSize(size.width(), 38)

    def paint(self, painter, option, index):
        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        selected = opt.widget.selectionModel().isSelected(index)
        hovered = bool(opt.state & QStyle.State_MouseOver)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if selected or hovered:
            color = opt.palette.color(QPalette.Highlight if selected else QPalette.Text)
            color.setAlpha(42 if selected else 16)
            painter.setBrush(color)
            painter.setPen(Qt.NoPen)
            painter.drawRoundedRect(QRectF(opt.rect.adjusted(2, 3, -4, -3)), ROW_RADIUS, ROW_RADIUS)
        painter.restore()
        opt.state &= ~(QStyle.State_Selected | QStyle.State_MouseOver | QStyle.State_HasFocus)
        opt.rect.adjust(4, 0, -8, 0)
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)


class VaultTree(QTreeWidget):
    dropped = Signal(object, object)
    keyboard_navigation = False

    def __init__(self):
        super().__init__()
        self.setExpandsOnDoubleClick(False)
        self.pressed_folder = QPersistentModelIndex()

    def mousePressEvent(self, event):
        self.pressed_folder = QPersistentModelIndex()
        position = event.position().toPoint()
        index = self.indexAt(position)
        if (event.button() == Qt.LeftButton and event.modifiers() == Qt.NoModifier
                and index.isValid() and self.visualRect(index).contains(position)
                and index.data(Qt.UserRole + 1)):
            self.pressed_folder = QPersistentModelIndex(index)
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        pressed = self.pressed_folder
        self.pressed_folder = QPersistentModelIndex()
        super().mouseReleaseEvent(event)
        if event.button() != Qt.LeftButton or not pressed.isValid():
            return
        position = event.position().toPoint()
        index = self.indexAt(position)
        if pressed == index and self.visualRect(index).contains(position):
            folder = self.itemFromIndex(index)
            folder.setExpanded(not folder.isExpanded())

    def startDrag(self, supported):
        self.pressed_folder = QPersistentModelIndex()
        import json
        item = self.currentItem()
        if not item or item.data(0, Qt.UserRole) == '.':
            return
        mime = QMimeData()
        mime.setData('application/x-folio-entry', json.dumps([item.data(0, Qt.UserRole+3), item.data(0, Qt.UserRole)]).encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.exec(Qt.MoveAction)

    def dragEnterEvent(self, event):
        if event.mimeData().hasFormat('application/x-folio-entry') or event.mimeData().hasUrls():
            event.setDropAction(Qt.MoveAction if event.mimeData().hasFormat('application/x-folio-entry') else Qt.CopyAction)
            event.accept()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        self.dropped.emit(event.mimeData(), item)
        event.setDropAction(Qt.MoveAction if event.mimeData().hasFormat('application/x-folio-entry') else Qt.CopyAction)
        event.accept()


    def keyPressEvent(self, event):
        self.keyboard_navigation = event.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Left, Qt.Key_Right,
                                                   Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown)
        try:
            super().keyPressEvent(event)
        finally:
            self.keyboard_navigation = False

    def drawRow(self, painter, option, index):
        clean = QStyleOptionViewItem(option)
        clean.state &= ~(QStyle.State_Selected | QStyle.State_MouseOver | QStyle.State_HasFocus)
        super().drawRow(painter, clean, index)

    def drawBranches(self, painter, rect, index):
        # Draw only the disclosure chevron: the native branch selection panel
        # otherwise adds a square highlight beside our rounded delegate.
        painter.fillRect(rect, self.palette().color(QPalette.AlternateBase))
        if not self.model().hasChildren(index):
            return
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(QPen(self.palette().color(QPalette.Text), 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        x, y = rect.right() - self.indentation()/2, rect.center().y()
        from PySide6.QtCore import QPointF
        if self.isExpanded(index):
            points = [QPointF(x-3, y-2), QPointF(x, y+1), QPointF(x+3, y-2)]
        else:
            points = [QPointF(x-2, y-3), QPointF(x+1, y), QPointF(x-2, y+3)]
        painter.drawPolyline(points)
        painter.restore()
