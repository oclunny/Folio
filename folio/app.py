"""Native Qt desktop application. Run with python -m folio."""
import html
import logging
import hashlib
import json
from pathlib import Path
import sys
from urllib.parse import quote, unquote

from PySide6.QtCore import Qt, QSettings, QTimer, QUrl, QSize, QFile, QThreadPool, QSignalBlocker
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence, QPalette, QRegion, QTextCursor
from PySide6.QtPdf import QPdfDocument
from PySide6.QtPdfWidgets import QPdfView
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QPushButton,
    QLabel, QTreeWidget, QTreeWidgetItem, QPlainTextEdit, QTextBrowser, QSplitter,
    QInputDialog, QMessageBox, QStackedWidget, QMenu, QTabBar,
)
from .vault import Vault
from .search import Backlinks
from .image_preview import ImagePreview
from .video_preview import VideoPreview
from .productivity import FindReplace, QuickSwitcher, format_markdown
from .index import WIKI_LINK
from .watch import WorkspaceWatch, signature
from .welcome import Welcome
from .keybinds import BROWSER_COMMANDS, COMMANDS, load_bindings
from .launcher import sync_launcher_icon
from .icons import file_kind, file_icon, app_icon, VIDEO_EXTENSIONS
from .browser import Entry, EntryDelegate, COLORS, VaultTree
from .themes import DEFAULT_THEME, apply_theme
from .preferences import Preferences, avatar
from .file_picker import FilePicker as QFileDialog
from .controls import ScrollBar, RoundedMenu, FileTabStrip, InteractiveCursor


RECENT_LIMIT = 8


