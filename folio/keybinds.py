"""Persistent, validated application shortcuts and their settings editor."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QKeySequenceEdit, QPushButton, QScrollArea)
from .controls import ScrollBar

BROWSER_COMMANDS = {
    'browser_activate': ('Open or toggle selected vault item', 'Return'),
    'browser_rename': ('Rename selected vault item', 'F2'),
    'browser_delete': ('Trash selected vault item', 'Del'),
    'browser_menu': ('Show vault item menu', 'Shift+F10'),
}
BROWSER_KEYS = {Qt.Key_Return, Qt.Key_Enter, Qt.Key_Delete}

# Stable IDs keep preferences independent of display labels.
COMMANDS = {
    'open_file': ('Open file', 'Ctrl+O'),
    'open_vault': ('Open vault', 'Ctrl+Shift+O'),
    'new_note': ('New note', 'Ctrl+N'),
    'attach': ('Attach file', 'Ctrl+Shift+A'),
    'save': ('Save', 'Ctrl+S'),
    'refresh': ('Refresh', 'F5'),
    'settings': ('Settings', 'Ctrl+,'),
    'quick_switcher': ('Quick switcher', 'Ctrl+Shift+P'),
    'find_replace': ('Find and replace', 'Ctrl+F'),
    'close_file': ('Close file', 'Ctrl+W'),
    'focus_browser': ('Focus vault browser', 'Ctrl+Shift+E'),
    'focus_editor': ('Focus editor', 'Ctrl+Alt+E'),
    **BROWSER_COMMANDS,
}
DEFAULTS = {key: default for key, (_, default) in COMMANDS.items()}


def portable(sequence):
    return QKeySequence(sequence).toString(QKeySequence.PortableText)


def validate(bindings):
    used = {}
    reserved = {'Ctrl+C', 'Ctrl+V', 'Ctrl+X', 'Ctrl+A', 'Ctrl+Z', 'Ctrl+Y', 'Ctrl+Shift+Z',
                'Ctrl+Insert', 'Shift+Insert', 'Shift+Delete'}
    for key, value in bindings.items():
        if not value:
            continue
        sequence = QKeySequence(value)
        if sequence.count() != 1 or sequence[0].key() == Qt.Key_unknown:
            return 'Use one key combination per action.'
        chord = sequence[0]
        function = Qt.Key_F1 <= chord.key() <= Qt.Key_F35
        modified = bool(chord.keyboardModifiers() & (Qt.ControlModifier | Qt.AltModifier | Qt.MetaModifier))
        browser_key = key in BROWSER_COMMANDS and chord.key() in BROWSER_KEYS
        if not (function or modified or browser_key):
            return ('Use Return, Enter, Delete, a function key, or a combination with Ctrl, Alt, or Super.'
                    if key in BROWSER_COMMANDS else 'Use Ctrl, Alt, or Super with a key, or use a function key.')
        normalized = portable(sequence)
        if normalized in {'Return', 'Enter', 'Num+Enter'}:
            normalized = 'Return'
        if normalized in reserved:
            return f'{normalized} is reserved for text editing.'
        if normalized in used:
            return f'{COMMANDS[key][0]} and {COMMANDS[used[normalized]][0]} both use {normalized}.'
        used[normalized] = key
    return ''


def load_bindings(settings):
    bindings = {key: portable(settings.value('shortcuts/'+key, default)) for key, default in DEFAULTS.items()}
    # A newly introduced default must not displace an existing custom shortcut.
    saved = {key for key in bindings if settings.contains('shortcuts/' + key)}
    used = {bindings[key] for key in saved}
    for key, binding in bindings.items():
        if key not in saved and binding in used:
            bindings[key] = ''
    return DEFAULTS.copy() if validate(bindings) else bindings


class KeybindPanel(QWidget):
    def __init__(self, bindings):
        super().__init__()
        self.editors = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QScrollArea.NoFrame)
        scroll.setVerticalScrollBar(ScrollBar(Qt.Vertical, scroll))
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        content = QWidget()
        rows = QVBoxLayout(content)
        rows.setContentsMargins(0, 0, 8, 0)
        rows.setSpacing(12)
        for key, (label, default) in COMMANDS.items():
            row = QHBoxLayout()
            labels = QVBoxLayout()
            labels.setSpacing(2)
            labels.addWidget(QLabel(label))
            hint = QLabel('Default: '+QKeySequence(default).toString(QKeySequence.NativeText))
            hint.setObjectName('muted')
            labels.addWidget(hint)
            row.addLayout(labels, 1)
            editor = QKeySequenceEdit(QKeySequence(bindings[key]))
            editor.setMaximumSequenceLength(1)
            editor.setClearButtonEnabled(True)
            editor.setFixedWidth(170)
            editor.setAccessibleName(label+' shortcut')
            editor.keySequenceChanged.connect(self.check)
            self.editors[key] = editor
            row.addWidget(editor)
            reset = QPushButton('↺')
            reset.setObjectName('keyReset')
            reset.setFixedSize(28, 30)
            reset.setToolTip('Restore '+label+' default')
            reset.setAccessibleName('Restore '+label+' default')
            reset.clicked.connect(lambda checked=False, k=key: self.editors[k].setKeySequence(QKeySequence(DEFAULTS[k])))
            row.addWidget(reset)
            rows.addLayout(row)
        rows.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll, 1)
        self.error = QLabel('')
        self.error.setWordWrap(True)
        self.error.setObjectName('keybindError')
        layout.addWidget(self.error)
        restore = QPushButton('Restore all defaults')
        restore.clicked.connect(self.reset_all)
        layout.addWidget(restore, alignment=Qt.AlignLeft)

    def values(self):
        return {key: portable(editor.keySequence()) for key, editor in self.editors.items()}

    def check(self, *_):
        message = validate(self.values())
        self.error.setText(message)
        return not message

    def reset_all(self):
        for key, default in DEFAULTS.items():
            self.editors[key].setKeySequence(QKeySequence(default))
        self.check()
