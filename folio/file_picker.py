"""A consistent, local filesystem picker for Folio's open/import actions."""
from pathlib import Path
from PySide6.QtCore import Qt, QDir, QSettings
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QDialog, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QListWidget, QListWidgetItem, QTreeView, QFileSystemModel,
    QFileIconProvider, QHeaderView, QMessageBox, QCheckBox)
from .controls import OptionCombo, ScrollBar
from .icons import file_icon, file_kind


class PickerIcons(QFileIconProvider):
    def icon(self, info):
        if hasattr(info, 'isDir'):
            from PySide6.QtWidgets import QApplication
            return file_icon(file_kind(info.fileName(), info.isDir()), QApplication.palette().color(QPalette.Text).name())
        return super().icon(info)


class FilePicker(QDialog):
    def __init__(self, parent=None, title='Open file', directory='', filters='All files (*)', folder_mode=False):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setObjectName('filePicker')
        self.resize(700, 460)
        self.setMinimumSize(580, 380)
        self.folder_mode = folder_mode
        self.result_path = ''
        settings = QSettings('Folio', 'Folio')
        initial = Path(directory or settings.value('picker/directory', str(Path.home()))).expanduser()
        if not initial.is_dir():
            initial = initial.parent if initial.parent.is_dir() else Path.home()
        self.directory = initial.resolve()
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 14, 16, 14)
        root.setSpacing(10)
        heading = QLabel(title)
        heading.setObjectName('sectionTitle')
        root.addWidget(heading)
        navigation = QHBoxLayout()
        up = QPushButton('↑')
        up.setObjectName('pickerNavigation')
        up.setFixedSize(34, 34)
        up.setToolTip('Parent folder · Alt+Up')
        up.clicked.connect(lambda: self.navigate(self.directory.parent))
        navigation.addWidget(up)
        self.location = QLineEdit(str(self.directory))
        self.location.setPlaceholderText('Folder path')
        self.location.returnPressed.connect(lambda: self.navigate(self.location.text()))
        navigation.addWidget(self.location, 1)
        root.addLayout(navigation)
        body = QHBoxLayout()
        body.setSpacing(12)
        self.places = QListWidget()
        self.places.setFixedWidth(128)
        self.places.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.places.setTextElideMode(Qt.ElideRight)
        self.places.setVerticalScrollBar(ScrollBar(Qt.Vertical, self.places))
        locations = [Path.home(), Path.home()/'Documents', Path.home()/'Downloads', self.directory]
        vaults = settings.value('vaults', [])
        if isinstance(vaults, str):
            vaults = [vaults]
        locations += [Path(p) for p in vaults]
        seen = set()
        for path in locations:
            if path.is_dir() and str(path) not in seen:
                seen.add(str(path))
                item = QListWidgetItem(file_icon('folder', self.palette().color(QPalette.Text).name()), 'Home' if path == Path.home() else path.name)
                item.setData(Qt.UserRole, str(path))
                item.setToolTip(str(path))
                self.places.addItem(item)
        self.places.itemClicked.connect(lambda item: self.navigate(item.data(Qt.UserRole)))
        body.addWidget(self.places)
        self.model = QFileSystemModel(self)
        self.provider = PickerIcons()
        self.model.setIconProvider(self.provider)
        self.model.setReadOnly(True)
        self.model.setFilter(QDir.AllDirs | QDir.NoDotAndDotDot | (QDir.Filter(0) if folder_mode else QDir.Files))
        self.model.setNameFilterDisables(False)
        self.tree = QTreeView()
        self.tree.setObjectName('pickerFiles')
        self.tree.setModel(self.model)
        self.tree.setRootIsDecorated(False)
        self.tree.setItemsExpandable(False)
        self.tree.setAlternatingRowColors(False)
        self.tree.setSortingEnabled(True)
        self.tree.sortByColumn(0, Qt.AscendingOrder)
        self.tree.setColumnHidden(2, True)
        self.tree.setColumnHidden(3, True)
        self.tree.setColumnHidden(1, folder_mode)
        self.tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.tree.header().setSectionResizeMode(1, QHeaderView.Fixed)
        self.tree.setColumnWidth(1, 88)
        self.tree.header().setStretchLastSection(False)
        self.tree.setVerticalScrollBar(ScrollBar(Qt.Vertical, self.tree))
        self.tree.setHorizontalScrollBar(ScrollBar(Qt.Horizontal, self.tree))
        self.tree.doubleClicked.connect(self.activate)
        self.tree.selectionModel().currentChanged.connect(self.selection_changed)
        body.addWidget(self.tree, 1)
        root.addLayout(body, 1)
        self.filename = QLineEdit()
        self.filename.setPlaceholderText('Choose a folder or enter its name…' if folder_mode else 'Choose a file or enter its name…')
        self.filename.returnPressed.connect(self.accept_selection)
        root.addWidget(self.filename)
        bottom = QHBoxLayout()
        self.filter = OptionCombo()
        self.filter.addItems(filters.split(';;'))
        self.filter.currentTextChanged.connect(self.apply_filter)
        if not folder_mode:
            bottom.addWidget(self.filter, 1)
        else:
            self.filter.hide()
            bottom.addStretch()
        cancel = QPushButton('Cancel')
        cancel.clicked.connect(self.reject)
        bottom.addWidget(cancel)
        open_button = QPushButton('Choose folder' if folder_mode else 'Open')
        open_button.setObjectName('primary')
        open_button.setDefault(True)
        open_button.clicked.connect(self.accept_selection)
        bottom.addWidget(open_button)
        root.addLayout(bottom)
        self.navigate(self.directory)
        self.apply_filter()

    def navigate(self, path):
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = self.directory/candidate
        if not candidate.is_dir():
            QMessageBox.warning(self, 'Folder unavailable', 'Choose an existing folder.')
            return
        self.directory = candidate.resolve()
        self.location.setText(str(self.directory))
        self.tree.setRootIndex(self.model.setRootPath(str(self.directory)))
        self.filename.clear()

    def apply_filter(self, *_):
        import re
        match = re.search(r'\(([^)]+)\)$', self.filter.currentText())
        self.model.setNameFilters(match[1].split() if match else ['*'])

    def selection_changed(self, index, previous):
        path = Path(self.model.filePath(index))
        self.filename.setText(path.name)

    def activate(self, index):
        if not index.isValid():
            return
        path = Path(self.model.filePath(index))
        if path.is_dir():
            self.navigate(path)
        elif not self.folder_mode:
            self.filename.setText(path.name)
            self.accept_selection()

    def accept_selection(self):
        name = self.filename.text().strip()
        path = Path(name).expanduser() if name else self.directory
        if not path.is_absolute():
            path = self.directory/path
        if path.is_dir() and not self.folder_mode:
            self.navigate(path)
            return
        if not (path.is_dir() if self.folder_mode else path.is_file()):
            QMessageBox.warning(self, 'Unavailable', 'Choose an existing folder.' if self.folder_mode else 'Choose an existing file.')
            return
        self.result_path = str(path.resolve())
        QSettings('Folio', 'Folio').setValue('picker/directory', str(path if self.folder_mode else path.parent))
        self.accept()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Up and event.modifiers() & Qt.AltModifier:
            self.navigate(self.directory.parent)
        elif event.key() in (Qt.Key_Enter, Qt.Key_Return) and self.tree.hasFocus():
            self.activate(self.tree.currentIndex())
        else:
            super().keyPressEvent(event)

    @staticmethod
    def getOpenFileName(parent=None, caption='Open file', directory='', filter='All files (*)'):
        picker = FilePicker(parent, caption, directory, filter)
        accepted = picker.exec() == QDialog.Accepted
        result = (picker.result_path, picker.filter.currentText()) if accepted else ('', '')
        picker.deleteLater()
        return result

    @staticmethod
    def getExistingDirectory(parent=None, caption='Choose folder', directory=''):
        picker = FilePicker(parent, caption, directory, folder_mode=True)
        result = picker.result_path if picker.exec() == QDialog.Accepted else ''
        picker.deleteLater()
        return result