class Window(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle('Folio')
        self.resize(1200, 780)
        self.app = QApplication.instance()
        if not hasattr(self.app, 'folio_cursor_filter'):
            self.app.folio_cursor_filter = InteractiveCursor(self.app)
            self.app.installEventFilter(self.app.folio_cursor_filter)
        self.settings = QSettings('Folio', 'Folio')
        self.theme = apply_theme(QApplication.instance(), self.settings.value('theme', DEFAULT_THEME))
        self.vault = None
        self.vaults = {}
        self.document_vault = None
        self.document_signature = None
        self.external_conflict = False
        self.expansions = {}
        self.current = None
        self.navigation_timer = QTimer(self)
        self.navigation_timer.setSingleShot(True)
        self.navigation_timer.setInterval(110)
        self.navigation_timer.timeout.connect(self.open_selected_entry)
        self.backlink_generation = 0
        self.backlink_jobs = {}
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

        self.command_actions = {}
        callbacks = {'open_file': self.choose_file, 'open_vault': self.choose_vault,
                     'new_note': self.new_note, 'attach': self.attach, 'save': self.save,
                     'refresh': self.refresh, 'settings': self.show_settings,
                     'quick_switcher': self.quick_switcher, 'close_file': self.close_file,
                     'find_replace': self.open_find_replace, 'focus_browser': self.focus_browser,
                     'focus_editor': self.focus_editor, 'browser_activate': self.activate_browser_item,
                     'browser_rename': self.rename_entry, 'browser_delete': self.delete_entry,
                     'browser_menu': self.show_browser_item_menu}
        for key, (label, _) in COMMANDS.items():
            action = QAction(label, self)
            action.triggered.connect(callbacks[key])
            if key in BROWSER_COMMANDS:
                action.setShortcutContext(Qt.WidgetShortcut)
                action.setAutoRepeat(False)
            else:
                self.addAction(action)
            self.command_actions[key] = action

        sidebar = QWidget()
        sidebar.setObjectName('sidebar')
        sidebar.setMinimumWidth(230)
        side = QVBoxLayout(sidebar)
        side.setContentsMargins(16, 22, 16, 16)
        side.setSpacing(12)
        brand_row = QHBoxLayout()
        brand_row.setContentsMargins(0, 0, 0, 0)
        brand_row.setSpacing(0)
        self.brand_icon = QLabel()
        self.brand_icon.setFixedHeight(54)
        self.brand_icon.setAlignment(Qt.AlignCenter)
        self.brand_icon.setAccessibleName('Folio app icon')
        brand_row.addWidget(self.brand_icon)
        brand = QLabel('olio')
        brand.setIndent(0)
        brand.setMargin(0)
        brand.setObjectName('brand')
        brand_row.addWidget(brand)
        brand_row.addStretch()
        side.addLayout(brand_row)
        self.vault_card = QWidget()
        self.vault_card.setObjectName('activeVault')
        vault_info = QVBoxLayout(self.vault_card)
        vault_info.setContentsMargins(12, 8, 12, 9)
        vault_info.setSpacing(3)
        vault_caption = QLabel('ACTIVE VAULT')
        vault_caption.setObjectName('activeVaultCaption')
        vault_info.addWidget(vault_caption)
        self.vault_label = QLabel('No vault open')
        self.vault_label.setObjectName('activeVaultName')
        self.vault_label.setTextFormat(Qt.PlainText)
        self.vault_label.setWordWrap(True)
        vault_info.addWidget(self.vault_label)
        side.addWidget(self.vault_card)
        self.quick_switch_button = QPushButton('Quick switcher')
        self.quick_switch_button.setObjectName('quickSwitcherButton')
        self.quick_switch_button.setIconSize(QSize(19, 19))
        self.quick_switch_button.setAccessibleName('Quick switcher')
        self.quick_switch_button.clicked.connect(self.quick_switcher)
        side.addWidget(self.quick_switch_button)
        shortcuts = QHBoxLayout()
        self.sidebar_icons = {}
        for label, kind, icon in [('Favorites', 'favorites', 'star'), ('Recent', 'recent', 'recent')]:
            button = QPushButton(label)
            button.setIconSize(QSize(16, 16))
            self.sidebar_icons[icon] = button
            button.setToolTip(label)
            button.clicked.connect(lambda checked=False, name=kind: self.reference_menu(name))
            shortcuts.addWidget(button, 1)
        side.addLayout(shortcuts)
        organize_row = QHBoxLayout()
        organize_row.setContentsMargins(0, 0, 0, 0)
        organize_row.setSpacing(6)
        section = QLabel('VAULT')
        section.setObjectName('muted')
        self.vault_section_icon = QLabel()
        self.vault_section_icon.setFixedSize(16, 16)
        organize_row.addWidget(self.vault_section_icon)
        organize_row.addWidget(section)
        create = QPushButton('+')
        create.setObjectName('vaultAction')
        create.setFixedSize(28, 28)
        create.setToolTip('Create in the selected folder')
        create.setAccessibleName('Create note, file or folder')
        create_menu = RoundedMenu(create)
        self.create_menu = create_menu
        for label, callback in [('New note', self.new_note), ('New text file', self.new_text_file), ('New folder', self.new_folder), ('Attach file…', self.attach), ('Open file…', self.choose_file), ('Open another vault…', self.choose_vault)]:
            create_menu.addAction(self.action_icon(label), label, callback)
        create.setMenu(create_menu)
        organize_row.addWidget(create)
        self.vault_toggle = QPushButton()
        self.vault_toggle.setObjectName('vaultAction')
        self.vault_toggle.setFixedSize(28, 28)
        self.vault_toggle.setIconSize(QSize(18, 18))
        self.vault_toggle.clicked.connect(self.toggle_vault_roots)
        organize_row.addWidget(self.vault_toggle)
        organize_row.addStretch()
        organize = QPushButton('Organize')
        organize.setObjectName('organizeButton')
        organize.setIconSize(QSize(16, 16))
        self.sidebar_icons['sort'] = organize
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
        self.files.setDragEnabled(True)
        self.files.setAcceptDrops(True)
        self.files.setDropIndicatorShown(True)
        self.files.dropped.connect(self.drop_entries)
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
        for key in BROWSER_COMMANDS:
            self.files.addAction(self.command_actions[key])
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
        self.title = QLabel()
        self.title.hide()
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
        self.favorite_button = QPushButton()
        self.favorite_button.setObjectName('closeFile')
        self.favorite_button.setIconSize(QSize(18, 18))
        self.favorite_button.setToolTip('Favorite this file')
        self.favorite_button.setFixedSize(30, 30)
        self.favorite_button.clicked.connect(self.toggle_current_favorite)
        self.favorite_button.hide()
        self.find_button = QPushButton('Find')
        self.find_button.clicked.connect(self.open_find_replace)
        self.find_button.hide()
        title_row.addWidget(self.find_button)
        title_row.addWidget(self.favorite_button)
        title_row.addWidget(self.close_button)
        self.tab_strip = FileTabStrip()
        self.tabs = self.tab_strip.bar
        self.tabs.setObjectName('fileTabs')
        self.tabs.setDrawBase(False)
        self.tabs.setMovable(True)
        self.tabs.setExpanding(False)
        self.tabs.currentChanged.connect(self.activate_tab)
        self.tab_strip.hide()
        self.tab_positions = {}
        layout.addWidget(self.tab_strip)
        layout.addLayout(title_row)
        self.pages = QStackedWidget()
        self.pages.addWidget(Welcome(self.choose_vault, self.choose_file))
        self.pages.currentChanged.connect(lambda index: self.title.setVisible(index > 0))
        self.editor = QPlainTextEdit()
        self.editor.setPlaceholderText('Write something worth keeping…')
        self.editor.textChanged.connect(self.changed)
        self.find_replace = FindReplace(self.editor)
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
        self.format_bar = QWidget()
        format_layout = QHBoxLayout(self.format_bar)
        format_layout.setContentsMargins(0, 0, 0, 0)
        format_layout.setSpacing(5)
        self.format_tools = {}
        for label, command in [('Heading 2', 'heading'), ('Bold', 'bold'), ('Italic', 'italic'),
                               ('Inline code', 'code'), ('Insert link', 'link'), ('Bulleted list', 'list'),
                               ('Task list', 'task'), ('Block quote', 'quote')]:
            tool = QPushButton()
            tool.setObjectName('markdownTool')
            tool.setFixedSize(34, 34)
            tool.setIconSize(QSize(18, 18))
            tool.setToolTip(label)
            tool.setAccessibleName(label)
            tool.clicked.connect(lambda checked=False, cmd=command: format_markdown(self.editor, cmd))
            format_layout.addWidget(tool)
            self.format_tools[command] = tool
        format_layout.addStretch()
        self.format_bar.hide()
        layout.addWidget(self.format_bar)
        layout.addWidget(self.find_replace)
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
        self.video_preview = None
        layout.addWidget(self.pages)
        self.backlinks = QLabel('')
        self.backlinks.setObjectName('muted')
        self.backlinks.setWordWrap(True)
        self.backlinks.setOpenExternalLinks(False)
        self.backlinks.linkActivated.connect(self.open_backlink)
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
        self.workspace_watch = WorkspaceWatch(self)
        self.apply_preferences()
        active_vault = self.settings.value('vault', '')
        previous = self.settings.value('vaults', None)
        if previous is None:
            previous = [self.settings.value('vault', '')]
        if isinstance(previous, str):
            previous = [previous]
        if self.settings.value('vault/restore', True, type=bool):
            saved_expansions = self.settings.value('vault/expanded', {})
            if not isinstance(saved_expansions, dict):
                saved_expansions = {}
            for folder in previous:
                if folder and Path(folder).is_dir():
                    self.load_vault(folder, expanded=saved_expansions.get(folder))
            if active_vault in self.vaults:
                self.activate_vault(active_vault)
                self.reveal_entry('.')
        if self.vaults and self.settings.value('session/restore', False, type=bool):
            QTimer.singleShot(0, self.restore_session)

    def update_brand_icon(self):
        # The wordmark always uses the original F, cropped to its visible
        # bounds so transparent icon padding does not split the word.
        original = app_icon('Editorial').pixmap(128, 128)
        bounds = QRegion(original.mask()).boundingRect()
        letter = original.copy(bounds).scaledToHeight(34, Qt.SmoothTransformation)
        self.brand_icon.setFixedWidth(letter.width())
        self.brand_icon.setPixmap(letter)

    def shortcut_label(self, key):
        return self.command_actions[key].shortcut().toString(QKeySequence.NativeText)

    def apply_shortcuts(self):
        for key, binding in load_bindings(self.settings).items():
            action = self.command_actions[key]
            if key in BROWSER_COMMANDS and binding in {'Return', 'Enter', 'Num+Enter'}:
                action.setShortcuts([QKeySequence(name) for name in ('Return', 'Enter', 'Num+Enter')])
            else:
                action.setShortcut(QKeySequence(binding))
        self.close_button.setToolTip('Close file' + (' · '+self.shortcut_label('close_file') if self.shortcut_label('close_file') else ''))
        shortcut = self.shortcut_label('find_replace')
        self.find_button.setToolTip('Find and replace' + (f' · {shortcut}' if shortcut else ''))
        shortcut = self.shortcut_label('quick_switcher')
        self.quick_switch_button.setText('Quick switcher' + (f'\n{shortcut}' if shortcut else ''))
        self.quick_switch_button.setToolTip('Search notes and files across your open vaults')

    def open_find_replace(self):
        if self.pages.currentWidget() == self.note_split:
            self.find_replace.open()

    def quick_switcher(self):
        dialog = QuickSwitcher(self)
        dialog.exec()
        dialog.deleteLater()

    def references(self, kind):
        try:
            entries = json.loads(self.settings.value('library/'+kind, '[]'))
            if not isinstance(entries, list):
                return []
            return entries[:RECENT_LIMIT] if kind == 'recent' else entries
        except (ValueError, TypeError):
            return []

    def record_recent(self, key, name):
        entries = [entry for entry in self.references('recent') if entry != [key, name]]
        self.settings.setValue('library/recent', json.dumps(([[key, name]] + entries)[:RECENT_LIMIT]))

    def open_reference(self, key, name):
        try:
            if key not in self.vaults:
                self.load_vault(key)
            self.activate_vault(key)
            if not self.vault or str(self.vault.root) != key:
                return
            if not self.vault.path(name).is_file():
                raise ValueError('This file no longer exists.')
            self.reveal_entry(name)
            self.select_file(name, asynchronous_image=True)
        except (OSError, ValueError) as error:
            self.error(error)

    def reference_menu(self, kind):
        menu = RoundedMenu(self)
        entries = self.references(kind)
        if not entries:
            menu.addAction('No '+kind+' yet').setEnabled(False)
        if kind == 'recent':
            menu.setObjectName('recentMenu')
            menu.setToolTipsVisible(True)
        color = self.app.palette().color(QPalette.Text).name()
        for key, name in entries:
            path = Path(name)
            label = f'{name} · {Path(key).name}'
            if kind == 'recent':
                metrics = menu.fontMetrics()
                filename = metrics.elidedText(path.name, Qt.ElideMiddle, 200)
                location = metrics.elidedText(str(Path(Path(key).name) / path.parent), Qt.ElideMiddle, 125)
                label = f'{filename}  ·  {location}'
            action = menu.addAction(file_icon(file_kind(name), color), label.replace('&', '&&'))
            if kind == 'recent':
                action.setToolTip(str(Path(key) / name))
            action.triggered.connect(lambda checked=False, k=key, n=name: self.open_reference(k, n))
        from PySide6.QtGui import QCursor
        menu.exec(QCursor.pos())
        menu.deleteLater()

    def update_favorite_button(self):
        favorite = self.current and self.document_vault and [str(self.document_vault.root), self.current] in self.references('favorites')
        self.favorite_button.setIcon(file_icon('star-filled' if favorite else 'star', self.app.palette().color(QPalette.Highlight if favorite else QPalette.Text).name()))
        self.favorite_button.setProperty('favorite', bool(favorite))
        self.favorite_button.setToolTip('Remove from favorites' if favorite else 'Add to favorites')

    def toggle_current_favorite(self):
        if not self.current or not self.document_vault:
            return
        entry = [str(self.document_vault.root), self.current]
        entries = self.references('favorites')
        if entry in entries:
            entries.remove(entry)
        else:
            entries.append(entry)
        self.settings.setValue('library/favorites', json.dumps(entries))
        self.update_favorite_button()

    def open_backlink(self, name):
        if self.document_vault:
            self.open_reference(str(self.document_vault.root), unquote(name))

    def drop_entries(self, mime, item):
        if not self.vault:
            return
        key = item.data(0, Qt.UserRole+3) if item else str(self.vault.root)
        self.activate_vault(key)
        folder = item.data(0, Qt.UserRole) if item else '.'
        if item and not item.data(0, Qt.UserRole+1):
            folder = Path(folder).parent.as_posix()
        if not self.save():
            return
        try:
            if mime.hasFormat('application/x-folio-entry'):
                source_key, relative = json.loads(bytes(mime.data('application/x-folio-entry')))
                if source_key != key:
                    raise ValueError('Move entries within a vault. To copy a file between vaults, drag it from your file manager.')
                expected = (Path(folder) / Path(relative).name).as_posix()
                if relative == expected or expected.startswith(relative + '/'):
                    raise ValueError('Choose a different destination folder.')
                updates = list(self.vault.wiki_link_updates(relative, expected))
                target = self.vault.move_entry(relative, folder)
                self.relocate_references(key, relative, target)
                self.offer_link_updates(updates)
            else:
                for url in mime.urls():
                    if not url.isLocalFile():
                        raise ValueError('Drop local files only.')
                    self.vault.import_file(url.toLocalFile(), folder)
            self.expanded_paths.add(folder)
            self.refresh()
            self.workspace_watch.sync()
        except (OSError, ValueError) as error:
            self.refresh()
            self.error(error)

    def relocate_references(self, key, old, new):
        def renamed(name):
            return new+name[len(old):] if name == old or name.startswith(old+'/') else name
        if self.current and self.document_vault and str(self.document_vault.root) == key:
            self.current = renamed(self.current)
            self.document_signature = signature(self.document_vault.path(self.current))
            self.title.setText(Path(self.current).name)
        for index in range(self.tabs.count()):
            vault_key, name = self.tabs.tabData(index)
            if vault_key == key and renamed(name) != name:
                new_key = (key, renamed(name))
                state = self.tab_positions.pop((key, name), None)
                if state is not None:
                    self.tab_positions[new_key] = state
                self.tabs.setTabData(index, new_key)
                self.update_tab_label(index, new_key)
        for kind in ['favorites', 'recent']:
            entries = [[vault, renamed(name) if vault == key else name] for vault, name in self.references(kind)]
            self.settings.setValue('library/'+kind, json.dumps(entries))
        expanded = self.expansions[key]
        self.expansions[key] = {renamed(name) for name in expanded}
        self.expanded_paths = self.expansions[str(self.vault.root)]

    def offer_link_updates(self, updates):
        rewritten = False
        if updates and QMessageBox.question(
                self, 'Update wiki links?',
                f'Update wiki links in {len(updates)} note(s) to keep them pointing to the same files?',
                QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes) == QMessageBox.Yes:
            failed = self.vault.apply_wiki_link_updates(updates)
            rewritten = any(name == self.current and name not in failed for name, _, _ in updates)
            if failed:
                self.error('These notes could not be updated:\n' + '\n'.join(failed))
        if self.current and self.document_vault == self.vault and self.current.lower().endswith('.md'):
            if rewritten:
                self.workspace_watch.changed()
            else:
                self.refresh_backlinks()

    def show_settings(self):
        dialog = Preferences(self)
        dialog.exec()
        dialog.deleteLater()

    def apply_app_icon(self, icon_name):
        icon = app_icon(icon_name)
        self.app.setWindowIcon(icon)
        self.setWindowIcon(icon)
        try:
            sync_launcher_icon(icon_name)
        except OSError as error:
            logging.warning('Could not update the Folio launcher icon: %s', error)

    def apply_preferences(self):
        self.apply_shortcuts()
        settings = self.settings
        self.apply_app_icon(settings.value('appearance/icon', 'Editorial'))
        self.update_brand_icon()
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

    def choose_file(self):
        videos = ' '.join(f'*{suffix}' for suffix in sorted(VIDEO_EXTENSIONS))
        filename, _ = QFileDialog.getOpenFileName(self, 'Open file',
            str(self.vault.root) if self.vault else '',
            'All files (*);;Notes (*.md *.txt);;Images (*.png *.jpg *.jpeg *.webp *.gif *.bmp);;'
            f'PDF documents (*.pdf);;Videos ({videos})')
        if filename:
            self.open_file_path(filename)

    def open_file_path(self, filename):
        try:
            path = Path(filename).expanduser().resolve()
            if not path.is_file():
                raise ValueError('Choose an existing file.')
            if not self.save():
                return
            # Reuse the closest open vault; otherwise add only the file's
            # immediate parent, which is browsed lazily like other vaults.
            matches = [key for key in self.vaults if path.is_relative_to(Path(key))]
            if matches:
                self.activate_vault(max(matches, key=lambda key: len(Path(key).parts)))
            else:
                self.load_vault(path.parent)
            self.open_reference(str(self.vault.root), path.relative_to(self.vault.root).as_posix())
        except (OSError, ValueError) as error:
            self.error(error)

    def choose_vault(self):
        folder = QFileDialog.getExistingDirectory(self, 'Choose a vault folder')
        if folder and self.save():
            self.load_vault(folder)

    def remember_vaults(self):
        self.settings.setValue('vaults', list(self.vaults))
        self.settings.setValue('vault', str(self.vault.root) if self.vault else '')
        self.vault_label.setText((self.vault.root.name or str(self.vault.root)) if self.vault else 'No vault open')
        self.vault_card.setToolTip(str(self.vault.root) if self.vault else '')
        self.vault_label.setAccessibleName(f'Active vault: {self.vault_label.text()}')

    def activate_vault(self, key):
        if key in self.vaults and self.vault is not self.vaults[key]:
            self.vault = self.vaults[key]
            self.expanded_paths = self.expansions[key]
            self.remember_vaults()

    def load_vault(self, folder, *, expanded=None):
        try:
            candidate = Vault(folder)
            key = str(candidate.root)
            if key not in self.vaults:
                self.vaults[key] = candidate
                self.expansions[key] = ({name for name in expanded if isinstance(name, str)}
                                        if isinstance(expanded, list) else {'.'})
            self.activate_vault(key)
            self.refresh()
            self.reveal_entry('.')
        except (OSError, ValueError) as error:
            self.error(error)

    def close_vault(self, key=None):
        key = key or (str(self.vault.root) if self.vault else None)
        if key not in self.vaults:
            return
        if self.document_vault and str(self.document_vault.root) == key and not self.close_file(show_next=False):
            return
        self.remove_tabs(key)
        del self.vaults[key]
        self.expansions.pop(key, None)
        if self.vault and str(self.vault.root) == key:
            self.vault = None
            if self.vaults:
                self.activate_vault(next(iter(self.vaults)))
            else:
                self.expanded_paths = set()
        self.remember_vaults()
        if not self.current and self.tabs.count():
            self.activate_tab(self.tabs.currentIndex())
        self.refresh()

    def refresh(self, *_):
        if not self.vaults:
            self.files.clear()
            self.browser_hint.hide()
            self.update_vault_toggle()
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
        self.populate_workspace(snapshots)

    def populate_workspace(self, snapshots):
        scrollbar = self.files.verticalScrollBar()
        scroll_position = scrollbar.value()
        selected = self.files.currentItem()
        selection = ((selected.data(0, Qt.UserRole + 3), selected.data(0, Qt.UserRole))
                     if selected is not None else self.active_tab_key())
        restored_selection = None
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
                root.setExpanded('.' in expanded)
                if selection == (key, '.'):
                    restored_selection = root
                folders = {'.': root}
                for name in sorted(directories, key=lambda n: (n.count('/'), n.casefold())):
                    item = Entry(folders[Path(name).parent.as_posix()], [Path(name).name])
                    item.setData(0, Qt.UserRole, name)
                    item.setData(0, Qt.UserRole + 1, True)
                    item.setData(0, Qt.UserRole + 3, key)
                    item.setToolTip(0, name)
                    folders[name] = item
                    if selection == (key, name):
                        restored_selection = item
                    item.setExpanded(name in expanded)
                    if name not in expanded:
                        item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
                for name in names:
                    item = Entry(folders[Path(name).parent.as_posix()], [Path(name).name])
                    item.setData(0, Qt.UserRole, name)
                    item.setData(0, Qt.UserRole + 3, key)
                    item.setToolTip(0, name)
                    if selection == (key, name):
                        restored_selection = item
            self.sort_entries()
            if restored_selection is not None:
                self.files.setCurrentItem(restored_selection)
            self.refresh_icons()
            self.workspace_watch.sync()
            self.browser_hint.setText('Showing a limited set. Open a smaller folder as your vault to see more.')
            self.browser_hint.setVisible(limited)
            # Reselecting the current file can scroll the rebuilt tree.
            self.files.doItemsLayout()
            scrollbar.setValue(scroll_position)
        finally:
            self.files.blockSignals(False)

    def expand_folder(self, item):
        self.expansions[item.data(0, Qt.UserRole + 3)].add(item.data(0, Qt.UserRole))
        self.update_vault_toggle()
        QTimer.singleShot(0, self.refresh)

    def collapse_folder(self, item):
        self.expansions[item.data(0, Qt.UserRole + 3)].discard(item.data(0, Qt.UserRole))
        self.update_vault_toggle()

    def all_vault_roots_expanded(self):
        return bool(self.expansions) and all('.' in folders for folders in self.expansions.values())

    def toggle_vault_roots(self):
        collapse = self.all_vault_roots_expanded()
        for folders in self.expansions.values():
            if collapse:
                folders.discard('.')
            else:
                folders.add('.')
        self.refresh()

    def update_vault_toggle(self):
        collapse = self.all_vault_roots_expanded()
        label = 'Collapse all vaults' if collapse else 'Expand all vaults'
        icon = 'collapse-vaults' if collapse else 'expand-vaults'
        self.vault_toggle.setEnabled(bool(self.vaults))
        self.vault_toggle.setToolTip(label)
        self.vault_toggle.setAccessibleName(label)
        self.vault_toggle.setIcon(file_icon(icon, self.app.palette().color(QPalette.Text).name()))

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
                'Open file': 'file', 'Rename': 'rename', 'Delete': 'trash', 'Open another vault': 'vault', 'Attach file…': 'attach'}.get(label.rstrip('…'), 'file')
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
            key = str(self.vault.root)
            if affected:
                self.close_file(show_next=False)
            self.remove_tabs(key, relative)
            if affected and self.tabs.count():
                self.activate_tab(self.tabs.currentIndex())
            for kind in ['favorites', 'recent']:
                entries = [[k, n] for k, n in self.references(kind) if not (k == key and (n == relative or n.startswith(relative+'/')))]
                self.settings.setValue('library/'+kind, json.dumps(entries))
            self.refresh()
        except (OSError, ValueError) as error:
            self.error(error)

    def refresh_icons(self):
        self.update_favorite_button()
        self.update_vault_toggle()
        for index in range(self.tabs.count()):
            self.update_tab_label(index, self.tabs.tabData(index))
        for action in self.create_menu.actions():
            action.setIcon(self.action_icon(action.text()))
        palette = self.app.palette()
        color = palette.color(QPalette.Text).name()
        self.profile_settings_button.setIcon(file_icon('settings', color))
        self.files.setPalette(palette)
        for kind, button in self.sidebar_icons.items():
            button.setIcon(file_icon(kind, color))
        vault_icon = file_icon('vault', palette.color(QPalette.PlaceholderText).name())
        self.vault_section_icon.setPixmap(vault_icon.pixmap(QSize(16, 16), self.devicePixelRatioF()))
        self.quick_switch_button.setIcon(file_icon('search', palette.color(QPalette.HighlightedText).name()))
        for command, tool in self.format_tools.items():
            tool.setIcon(file_icon('format-'+command, color))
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

    def focus_browser(self):
        self.files.setFocus()
        if self.files.currentItem() is None and self.files.topLevelItemCount():
            self.files.setCurrentItem(self.files.topLevelItem(0))

    def focus_editor(self):
        if self.pages.currentWidget() == self.note_split:
            self.editor.setFocus()

    def activate_browser_item(self):
        item = self.files.currentItem()
        if item and item.data(0, Qt.UserRole + 1):
            item.setExpanded(not item.isExpanded())
        else:
            self.open_selected_entry()

    def show_browser_item_menu(self):
        item = self.files.currentItem()
        if item:
            self.files.scrollToItem(item)
            self.folder_menu(self.files.visualItemRect(item).center())

    def open_selected_entry(self):
        item = self.files.currentItem()
        if item and not item.data(0, Qt.UserRole + 1):
            self.activate_vault(item.data(0, Qt.UserRole + 3))
            self.select_file(item.data(0, Qt.UserRole))

    def refresh_backlinks(self):
        self.backlink_generation += 1
        for job in self.backlink_jobs.values():
            job.cancelled.set()
        job = Backlinks(self.backlink_generation, self.document_vault, self.current)
        job.signals.finished.connect(self.backlinks_finished)
        self.backlink_jobs[self.backlink_generation] = job
        QThreadPool.globalInstance().start(job)

    def backlinks_finished(self, generation, links):
        self.backlink_jobs.pop(generation, None)
        if generation != self.backlink_generation or not self.current:
            return
        self.backlinks.setText('Linked from: ' + ' · '.join(f'<a href="{quote(name, safe=chr(47))}">{html.escape(Path(name).stem)}</a>' for name in links) if links else
                               'No backlinks yet · Link here with [[' + html.escape(Path(self.current).stem) + ']]')

    def active_tab_key(self):
        if self.document_vault and self.current:
            return str(self.document_vault.root), self.current
        return None

    def tab_index(self, key):
        for index in range(self.tabs.count()):
            if tuple(self.tabs.tabData(index)) == key:
                return index
        return -1

    def update_tab_label(self, index, key):
        name = Path(key[1]).name
        label = self.tabs.fontMetrics().elidedText(name, Qt.ElideMiddle, 130)
        self.tabs.setTabText(index, label)
        self.tabs.setTabToolTip(index, str(Path(key[0]) / key[1]))
        self.tabs.setTabIcon(index, file_icon(file_kind(name), self.app.palette().color(QPalette.Text).name()))

    def ensure_file_tab(self, key):
        index = self.tab_index(key)
        if index < 0:
            index = self.tabs.addTab('')
            self.tabs.setTabData(index, key)
            self.update_tab_label(index, key)
            close = QPushButton('×')
            close.setObjectName('tabClose')
            close.setFixedSize(18, 18)
            close.setFocusPolicy(Qt.NoFocus)
            close.setAccessibleName('Close tab')
            close.clicked.connect(self.close_tab_button)
            slot = QWidget()
            slot.setObjectName('tabCloseSlot')
            slot.setFixedSize(26, 18)
            slot_layout = QHBoxLayout(slot)
            slot_layout.setContentsMargins(0, 0, 8, 0)
            slot_layout.addWidget(close)
            self.tabs.setTabButton(index, QTabBar.RightSide, slot)
        return index

    def focus_file_tab(self, key):
        with QSignalBlocker(self.tabs):
            self.tabs.setCurrentIndex(self.ensure_file_tab(key))
        self.tab_strip.queue_reveal()
        self.tab_strip.show()

    def save_session(self):
        if not self.settings.value('session/restore', False, type=bool):
            self.settings.remove('session/workspace')
            return
        self.remember_tab_position()
        tabs = []
        for index in range(self.tabs.count()):
            key = tuple(self.tabs.tabData(index))
            position = self.tab_positions.get(key)
            if isinstance(position, tuple):
                position = list(position)
            tabs.append([*key, position])
        active = self.active_tab_key()
        self.settings.setValue('session/workspace', {
            'tabs': tabs,
            'active': list(active) if active else [],
        })

    def restore_session(self):
        if self.tabs.count():
            return
        session = self.settings.value('session/workspace', {})
        if not isinstance(session, dict):
            return
        tabs = session.get('tabs', [])
        if not isinstance(tabs, list):
            return
        with QSignalBlocker(self.tabs):
            for entry in tabs:
                if not isinstance(entry, list) or len(entry) != 3:
                    continue
                vault_key, name, position = entry
                if not isinstance(vault_key, str) or not isinstance(name, str):
                    continue
                vault = self.vaults.get(vault_key)
                try:
                    if vault is None or not vault.path(name).is_file():
                        continue
                except (OSError, ValueError):
                    continue
                key = (vault_key, name)
                if isinstance(position, (int, list)):
                    self.tab_positions[key] = position
                self.ensure_file_tab(key)
        if self.tabs.count():
            active = session.get('active', [])
            index = self.tab_index(tuple(active)) if isinstance(active, list) else -1
            self.activate_tab(max(index, 0), reveal=False)

    def activate_tab(self, index, *, reveal=True):
        while index >= 0:
            key = tuple(self.tabs.tabData(index))
            vault = self.vaults.get(key[0])
            try:
                available = vault is not None and vault.path(key[1]).is_file()
            except (OSError, ValueError):
                available = False
            if available:
                self.activate_vault(key[0])
                self.select_file(key[1], asynchronous_image=True)
                if reveal and self.active_tab_key() == key:
                    with QSignalBlocker(self.files):
                        self.reveal_entry(key[1])
                break
            self.remove_tabs(*key)
            if self.current:
                break
            index = self.tabs.currentIndex()
        # A failed save or open keeps the previous document selected.
        with QSignalBlocker(self.tabs):
            self.tabs.setCurrentIndex(self.tab_index(self.active_tab_key()))

    def remember_tab_position(self):
        key = self.active_tab_key()
        if not key:
            return
        page = self.pages.currentWidget()
        if page == self.note_split:
            cursor = self.editor.textCursor()
            self.tab_positions[key] = (cursor.anchor(), cursor.position(),
                self.editor.verticalScrollBar().value(), self.editor.horizontalScrollBar().value(),
                self.preview.verticalScrollBar().value(), self.preview.horizontalScrollBar().value())
        elif page == self.pdf_view:
            navigator = self.pdf_view.pageNavigator()
            self.tab_positions[key] = (navigator.currentPage(), navigator.currentLocation(), navigator.currentZoom())
        elif page == self.image_preview and self.image_preview.path:
            self.tab_positions[key] = (self.image_preview.canvas.zoom, self.image_preview.canvas.offset)
        elif page == self.video_preview:
            self.tab_positions[key] = self.video_preview.position()
        elif page == self.file_preview:
            self.tab_positions[key] = (page.verticalScrollBar().value(), page.horizontalScrollBar().value())

    def restore_tab_position(self, key):
        state = self.tab_positions.get(key)
        if not state:
            return
        page = self.pages.currentWidget()
        if page == self.note_split:
            anchor, position, editor_y, editor_x, preview_y, preview_x = state
            cursor = self.editor.textCursor()
            end = self.editor.document().characterCount() - 1
            cursor.setPosition(min(anchor, end))
            cursor.setPosition(min(position, end), QTextCursor.KeepAnchor)
            self.editor.setTextCursor(cursor)
            self.editor.verticalScrollBar().setValue(editor_y)
            self.editor.horizontalScrollBar().setValue(editor_x)
            self.preview.verticalScrollBar().setValue(preview_y)
            self.preview.horizontalScrollBar().setValue(preview_x)
        elif page == self.pdf_view:
            number, location, zoom = state
            self.pdf_view.pageNavigator().jump(max(0, min(number, self.pdf_document.pageCount()-1)), location, zoom)
        elif page == self.file_preview:
            y, x = state
            page.verticalScrollBar().setValue(y)
            page.horizontalScrollBar().setValue(x)

    def remove_tabs(self, vault_key, relative=None):
        with QSignalBlocker(self.tabs):
            for index in reversed(range(self.tabs.count())):
                key, name = self.tabs.tabData(index)
                if key == vault_key and (relative is None or name == relative or name.startswith(relative+'/')):
                    self.tab_positions.pop((key, name), None)
                    self.tabs.removeTab(index)
        self.tab_strip.setVisible(self.tabs.count() > 0)

    def close_tab_button(self):
        slot = self.sender().parentWidget()
        for index in range(self.tabs.count()):
            if self.tabs.tabButton(index, QTabBar.RightSide) is slot:
                self.close_tab(index)
                return

    def close_tab(self, index):
        if not 0 <= index < self.tabs.count():
            return
        key = tuple(self.tabs.tabData(index))
        if key == self.active_tab_key():
            self.close_file()
            return
        self.tab_positions.pop(key, None)
        with QSignalBlocker(self.tabs):
            self.tabs.removeTab(index)

    def select_file(self, name, asynchronous_image=False):
        self.navigation_timer.stop()
        self.preview_timer.stop()
        if not name or (name == self.current and self.document_vault == self.vault):
            return
        if not self.save():
            return
        self.remember_tab_position()
        self.backlink_generation += 1
        for job in self.backlink_jobs.values():
            job.cancelled.set()
        try:
            path = self.vault.path(name)
            if not path.is_file():
                raise ValueError('This file no longer exists.')
            tab_key = (str(self.vault.root), name)
            suffix = path.suffix.lower()
            editable = suffix in {'.md', '.txt', '.css', '.html', '.htm'}
            plain_preview = suffix in {'.csv', '.json', '.py', '.log', '.yaml', '.toml'}
            if editable:
                text = self.vault.read(name)
            elif plain_preview:
                text = path.read_text(encoding='utf-8')[:500000]
            self.document_vault = self.vault
            if not editable:
                self.find_replace.hide()
            if self.video_preview is not None and suffix not in VIDEO_EXTENSIONS:
                self.video_preview.suspend()
            if path.suffix.lower() not in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}:
                self.image_preview.clear()
            if editable:
                self.loading = True
                self.editor.setPlainText(text)
                self.loading = False
                self.current = name
                self.pages.setCurrentIndex(1)
                self.render_note()
                self.backlinks.clear()
                if suffix == '.md':
                    self.refresh_backlinks()
            else:
                self.current = name
                self.pages.setCurrentIndex(2)
                self.backlinks.clear()
                self.file_preview.document().setBaseUrl(QUrl.fromLocalFile(str(self.vault.root) + '/'))
                url = html.escape(path.as_uri(), quote=True)
                if path.suffix.lower() == '.pdf':
                    self.pdf_document.close()
                    result = self.pdf_document.load(str(path))
                    if result == QPdfDocument.Error.None_:
                        self.pages.setCurrentWidget(self.pdf_view)
                    else:
                        self.file_preview.setPlainText('Unable to preview this PDF. It may be encrypted or damaged.')
                elif path.suffix.lower() in {'.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp'}:
                    try:
                        if asynchronous_image:
                            self.image_preview.request(path, self.tab_positions.get(tab_key))
                        else:
                            self.image_preview.load(path, self.tab_positions.get(tab_key))
                        self.pages.setCurrentWidget(self.image_preview)
                    except ValueError as error:
                        self.file_preview.setPlainText(str(error))
                elif suffix in VIDEO_EXTENSIONS:
                    if self.video_preview is None:
                        self.video_preview = VideoPreview()
                        self.pages.addWidget(self.video_preview)
                    self.pages.setCurrentWidget(self.video_preview)
                    position = self.tab_positions.get(tab_key)
                    self.video_preview.load(path, position if isinstance(position, int) else 0)
                elif plain_preview:
                    self.file_preview.setPlainText(text)
                else:
                    self.file_preview.setHtml(f'<h2>{html.escape(path.name)}</h2><p>{path.stat().st_size:,} bytes</p><p><a href="{url}">Open in your default application</a></p>')
            self.document_signature = signature(path)
            self.external_conflict = False
            self.workspace_watch.sync()
            self.format_bar.setVisible(suffix == '.md')
            self.find_button.setVisible(editable)
            self.record_recent(str(self.document_vault.root), name)
            self.favorite_button.show()
            self.update_favorite_button()
            self.close_button.show()
            self.title.setText(path.name)
            self.statusBar().showMessage(name)
            self.focus_file_tab(tab_key)
            self.restore_tab_position(tab_key)
        except (OSError, ValueError, UnicodeError) as error:
            self.loading = False
            self.error(error)

    def changed(self):
        if self.loading or not self.current:
            return
        self.dirty = True
        self.statusBar().showMessage('Unsaved changes…')
        self.preview_timer.start()
        if not self.external_conflict:
            self.timer.start()

    def render_note(self):
        self.preview_timer.stop()
        def render_link(match):
            link = match['link']
            if link is None:
                return match[0]
            target, _, alias = link.partition('|')
            label = html.escape(alias.strip() or target.strip()).replace('[', '&#91;')
            return f'[{label}](folio:{quote(target.strip(), safe="")})'

        text = WIKI_LINK.sub(render_link, self.editor.toPlainText())
        self.preview.document().setBaseUrl(QUrl.fromLocalFile(str(self.document_vault.root) + '/'))
        if self.current and self.current.lower().endswith('.md'):
            self.preview.setMarkdown(text)
        else:
            self.preview.setPlainText(self.editor.toPlainText())

    def save(self, *_):
        self.timer.stop()
        if not self.dirty or not self.current:
            return True
        try:
            path = self.document_vault.path(self.current)
            disk_signature = signature(path)
            if disk_signature != self.document_signature:
                self.external_conflict = True
                answer = self.conflict_choice()
                if answer == 'cancel':
                    return False
                if answer in {'reload', 'copy'}:
                    copy = None
                    if answer == 'copy':
                        copy = self.document_vault.save_copy(self.current, self.editor.toPlainText())
                    current_signature = signature(path)
                    if current_signature is not None:
                        text = self.document_vault.read(self.current)
                        if signature(path) != current_signature:
                            self.statusBar().showMessage('The disk version changed again. Save to review the conflict.')
                            return False
                        self.loading = True
                        self.editor.setPlainText(text)
                        self.loading = False
                        self.render_note()
                        self.document_signature = current_signature
                        self.title.setText(path.name)
                        self.dirty = self.external_conflict = False
                    else:
                        self.dirty = self.external_conflict = False
                        self.close_file(show_next=False)
                    if copy:
                        self.refresh()
                        self.statusBar().showMessage(f'Saved your edits to {copy}')
                    return True
                if signature(path) != disk_signature:
                    self.statusBar().showMessage('The disk version changed again. Save to review the conflict.')
                    return False
            self.document_vault.save(self.current, self.editor.toPlainText())
            self.document_signature = signature(path)
            self.external_conflict = False
            self.title.setText(path.name)
            self.workspace_watch.sync()
            self.dirty = False
            self.statusBar().showMessage('Saved on your device')
            return True
        except (OSError, ValueError) as error:
            self.error(error)
            return False

    def conflict_choice(self):
        dialog = QMessageBox(QMessageBox.Warning, 'File changed outside Folio',
                             'Keep both versions, overwrite the disk version, or reload it.', parent=self)
        copy = dialog.addButton('Save a copy', QMessageBox.AcceptRole)
        overwrite = dialog.addButton('Overwrite', QMessageBox.DestructiveRole)
        reload = dialog.addButton('Reload from disk', QMessageBox.DestructiveRole)
        cancel = dialog.addButton(QMessageBox.Cancel)
        dialog.setDefaultButton(copy)
        dialog.setEscapeButton(cancel)
        dialog.exec()
        return {copy: 'copy', overwrite: 'overwrite', reload: 'reload'}.get(dialog.clickedButton(), 'cancel')

    def close_file(self, *, show_next=True):
        self.navigation_timer.stop()
        self.backlink_generation += 1
        if not self.save():
            return False
        for job in self.backlink_jobs.values():
            job.cancelled.set()
        key = self.active_tab_key()
        if key:
            self.remove_tabs(*key)
        self.preview_timer.stop()
        self.current = None
        self.document_vault = None
        self.loading = True
        self.editor.clear()
        self.loading = False
        self.preview.clear()
        self.file_preview.clear()
        self.image_preview.clear()
        if self.video_preview is not None:
            self.video_preview.clear()
        self.pdf_document.close()
        self.pages.setCurrentIndex(0)
        self.title.clear()
        self.backlinks.clear()
        self.close_button.hide()
        self.favorite_button.hide()
        self.format_bar.hide()
        self.find_replace.hide()
        self.find_button.hide()
        self.workspace_watch.sync()
        if show_next and self.tabs.count():
            self.activate_tab(self.tabs.currentIndex())
        return True

    def selected_folder(self):
        item = self.files.currentItem()
        if item:
            self.activate_vault(item.data(0, Qt.UserRole + 3))
            name = item.data(0, Qt.UserRole)
            return name if item.data(0, Qt.UserRole + 1) else Path(name).parent.as_posix()
        return '.'

    def reveal_entry(self, name):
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
                self.refresh()
                self.reveal_entry(relative)
            except (OSError, ValueError) as error:
                self.error(error)

    def rename_entry(self):
        item = self.files.currentItem()
        if not item or item.data(0, Qt.UserRole) == '.' or not self.save():
            return
        relative = item.data(0, Qt.UserRole)
        name, ok = QInputDialog.getText(self, 'Rename', 'New name:', text=Path(relative).name)
        if ok and name != Path(relative).name:
            try:
                expected = (Path(relative).parent / name.strip()).as_posix()
                updates = list(self.vault.wiki_link_updates(relative, expected))
                target = self.vault.rename(relative, name)
                self.relocate_references(str(self.vault.root), relative, target)
                self.offer_link_updates(updates)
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
                if self.document_vault == self.vault and self.current and self.current.lower().endswith('.md'):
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
            matches = self.vault.link_candidates(title, self.current)
            if len(matches) == 1:
                self.select_file(matches[0])
            elif matches:
                name, accepted = QInputDialog.getItem(
                    self, 'Choose linked note', f'Multiple notes match “{title}”. Choose a path:',
                    matches, editable=False)
                if accepted:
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
            self.save_session()
            self.settings.setValue('vault/expanded', {
                key: sorted(folders) for key, folders in self.expansions.items()
            })
            self.settings.sync()
            self.workspace_watch.timer.stop()
            self.workspace_watch.watcher.blockSignals(True)
            self.image_preview.clear()
            if self.video_preview is not None:
                self.video_preview.clear()
            self.navigation_timer.stop()
            self.backlink_generation += 1
            for job in self.backlink_jobs.values():
                job.cancelled.set()
            event.accept()
        else:
            event.ignore()


def main():
    app = QApplication(sys.argv)
    app.setApplicationName('Folio')
    # Match folio.desktop so Wayland taskbars can group and pin this window.
    app.setDesktopFileName('folio')
    app.setWindowIcon(app_icon(QSettings('Folio', 'Folio').value('appearance/icon', 'Editorial')))
    app.setStyle('Fusion')
    window = Window()
    window.show()
    result = app.exec()
    QThreadPool.globalInstance().waitForDone()
    return result
