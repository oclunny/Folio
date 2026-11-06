"""Native Qt desktop application. Run with python -m folio."""
import html
import hashlib
from pathlib import Path
import re
import sys
from urllib.parse import quote, unquote

from PySide6.QtCore import Qt, QSettings, QTimer, QUrl, QSize, QFile, QThreadPool
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QPalette
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QPlainTextEdit, QTextBrowser, QSplitter,
    QFileDialog, QInputDialog, QMessageBox, QStackedWidget, QMenu,
)
from .vault import Vault
from .search import Search, Backlinks
from .image_preview import ImagePreview
from .icons import file_kind, file_icon, app_icon
from .browser import Entry, EntryDelegate, COLORS, VaultTree
from .themes import DEFAULT_THEME, apply_theme
from .preferences import Preferences, avatar
from .controls import ScrollBar, RoundedMenu


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Folio')
        self.resize(1200, 780)
        self.app = QApplication.instance()
        self.settings = QSettings('Folio', 'Folio')
        self.theme = apply_theme(QApplication.instance(), self.settings.value('theme', DEFAULT_THEME))
        self.vault = None
        self.vaults = {}
        self.document_vault = None
        self.expansions = {}
        self.current = None
        self.navigation_timer = QTimer(self)
        self.navigation_timer.setSingleShot(True)
        self.navigation_timer.setInterval(110)
        self.navigation_timer.timeout.connect(self.open_selected_entry)
        self.backlink_generation = 0
        self.backlink_jobs = {}
        self.search_generation = 0
        self.search_jobs = {}
        self.expanded_paths = set()
        self.dirty = False
        self.loading = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(650)
        self.timer.timeout.connect(self.save)
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.setInterval(100)
        self.preview_timer.timeout.connect(self.render_note)

        for label, shortcut, callback in [
            ('Open vault', 'Ctrl+O', self.choose_vault),
            ('New note', 'Ctrl+N', self.new_note),
            ('Attach file', 'Ctrl+Shift+A', self.attach),
            ('Save', 'Ctrl+S', self.save),
            ('Refresh', 'F5', self.refresh),
            ('Settings', 'Ctrl+,', self.show_settings),
        ]:
            action = QAction(label, self)
            action.setShortcut(QKeySequence(shortcut))
            action.triggered.connect(callback)
            self.addAction(action)
        close_action = QAction('Close file', self)
        close_action.setShortcut(QKeySequence('Ctrl+W'))
        close_action.triggered.connect(self.close_file)
        self.addAction(close_action)

        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setMinimumWidth(230)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 22, 16, 16)
        side.setSpacing(12)
        brand = QLabel('Folio')
        brand.setObjectName('brand')
        side.addWidget(brand)
        self.vault_label = QLabel('Your own space for ideas')
        self.vault_label.setWordWrap(True)
        side.addWidget(self.vault_label)
        self.search = QLineEdit()
        self.search.setPlaceholderText('Search notes and files…')
        self.search_delay = QTimer(self)
        self.search_delay.setSingleShot(True)
        self.search_delay.setInterval(180)
        self.search_delay.timeout.connect(self.refresh)
        self.search.textChanged.connect(lambda: self.search_delay.start())
        side.addWidget(self.search)
        organize_row = QHBoxLayout()
        organize_row.setContentsMargins(0, 0, 0, 0)
        organize_row.setSpacing(6)
        section = QLabel('VAULT')
        section.setObjectName('muted')
        organize_row.addWidget(section)
        create = QPushButton('+')
        create.setObjectName('vaultAction')
        create.setFixedSize(28, 28)
        create.setToolTip('Create in the selected folder')
        create.setAccessibleName('Create note, file or folder')
        create_menu = RoundedMenu(create)
        self.create_menu = create_menu
        for label, callback in [('New note', self.new_note), ('New text file', self.new_text_file), ('New folder', self.new_folder), ('Attach file…', self.attach), ('Open another vault…', self.choose_vault)]:
            create_menu.addAction(self.action_icon(label), label, callback)
        create.setMenu(create_menu)
        organize_row.addWidget(create)
        organize_row.addStretch()
        organize = QPushButton('Organize')
        organize.setToolTip('Sort files and folders')
        sort_menu = RoundedMenu(organize)
        self.sort_mode = self.settings.value('browser/sort', 'Name A–Z')
        for mode in ['Name A–Z', 'Name Z–A', 'Last modified', 'Oldest modified']:
            action = sort_menu.addAction(mode)
            action.setCheckable(True)
            action.setChecked(mode == self.sort_mode)
            action.triggered.connect(lambda checked=False, value=mode: self.set_sort(value))
        self.sort_menu = sort_menu
        organize.setMenu(sort_menu)
        organize_row.addWidget(organize)
        side.addLayout(organize_row)
        self.files = VaultTree()
        self.files.setItemDelegate(EntryDelegate(self.files))
        self.files.setMouseTracking(True)
        self.files.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files.customContextMenuRequested.connect(self.folder_menu)
        self.files.setHeaderHidden(True)
        self.files.setIndentation(12)
        # Native expansion animates a rectangular viewport snapshot, which
        # conflicts with the transparent, individually painted tree rows.
        self.files.setAnimated(False)
        self.files.setVerticalScrollMode(QTreeWidget.ScrollPerPixel)
        self.files.setIconSize(QSize(20, 20))
        self.files.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.files.currentItemChanged.connect(self.select_entry)
        self.files.itemExpanded.connect(self.expand_folder)
        self.files.itemCollapsed.connect(self.collapse_folder)
        side.addWidget(self.files)
        self.browser_hint = QLabel('')
        self.browser_hint.setObjectName('muted')
        self.browser_hint.setWordWrap(True)
        self.browser_hint.hide()
        side.addWidget(self.browser_hint)
        footer = QLabel('●  On your device')
        footer.setObjectName('muted')
        side.addWidget(footer)
        profile = QWidget()
        profile.setObjectName('profileCard')
        profile_layout = QHBoxLayout(profile)
        self.avatar_label = QLabel()
        self.avatar_label.setFixedSize(40, 40)
        profile_layout.addWidget(self.avatar_label)
        identity = QVBoxLayout()
        self.profile_name = QLabel()
        self.profile_name.setObjectName('profileName')
        self.profile_caption = QLabel('Personal workspace')
        self.profile_caption.setObjectName('muted')
        identity.addWidget(self.profile_name)
        identity.addWidget(self.profile_caption)
        profile_layout.addLayout(identity, 1)
        edit_profile = QPushButton()
        self.profile_settings_button = edit_profile
        edit_profile.setFixedSize(34, 34)
        edit_profile.setIconSize(QSize(20, 20))
        edit_profile.setObjectName('profileSettings')
        edit_profile.setAccessibleName('Profile and settings')
        edit_profile.setToolTip('Profile and settings')
        edit_profile.clicked.connect(self.show_settings)
        profile_layout.addWidget(edit_profile)
        side.addWidget(profile)

        content = QWidget()
        layout = QVBoxLayout(content)
        layout.setContentsMargins(28, 22, 28, 16)
        layout.setSpacing(14)
        self.title = QLabel('A home for your notes and files')
        self.title.setObjectName('title')
        title_row = QHBoxLayout()
        title_row.addWidget(self.title, 1)
        self.close_button = QPushButton('×')
        self.close_button.setObjectName('closeFile')
        self.close_button.setFixedSize(30, 30)
        self.close_button.setToolTip('Close file · Ctrl+W')
        self.close_button.setAccessibleName('Close current file')
        self.close_button.clicked.connect(self.close_file)
        self.close_button.hide()
        title_row.addWidget(self.close_button)
        layout.addLayout(title_row)
        self.pages = QStackedWidget()
        welcome = QWidget()
        intro = QVBoxLayout(welcome)
        intro.addStretch()
        hero = QLabel('Good ideas deserve a home.')
        hero.setObjectName('hero')
        hero.setAlignment(Qt.AlignCenter)
        intro.addWidget(hero)
        label = QLabel('A quiet space to think, write, and connect.\nKeep your notes and files together in a folder you own.')
        label.setObjectName('welcomeText')
        label.setAlignment(Qt.AlignCenter)
        intro.addWidget(label)
        button = QPushButton('Choose your vault')
        button.setObjectName('primary')
        button.clicked.connect(self.choose_vault)
        intro.addWidget(button, alignment=Qt.AlignCenter)
        intro.addStretch()
        self.pages.addWidget(welcome)
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('Write something worth keeping…')
        self.editor.textChanged.connect(self.changed)
        self.preview = QTextBrowser()
        self.preview.setOpenLinks(False)
        self.preview.anchorClicked.connect(self.open_link)
        split = QSplitter()
        split.setObjectName("noteSplit")
        split.setHandleWidth(20)
        split.setChildrenCollapsible(False)
        for caption, widget in [('MARKDOWN', self.editor), ('PREVIEW', self.preview)]:
            pane = QWidget()
            pane_layout = QVBoxLayout(pane)
            pane_layout.setContentsMargins(0, 0, 0, 0)
            pane_layout.setSpacing(10)
            heading = QLabel(caption)
            heading.setObjectName('muted')
            pane_layout.addWidget(heading)
            pane_layout.addWidget(widget)
            split.addWidget(pane)
        self.note_split = split
        self.pages.addWidget(split)
        self.file_preview = QTextBrowser()
        self.file_preview.setOpenLinks(False)
        self.file_preview.anchorClicked.connect(self.open_link)
        self.pages.addWidget(self.file_preview)
        self.pdf_document = QPdfDocument(self)
        self.pdf_view = QPdfView(self)
        self.pdf_view.setDocument(self.pdf_document)
        self.pdf_view.setPageMode(QPdfView.PageMode.MultiPage)
        self.pdf_view.setZoomMode(QPdfView.ZoomMode.FitToWidth)
        self.pages.addWidget(self.pdf_view)
        self.image_preview = ImagePreview()
        self.pages.addWidget(self.image_preview)
        layout.addWidget(self.pages)
        self.backlinks = QLabel('')
        self.backlinks.setObjectName('muted')
        self.backlinks.setWordWrap(True)
        layout.addWidget(self.backlinks)
        outer = QSplitter()
        outer.setChildrenCollapsible(False)
        outer.addWidget(sidebar)
        outer.addWidget(content)
        outer.setSizes([270, 930])
        self.setCentralWidget(outer)
        for area in [self.files, self.editor, self.preview, self.file_preview, self.pdf_view]:
            area.setVerticalScrollBar(ScrollBar(Qt.Vertical, area))
            area.setHorizontalScrollBar(ScrollBar(Qt.Horizontal, area))
            if area is self.files:
                area.verticalScrollBar().setSingleStep(24)
        self.statusBar().hide()
        self.apply_preferences()
        active_vault = self.settings.value('vault', '')
        previous = self.settings.value('vaults', None)
        if previous is None:
            previous = [self.settings.value('vault', '')]
        if isinstance(previous, str):
            previous = [previous]
        if self.settings.value('vault/restore', True, type=bool):
            for folder in previous:
                if folder and Path(folder).is_dir():
                    self.load_vault(folder)
            if active_vault in self.vaults:
                self.activate_vault(active_vault)
                self.reveal_entry('.')

    def show_settings(self):
        dialog = Preferences(self)
        dialog.exec()
        dialog.deleteLater()

    def apply_preferences(self):
        settings = self.settings
        self.app.setWindowIcon(app_icon(settings.value('appearance/icon', 'Editorial')))
        size = settings.value('editor/size', 15, type=int)
        self.editor.setStyleSheet(f'QPlainTextEdit {{ font-size: {size}px; }}')
        font = self.preview.document().defaultFont()
        font.setPixelSize(size)
        self.preview.document().setDefaultFont(font)
        self.editor.setLineWrapMode(QPlainTextEdit.WidgetWidth if settings.value('editor/wrap', True, type=bool) else QPlainTextEdit.NoWrap)
        self.note_split.widget(1).setVisible(settings.value('editor/preview', True, type=bool))
        self.timer.setInterval(settings.value('editor/delay', 650, type=int))
        self.refresh_icons()
        name = settings.value('profile/name', '')
        self.profile_name.setText(name or 'Your workspace')
        self.profile_name.setToolTip(name)
        self.profile_caption.setText('Local profile' if name else 'Add a personal profile')
        self.profile_name.setMaximumWidth(145)
        self.avatar_label.setPixmap(avatar(settings.value('profile/photo', ''), name, 40))
        self.avatar_label.setToolTip(settings.value('profile/bio', '') or 'Your local profile')

    def error(self, error):
        QMessageBox.warning(self, 'Folio', str(error))

    def show_vault_folder(self):
        if self.vault:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.vault.root)))

    def choose_vault(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose a vault folder')
        if folder and self.save():
            self.load_vault(folder)

    def remember_vaults(self):
        self.settings.setValue('vaults', list(self.vaults))
        self.settings.setValue('vault', str(self.vault.root) if self.vault else '')
        self.vault_label.setText(self.vault.root.name if self.vault else 'Your own space for ideas')
        self.vault_label.setToolTip(str(self.vault.root) if self.vault else '')

    def activate_vault(self, key):
        if key in self.vaults and self.vault is not self.vaults[key]:
            self.vault = self.vaults[key]
            self.expanded_paths = self.expansions[key]
            self.remember_vaults()

    def load_vault(self, folder):
        try:
            candidate = Vault(folder)
            key = str(candidate.root)
            if key not in self.vaults:
                self.vaults[key] = candidate
                self.expansions[key] = {'.'}
            self.activate_vault(key)
            self.search.blockSignals(True)
            self.search.clear()
            self.search.blockSignals(False)
            self.refresh()
            self.reveal_entry('.')
        except (OSError, ValueError) as error:
            self.error(error)

    def close_vault(self, key=None):
        key = key or (str(self.vault.root) if self.vault else None)
        if key not in self.vaults:
            return
        if self.document_vault and str(self.document_vault.root) == key and not self.close_file():
            return
        del self.vaults[key]
        self.expansions.pop(key, None)
        if self.vault and str(self.vault.root) == key:
            self.vault = None
            if self.vaults:
                self.activate_vault(next(iter(self.vaults)))
            else:
                self.expanded_paths = set()
        self.remember_vaults()
        self.refresh()

    def refresh(self, *_):
        self.search_delay.stop()
        self.search_generation += 1
        for job in self.search_jobs.values():
            job.cancelled.set()
        if not self.vaults:
            self.files.clear()
            self.browser_hint.hide()
            return
        query = self.search.text().strip().casefold()
        if query:
            self.browser_hint.setText('Searching…')
            self.browser_hint.show()
            job = Search(self.search_generation, list(self.vaults.values()), query)
            job.signals.finished.connect(self.search_finished)
            self.search_jobs[self.search_generation] = job
            QThreadPool.globalInstance().start(job)
            return
        snapshots = {}
        for key, vault in self.vaults.items():
            names, directories, limited = [], [], False
            pending = ['.']
            while pending:
                folder = pending.pop()
                try:
                    entries = vault.entries(folder)
                except (OSError, ValueError):
                    limited = True
                    continue
                limited |= len(entries) >= 2000
                for name, directory in entries:
                    (directories if directory else names).append(name)
                    if directory and name in self.expansions[key]:
                        pending.append(name)
                if len(names) + len(directories) >= 5000:
                    limited = True
                    break
            snapshots[key] = names, directories, limited
        self.populate_workspace(snapshots, False)

    def search_finished(self, generation, result):
        self.search_jobs.pop(generation, None)
        if generation != self.search_generation:
            return
        if not isinstance(result, dict):
            result = {str(self.vault.root): result} if self.vault else {}
        self.populate_workspace(result, True)

    def populate_workspace(self, snapshots, searching):
        self.files.blockSignals(True)
        limited = False
        try:
            self.files.clear()
            for key, vault in self.vaults.items():
                names, directories, partial = snapshots.get(key, ([], [], False))
                limited |= partial
                expanded = self.expansions[key]
                root = Entry(self.files, [vault.root.name])
                root.setData(0, Qt.UserRole, '.')
                root.setData(0, Qt.UserRole + 1, True)
                root.setData(0, Qt.UserRole + 3, key)
                root.setExpanded(searching or '.' in expanded)
                folders = {'.': root}
                ancestors = set(directories)
                for name in [*names, *directories]:
                    ancestors.update(parent.as_posix() for parent in Path(name).parents if parent != Path('.'))
                for name in sorted(ancestors, key=lambda n: (n.count('/'), n.casefold())):
                    item = Entry(folders[Path(name).parent.as_posix()], [Path(name).name])
                    item.setData(0, Qt.UserRole, name)
                    item.setData(0, Qt.UserRole + 1, True)
                    item.setData(0, Qt.UserRole + 3, key)
                    item.setToolTip(0, name)
                    folders[name] = item
                    item.setExpanded(searching or name in expanded)
                    if not searching and name not in expanded:
                        item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
                for name in names:
                    item = Entry(folders[Path(name).parent.as_posix()], [Path(name).name])
                    item.setData(0, Qt.UserRole, name)
                    item.setData(0, Qt.UserRole + 3, key)
                    item.setToolTip(0, name)
                    if name == self.current and self.document_vault == vault:
                        self.files.setCurrentItem(item)
            self.sort_entries()
            self.refresh_icons()
            self.browser_hint.setText('Showing a limited set. Open a smaller folder as your vault to see more.' if limited else '')
            self.browser_hint.setVisible(limited)
        finally:
            self.files.blockSignals(False)

    def expand_folder(self, item):
        if not self.search.text().strip():
            self.expansions[item.data(0, Qt.UserRole + 3)].add(item.data(0, Qt.UserRole))
            QTimer.singleShot(0, self.refresh)

    def collapse_folder(self, item):
        if not self.search.text().strip():
            self.expansions[item.data(0, Qt.UserRole + 3)].discard(item.data(0, Qt.UserRole))

    def set_sort(self, mode):
        self.sort_mode = mode
        self.settings.setValue('browser/sort', mode)
        for action in self.sort_menu.actions():
            action.setChecked(action.text() == mode)
        if self.vault:
            self.sort_entries()

    def sort_entries(self):
        def sort(parent):
            for i in range(parent.childCount()):
                item = parent.child(i)
                name = item.data(0, Qt.UserRole)
                folder = bool(item.data(0, Qt.UserRole + 1))
                try:
                    modified = self.vaults[item.data(0, Qt.UserRole + 3)].path(name).stat().st_mtime
                except (OSError, ValueError):
                    modified = 0
                label = item.text(0).casefold()
                # Folder grouping is stable in every sort mode.
                if self.sort_mode == 'Name Z–A':
                    value = tuple(-ord(c) for c in label) + (1,)
                elif self.sort_mode == 'Last modified':
                    value = -modified
                elif self.sort_mode == 'Oldest modified':
                    value = modified
                else:
                    value = label
                item.setData(0, Qt.UserRole + 2, (0 if folder else 1, value, label))
                sort(item)
            parent.sortChildren(0, Qt.AscendingOrder)
        sort(self.files.invisibleRootItem())

    def folder_color_key(self, name, vault_key=None):
        vault_id = hashlib.sha256((vault_key or str(self.vault.root)).encode()).hexdigest()
        entry_id = hashlib.sha256(name.encode()).hexdigest()
        return f'browser/colors/{vault_id}/{entry_id}'

    def set_folder_color(self, name, color):
        key = self.folder_color_key(name)
        if color:
            self.settings.setValue(key, color)
        else:
            self.settings.remove(key)
        self.refresh_icons()

    def folder_menu(self, position):
        item = self.files.itemAt(position)
        menu = RoundedMenu(self)
        if item:
            self.files.setCurrentItem(item)
        menu.addAction(self.action_icon('New note'), 'New note', self.new_note)
        menu.addAction(self.action_icon('New text file'), 'New text file', self.new_text_file)
        menu.addAction(self.action_icon('New folder'), 'New folder', self.new_folder)
        if item and item.data(0, Qt.UserRole) == '.':
            key = item.data(0, Qt.UserRole + 3)
            menu.addAction(file_icon('close-vault', self.app.palette().color(QPalette.Text).name()), 'Close vault', lambda: self.close_vault(key))
        if item and item.data(0, Qt.UserRole) != '.':
            menu.addSeparator()
            menu.addAction(self.action_icon('Rename'), 'Rename…', self.rename_entry)
            menu.addAction(self.action_icon('Delete'), 'Delete…', self.delete_entry)
        if not item or not item.data(0, Qt.UserRole + 1):
            menu.exec(self.files.viewport().mapToGlobal(position))
            menu.deleteLater()
            return
        name = item.data(0, Qt.UserRole)
        menu.addSection('Folder color · only in Folio')
        for label, color in COLORS.items():
            action = menu.addAction(file_icon('folder', color or self.app.palette().color(QPalette.Text).name()), label)
            action.triggered.connect(lambda checked=False, value=color: self.set_folder_color(name, value))
        menu.exec(self.files.viewport().mapToGlobal(position))
        menu.deleteLater()

    def action_icon(self, label):
        kind = {'New note': 'markdown', 'New text file': 'text', 'New folder': 'folder',
                'Rename': 'rename', 'Delete': 'trash', 'Open another vault': 'vault', 'Attach file…': 'attach'}.get(label.rstrip('…'), 'file')
        if label.startswith('Attach'):
            kind = 'attach'
        return file_icon(kind, self.app.palette().color(QPalette.Text).name())

    def delete_entry(self):
        item = self.files.currentItem()
        if not item or not self.vault:
            return
        relative = item.data(0, Qt.UserRole)
        if relative == '.':
            return
        try:
            path = self.vault.path(relative)
            folder = bool(item.data(0, Qt.UserRole + 1))
            message = f'Move “{path.name}” to the Trash?'
            if folder:
                message += '\nThe folder and everything inside it will be moved.'
            if QMessageBox.question(self, 'Delete folder' if folder else 'Delete file',
                                    message, QMessageBox.Yes | QMessageBox.Cancel,
                                    QMessageBox.Cancel) != QMessageBox.Yes:
                return
            affected = self.document_vault == self.vault and self.current and (self.current == relative or self.current.startswith(relative + '/'))
            if affected and not self.save():
                return
            result = QFile.moveToTrash(str(path))
            # PySide versions expose either bool or (bool, trash_path).
            success = result[0] if isinstance(result, tuple) else result
            if not success:
                raise OSError('Could not move this item to the Trash. It has not been permanently deleted.')
            if affected:
                self.close_file()
            self.refresh()
        except (OSError, ValueError) as error:
            self.error(error)

    def refresh_icons(self):
        for action in self.create_menu.actions():
            action.setIcon(self.action_icon(action.text()))
        self.profile_settings_button.setIcon(file_icon('settings', self.app.palette().color(QPalette.Text).name()))
        self.files.setPalette(self.app.palette())
        color = self.app.palette().color(QPalette.Text).name()
        def visit(parent):
            for index in range(parent.childCount()):
                item = parent.child(index)
                kind = file_kind(item.data(0, Qt.UserRole), bool(item.data(0, Qt.UserRole + 1)))
                custom = self.settings.value(self.folder_color_key(item.data(0, Qt.UserRole), item.data(0, Qt.UserRole + 3)), '') if kind == 'folder' and self.vault else ''
                if item.data(0, Qt.UserRole) == '.':
                    kind = 'vault'
                    item.setToolTip(0, f'Main vault folder · {item.data(0, Qt.UserRole + 3)}')
                item.setIcon(0, file_icon(kind, custom or color))
                visit(item)
        visit(self.files.invisibleRootItem())

    def select_entry(self, item, previous):
        self.navigation_timer.stop()
        if item:
            self.activate_vault(item.data(0, Qt.UserRole + 3))
        if item and not item.data(0, Qt.UserRole + 1):
            if self.files.keyboard_navigation and Path(item.data(0, Qt.UserRole)).suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}:
                self.select_file(item.data(0, Qt.UserRole), asynchronous_image=True)
            elif self.files.keyboard_navigation:
                self.navigation_timer.start()
            else:
                self.select_file(item.data(0, Qt.UserRole))

    def open_selected_entry(self):
        item = self.files.currentItem()
        if item and not item.data(0, Qt.UserRole + 1):
            self.activate_vault(item.data(0, Qt.UserRole + 3))
            self.select_file(item.data(0, Qt.UserRole))

    def backlinks_finished(self, generation, links):
        self.backlink_jobs.pop(generation, None)
        if generation != self.backlink_generation or not self.current:
            return
        self.backlinks.setText('Linked from: ' + ', '.join(links) if links else
                               'No backlinks yet · Link here with [[' + Path(self.current).stem + ']]')

    def select_file(self, name, asynchronous_image=False):
        self.navigation_timer.stop()
        self.preview_timer.stop()
        if not name or (name == self.current and self.document_vault == self.vault):
            return
        if not self.save():
            return
        self.backlink_generation += 1
        try:
            path = self.vault.path(name)
            self.document_vault = self.vault
            if path.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}:
                self.image_preview.clear()
            if path.suffix.lower() in {'.md', '.txt', '.css', '.html', '.htm'}:
                text = self.vault.read(name)
                self.loading = True
                self.editor.setPlainText(text)
                self.loading = False
                self.current = name
                self.pages.setCurrentIndex(1)
                self.render_note()
                self.backlinks.clear()
                if name.endswith('.md'):
                    job = Backlinks(self.backlink_generation, self.document_vault, name)
                    job.signals.finished.connect(self.backlinks_finished)
                    self.backlink_jobs[self.backlink_generation] = job
                    QThreadPool.globalInstance().start(job)
            else:
                self.current = name
                self.pages.setCurrentIndex(2)
                self.backlinks.clear()
                self.file_preview.document().setBaseUrl(QUrl.fromLocalFile(str(self.vault.root) + '/'))
                url = html.escape(path.as_uri(), quote=True)
                if path.suffix.lower() == '.pdf':
                    self.pdf_document.close()
                    result = self.pdf_document.load(str(path))
                    if result != QPdfDocument.Error.None_:
                        raise ValueError('Unable to preview this PDF. It may be encrypted or damaged.')
                    self.pages.setCurrentIndex(3)
                elif path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}:
                    if asynchronous_image:
                        self.image_preview.request(path)
                    else:
                        self.image_preview.load(path)
                    self.pages.setCurrentWidget(self.image_preview)
                elif path.suffix.lower() in {'.txt', '.csv', '.json', '.py', '.log', '.yaml', '.toml'}:
                    self.file_preview.setPlainText(path.read_text(encoding='utf-8')[:500000])
                else:
                    self.file_preview.setHtml(f'<h2>{html.escape(path.name)}</h2><p>{path.stat().st_size:,} bytes</p><p><a href="{url}">Open in your default application</a></p>')
            self.close_button.show()
            self.title.setText(path.name)
            self.statusBar().showMessage(name)
        except (OSError, ValueError, UnicodeError) as error:
            self.loading = False
            self.error(error)

    def changed(self):
        if self.loading or not self.current:
            return
        self.dirty = True
        self.statusBar().showMessage('Unsaved changes…')
        self.preview_timer.start()
        self.timer.start()

    def render_note(self):
        self.preview_timer.stop()
        text = re.sub(r'\[\[([^\]]+)\]\]', lambda m: '[' + m[1].replace(']', '') + '](folio:' + quote(m[1], safe='') + ')', self.editor.toPlainText())
        self.preview.document().setBaseUrl(QUrl.fromLocalFile(str(self.document_vault.root) + '/'))
        if self.document_vault == self.vault and self.current and self.current.endswith('.md'):
            self.preview.setMarkdown(text)
        else:
            self.preview.setPlainText(self.editor.toPlainText())

    def save(self, *_):
        self.timer.stop()
        if not self.dirty or not self.current:
            return True
        try:
            self.document_vault.save(self.current, self.editor.toPlainText())
            self.dirty = False
            self.statusBar().showMessage('Saved on your device')
            return True
        except (OSError, ValueError) as error:
            self.error(error)
            return False

    def close_file(self):
        self.navigation_timer.stop()
        self.backlink_generation += 1
        if not self.save():
            return False
        self.preview_timer.stop()
        self.current = None
        self.document_vault = None
        self.loading = True
        self.editor.clear()
        self.loading = False
        self.preview.clear()
        self.file_preview.clear()
        self.image_preview.clear()
        self.pdf_document.close()
        self.pages.setCurrentIndex(0)
        self.title.setText('A home for your notes and files')
        self.backlinks.clear()
        self.close_button.hide()
        return True

    def selected_folder(self):
        item = self.files.currentItem()
        if item:
            self.activate_vault(item.data(0, Qt.UserRole + 3))
            name = item.data(0, Qt.UserRole)
            return name if item.data(0, Qt.UserRole + 1) else Path(name).parent.as_posix()
        return '.'

    def reveal_entry(self, name):
        if not self.search.text().strip():
            ancestors = {parent.as_posix() for parent in Path(name).parents}
            if not ancestors.issubset(self.expanded_paths):
                self.expanded_paths.update(ancestors)
                self.refresh()
        def visit(parent):
            for i in range(parent.childCount()):
                item = parent.child(i)
                if item.data(0, Qt.UserRole) == name and item.data(0, Qt.UserRole + 3) == str(self.vault.root):
                    ancestor = item.parent()
                    while ancestor:
                        ancestor.setExpanded(True)
                        ancestor = ancestor.parent()
                    self.files.setCurrentItem(item)
                    self.files.scrollToItem(item)
                    return True
                if visit(item):
                    return True
            return False
        visit(self.files.invisibleRootItem())

    def new_folder(self):
        self.new_entry(True)

    def new_text_file(self):
        self.new_entry(False)

    def new_entry(self, directory):
        if not self.vault:
            self.choose_vault()
        if not self.vault:
            return
        folder = self.selected_folder()
        label = 'folder' if directory else 'text file'
        name, ok = QInputDialog.getText(self, f'New {label}', f'Name (in {folder}):')
        if ok:
            try:
                if not name.strip():
                    raise ValueError('Enter a name.')
                if not directory and not Path(name).suffix:
                    name += '.txt'
                relative = self.vault.create_entry(name, folder, directory)
                self.search.clear()
                self.refresh()
                self.reveal_entry(relative)
            except (OSError, ValueError) as error:
                self.error(error)

    def rename_entry(self):
        item = self.files.currentItem()
        if not item or not self.save():
            return
        relative = item.data(0, Qt.UserRole)
        name, ok = QInputDialog.getText(self, 'Rename', 'New name (existing note links are not rewritten):', text=Path(relative).name)
        if ok and name != Path(relative).name:
            try:
                target = self.vault.rename(relative, name)
                if self.document_vault == self.vault and self.current and (self.current == relative or self.current.startswith(relative + '/')):
                    self.current = target + self.current[len(relative):]
                    self.title.setText(Path(self.current).name)
                self.refresh()
                self.reveal_entry(target)
            except (OSError, ValueError) as error:
                self.error(error)

    def new_note(self):
        if not self.vault:
            self.choose_vault()
        if not self.vault or not self.save():
            return
        title, accepted = QInputDialog.getText(self, 'New note', 'Note title:')
        if accepted:
            try:
                name = self.vault.create_note(title, self.selected_folder())
                self.search.clear()
                self.refresh()
                self.reveal_entry(name)
                self.select_file(name)
            except (OSError, ValueError) as error:
                self.error(error)

    def attach(self):
        if not self.vault:
            return
        source, _ = QFileDialog.getOpenFileName(self, 'Attach a file')
        if source:
            try:
                name = self.vault.attach(source)
                if self.document_vault == self.vault and self.current and self.current.endswith('.md'):
                    prefix = '!' if Path(name).suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp'} else ''
                    self.editor.insertPlainText(f'\n{prefix}[{Path(name).name}]({quote(name)})\n')
                self.refresh()
            except (OSError, ValueError) as error:
                self.error(error)

    def open_link(self, url):
        if self.document_vault:
            self.activate_vault(str(self.document_vault.root))
        if url.scheme() == 'folio':
            title = unquote(url.toString()[6:])
            name = self.vault.resolve_link(title)
            if name:
                self.select_file(name)
            else:
                self.statusBar().showMessage(f'No note named “{title}”. Use New note to create it.')
        elif url.isLocalFile() or not url.scheme():
            try:
                path = Path(url.toLocalFile()) if url.isLocalFile() else self.vault.path(unquote(url.path()))
                relative = path.resolve().relative_to(self.vault.root).as_posix()
                if relative == self.current or self.pages.currentIndex() == 2:
                    QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))
                else:
                    self.select_file(relative)
            except ValueError:
                self.error('This file is outside your vault.')
        elif url.scheme() in {'https', 'http', 'mailto'}:
            QDesktopServices.openUrl(url)

    def closeEvent(self, event):
        if self.save():
            self.navigation_timer.stop()
            self.backlink_generation += 1
            self.search_generation += 1
            for job in self.search_jobs.values():
                job.cancelled.set()
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Folio')
    app.setWindowIcon(app_icon(QSettings('Folio', 'Folio').value('appearance/icon', 'Editorial')))
    app.setStyle('Fusion')
    window = Window()
    window.show()
    return app.exec()
