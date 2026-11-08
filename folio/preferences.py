"""Local profile and preferences dialog."""
from PySide6.QtCore import Qt, QByteArray, QBuffer, QIODevice, QSize
from PySide6.QtGui import QPixmap, QPainter, QPainterPath, QColor, QImageReader, QIcon, QPalette
from PySide6.QtWidgets import (QDialog, QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QListWidget, QListWidgetItem, QStackedWidget, QLineEdit, QPushButton, QFormLayout, QMessageBox)
from .themes import THEMES, apply_theme
from .file_picker import FilePicker as QFileDialog
from .keybinds import KeybindPanel, load_bindings
from .controls import Stepper, Toggle, OptionCombo
from .icons import APP_ICONS, app_icon, app_icon_name, file_icon

THEME_ICONS = {
    'Gruvbox': 'vinyl', 'Midnight': 'stars', 'Paper': 'file', 'Nord': 'snowflake',
    'Catppuccin': 'coffee', 'Solarized': 'sunrise', 'Tokyo Night': 'skyline', 'Ember': 'flame',
}
VARIANT_ICONS = {'Light': 'sun', 'Dark': 'moon'}


def avatar(data, name, size=48):
    source = QPixmap()
    source.loadFromData(QByteArray.fromBase64(data.encode()) if data else QByteArray())
    result = QPixmap(size, size)
    result.fill(Qt.transparent)
    painter = QPainter(result)
    painter.setRenderHint(QPainter.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    painter.setClipPath(path)
    if not source.isNull():
        scaled = source.scaled(size, size, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        painter.drawPixmap((size-scaled.width())//2, (size-scaled.height())//2, scaled)
    else:
        painter.fillRect(0, 0, size, size, QColor('#d8a657'))
        painter.setPen(QColor('#282828'))
        font = painter.font()
        font.setPixelSize(size//3)
        font.setBold(True)
        painter.setFont(font)
        initials = ''.join(part[0] for part in name.split()[:2]).upper() or 'F'
        painter.drawText(result.rect(), Qt.AlignCenter, initials)
    painter.end()
    return result


class Preferences(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle('Folio · Settings')
        self.resize(780, 620)
        self.setMinimumSize(700, 580)
        settings = window.settings
        self.photo = settings.value('profile/photo', '')
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 20)
        title = QLabel('Make Folio yours')
        title.setObjectName('title')
        root.addWidget(title)
        autosave = QLabel('Changes save automatically.')
        autosave.setObjectName('muted')
        root.addWidget(autosave)
        body = QHBoxLayout()
        root.addLayout(body, 1)
        nav = QListWidget()
        self.navigation = nav
        nav.setFixedWidth(202)
        nav.setIconSize(QSize(18, 18))
        nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        for label, kind in [('Profile', 'profile'), ('Appearance', 'appearance'),
                            ('Editor', 'rename'), ('Vault & privacy', 'vault'),
                            ('Keyboard shortcuts', 'keyboard')]:
            item = QListWidgetItem(label, nav)
            item.setData(Qt.UserRole, kind)
        self.update_navigation_icons()
        body.addWidget(nav)
        pages = QStackedWidget()
        body.addWidget(pages, 1)
        nav.currentRowChanged.connect(pages.setCurrentIndex)
        nav.setCurrentRow(0)

        def page(title, description):
            widget = QWidget()
            layout = QVBoxLayout(widget)
            layout.setContentsMargins(20, 8, 8, 8)
            layout.setSpacing(16)
            heading = QLabel(title)
            heading.setObjectName('sectionTitle')
            layout.addWidget(heading)
            hint = QLabel(description)
            hint.setWordWrap(True)
            hint.setObjectName('muted')
            layout.addWidget(hint)
            pages.addWidget(widget)
            return layout

        profile = page('Your personal space', 'An optional profile, just for this device. No sign-up needed.')
        picture_row = QHBoxLayout()
        self.picture = QLabel()
        self.picture.setFixedSize(80, 80)
        picture_row.addWidget(self.picture)
        change = QPushButton('Choose picture…')
        change.clicked.connect(self.choose_photo)
        picture_row.addWidget(change)
        remove = QPushButton('Remove')
        remove.clicked.connect(self.remove_photo)
        picture_row.addWidget(remove)
        picture_row.addStretch()
        profile.addLayout(picture_row)
        form = QFormLayout()
        form.setSpacing(16)
        self.name = QLineEdit(settings.value('profile/name', ''))
        self.name.setMaxLength(80)
        self.name.setPlaceholderText('Your name')
        self.name.textChanged.connect(self.update_photo)
        self.bio = QLineEdit(settings.value('profile/bio', ''))
        self.bio.setMaxLength(180)
        self.bio.setPlaceholderText('A little about you')
        form.addRow('Display name', self.name)
        form.addRow('About you', self.bio)
        profile.addLayout(form)
        clear = QPushButton('Clear profile')
        clear.clicked.connect(self.clear_profile)
        profile.addWidget(clear, alignment=Qt.AlignLeft)
        profile.addStretch()
        self.update_photo()

        appearance = page('Set the mood', 'Choose a color theme, a light or dark variant, and an app icon.')
        self.theme = OptionCombo(swap_selected=True)
        self.theme.addItems(THEMES)
        self.variant = OptionCombo(swap_selected=True)
        family, variant = window.theme.rsplit(' ', 1)
        self.variant.addItems(['Light', 'Dark'])
        self.theme.setCurrentText(family)
        self.variant.setCurrentText(variant)
        self.update_theme_icons()
        self.theme.currentTextChanged.connect(self.save_theme)
        self.variant.currentTextChanged.connect(self.save_theme)
        colors = QFormLayout()
        colors.setVerticalSpacing(10)
        colors.addRow('Color theme', self.theme)
        colors.addRow('Variant', self.variant)
        appearance.addLayout(colors)
        appearance.addWidget(QLabel('Application icon'))
        icon_row = QHBoxLayout()
        self.icon_preview = QLabel()
        self.icon_preview.setFixedSize(72, 72)
        icon_row.addWidget(self.icon_preview)
        self.app_icon = OptionCombo(swap_selected=True)
        for name in APP_ICONS:
            self.app_icon.addItem(app_icon(name), name)
        self.app_icon.setCurrentText(app_icon_name(settings.value('appearance/icon', 'Editorial')))
        self.app_icon.currentTextChanged.connect(self.save_app_icon)
        icon_row.addWidget(self.app_icon, 1)
        appearance.addLayout(icon_row)
        self.icon_preview.setPixmap(app_icon(self.app_icon.currentText()).pixmap(64, 64))
        self.preview = Toggle('Show note preview beside the editor')
        self.preview.setChecked(settings.value('editor/preview', True, type=bool))
        appearance.addWidget(self.preview)
        appearance.addStretch()

        editor = page('A comfortable place to write', 'Choose how your notes look and when they save.')
        fields = QFormLayout()
        fields.setSpacing(20)
        self.size = Stepper(12, 26, settings.value('editor/size', 15, type=int), ' px')
        fields.addRow('Text size', self.size)
        self.delay = Stepper(300, 5000, settings.value('editor/delay', 650, type=int), ' ms', 100)
        fields.addRow('Autosave delay', self.delay)
        editor.addLayout(fields)
        self.wrap = Toggle('Wrap long lines')
        self.wrap.setChecked(settings.value('editor/wrap', True, type=bool))
        editor.addWidget(self.wrap)
        editor.addStretch()

        vault = page('Local by design', 'Your notes and attachments stay in your vault folder. Your profile and preferences are stored locally in Folio’s settings.')
        vault.addWidget(QLabel('CURRENT VAULT'))
        path = QLabel(str(window.vault.root) if window.vault else 'No vault selected yet')
        path.setWordWrap(True)
        path.setTextInteractionFlags(Qt.TextSelectableByMouse)
        vault.addWidget(path)
        if window.vault:
            close_vault = QPushButton('Close selected vault')
            close_vault.clicked.connect(self.close_selected_vault)
            vault.addWidget(close_vault)
        workspace_actions = QHBoxLayout()
        switch = QPushButton('Open another vault…')
        switch.clicked.connect(self.switch_vault)
        workspace_actions.addWidget(switch)
        refresh = QPushButton('Refresh files')
        refresh.clicked.connect(window.refresh)
        refresh.setEnabled(window.vault is not None)
        workspace_actions.addWidget(refresh)
        vault.addLayout(workspace_actions)
        open_file = QPushButton('Open file…' + (' · '+window.shortcut_label('open_file') if window.shortcut_label('open_file') else ''))
        open_file.clicked.connect(self.open_file)
        vault.addWidget(open_file)
        open_folder = QPushButton('Show vault in file manager')
        open_folder.setEnabled(window.vault is not None)
        open_folder.clicked.connect(window.show_vault_folder)
        vault.addWidget(open_folder)
        self.restore = Toggle('Reopen your vaults when Folio starts')
        self.restore.setChecked(settings.value('vault/restore', True, type=bool))
        vault.addWidget(self.restore)
        self.restore_session = Toggle('Restore open tabs when Folio starts')
        self.restore_session.setChecked(settings.value('session/restore', False, type=bool))
        self.restore_session.setToolTip('Restore tabs and their positions in vaults reopened at startup.')
        vault.addWidget(self.restore_session)
        info = QLabel('No account required. No uploads or telemetry.\n\nYour profile is personal to this device and is not shared with other people or added to your notes.')
        info.setWordWrap(True)
        info.setObjectName('muted')
        vault.addWidget(info)
        vault.addStretch()
        shortcuts = page('Keyboard shortcuts', 'Click a shortcut and press your keys. Clear it to disable it. Resolve any conflicts to apply your changes.')
        self.keybinds = KeybindPanel(load_bindings(settings))
        shortcuts.addWidget(self.keybinds, 1)
        for editor in self.keybinds.editors.values():
            editor.keySequenceChanged.connect(self.save_keybinds)

        self.name.editingFinished.connect(self.save_profile_text)
        self.bio.editingFinished.connect(self.save_profile_text)
        for key, signal in [
            ('editor/preview', self.preview.toggled),
            ('editor/size', self.size.valueChanged),
            ('editor/delay', self.delay.valueChanged),
            ('editor/wrap', self.wrap.toggled),
            ('vault/restore', self.restore.toggled),
            ('session/restore', self.restore_session.toggled),
        ]:
            signal.connect(lambda value, setting=key: self.save_setting(setting, value))

    def open_file(self):
        self.accept()
        self.window.choose_file()

    def close_selected_vault(self):
        self.accept()
        self.window.close_vault()

    def switch_vault(self):
        self.accept()
        self.window.choose_vault()

    def save_setting(self, key, value):
        self.window.settings.setValue(key, value)
        self.window.apply_preferences()

    def save_theme(self):
        name = f'{self.theme.currentText()} {self.variant.currentText()}'
        self.window.theme = apply_theme(self.window.app, name)
        self.update_navigation_icons()
        self.update_theme_icons()
        self.save_setting('theme', self.window.theme)

    def update_theme_icons(self):
        for combo, icons in [(self.theme, THEME_ICONS), (self.variant, VARIANT_ICONS)]:
            for index in range(combo.count()):
                kind = icons.get(combo.itemText(index), 'appearance')
                combo.setItemIcon(index, self.settings_icon(kind, QSize(20, 20)))

    def settings_icon(self, kind, size):
        palette = self.window.app.palette()
        icon = QIcon(file_icon(kind, palette.color(QPalette.Text).name()))
        selected = file_icon(kind, palette.color(QPalette.HighlightedText).name())
        icon.addPixmap(selected.pixmap(size, 2.0), QIcon.Selected)
        return icon

    def update_navigation_icons(self):
        size = self.navigation.iconSize()
        for index in range(self.navigation.count()):
            item = self.navigation.item(index)
            item.setIcon(self.settings_icon(item.data(Qt.UserRole), size))

    def save_profile_text(self):
        settings = self.window.settings
        name, bio = self.name.text().strip(), self.bio.text().strip()
        if (name, bio) != (settings.value('profile/name', ''), settings.value('profile/bio', '')):
            settings.setValue('profile/name', name)
            self.save_setting('profile/bio', bio)

    def save_keybinds(self, *_):
        if self.keybinds.check():
            for key, binding in self.keybinds.values().items():
                self.window.settings.setValue('shortcuts/'+key, binding)
            self.window.apply_shortcuts()

    def save_app_icon(self, name):
        self.window.settings.setValue('appearance/icon', name)
        self.window.settings.sync()
        self.icon_preview.setPixmap(app_icon(name).pixmap(64, 64))
        self.window.apply_app_icon(name)

    def update_photo(self):
        self.picture.setPixmap(avatar(self.photo, self.name.text(), 80))

    def remove_photo(self):
        self.photo = ''
        self.update_photo()
        self.save_setting('profile/photo', self.photo)

    def clear_profile(self):
        self.name.clear()
        self.bio.clear()
        self.save_profile_text()
        self.remove_photo()

    def choose_photo(self):
        filename, _ = QFileDialog.getOpenFileName(self, 'Choose profile picture', '', 'Images (*.png *.jpg *.jpeg *.webp *.bmp)')
        if filename:
            self.load_photo(filename)

    def load_photo(self, filename):
        reader = QImageReader(filename)
        reader.setAutoTransform(True)
        size = reader.size()
        if size.width() * size.height() > 40_000_000:
            QMessageBox.warning(self, 'Picture too large', 'Choose an image smaller than 40 megapixels.')
            return False
        image = reader.read()
        if image.isNull():
            QMessageBox.warning(self, 'Unable to open picture', 'Choose a valid image file.')
            return False
        image = image.scaled(256, 256, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation)
        image = image.copy((image.width()-256)//2, (image.height()-256)//2, 256, 256)
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.WriteOnly)
        image.save(buffer, 'PNG')
        buffer.close()
        self.photo = bytes(data.toBase64()).decode()
        self.update_photo()
        self.save_setting('profile/photo', self.photo)
        return True

    def keyPressEvent(self, event):
        field = self.focusWidget()
        if event.key() in (Qt.Key_Return, Qt.Key_Enter) and field in (self.name, self.bio):
            # The line edit has already handled editingFinished. Prevent the
            # dialog from forwarding Enter to its default button.
            field.clearFocus()
            event.accept()
            return
        super().keyPressEvent(event)

    def done(self, result):
        self.save_profile_text()
        self.size.commit()
        self.delay.commit()
        self.window.settings.sync()
        super().done(result)
