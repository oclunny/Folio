"""Vault browser presentation and stable sibling sorting."""
from PySide6.QtCore import Qt, QSize, QRectF
from PySide6.QtGui import QPainter, QColor, QPalette, QPen
from PySide6.QtWidgets import QStyledItemDelegate, QStyleOptionViewItem, QStyle, QTreeWidgetItem, QTreeWidget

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
            painter.drawRoundedRect(QRectF(opt.rect.adjusted(2, 3, -4, -3)), 8, 8)
        painter.restore()
        opt.state &= ~(QStyle.State_Selected | QStyle.State_MouseOver | QStyle.State_HasFocus)
        opt.rect.adjust(4, 0, -8, 0)
        opt.widget.style().drawControl(QStyle.CE_ItemViewItem, opt, painter, opt.widget)


class VaultTree(QTreeWidget):
    keyboard_navigation = False

    def keyPressEvent(self, event):
        self.keyboard_navigation = event.key() in (Qt.Key_Up, Qt.Key_Down, Qt.Key_Home, Qt.Key_End, Qt.Key_PageUp, Qt.Key_PageDown)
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
