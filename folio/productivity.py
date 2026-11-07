"""Quick opening and selection-aware Markdown commands."""
from PySide6.QtCore import Qt, QTimer, QThreadPool
from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QLabel
from .search import Search


class QuickSwitcher(QDialog):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.setWindowTitle('Quick switcher' + (' · '+window.shortcut_label('quick_switcher') if window.shortcut_label('quick_switcher') else ''))
        self.resize(620, 440)
        layout = QVBoxLayout(self)
        self.query = QLineEdit()
        self.query.setPlaceholderText('Find a file across your open vaults…')
        layout.addWidget(self.query)
        self.results = QListWidget()
        layout.addWidget(self.results)
        self.hint = QLabel('Type to search · ↑ ↓ to select · Enter to open · Esc to close')
        self.hint.setObjectName('muted')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(150)
        self.timer.timeout.connect(self.search)
        self.query.textChanged.connect(lambda: self.timer.start())
        self.query.installEventFilter(self)
        self.query.returnPressed.connect(self.open_current)
        self.results.itemActivated.connect(self.open_current)
        self.generation, self.jobs = 0, {}
        self.search()

    def search(self):
        self.generation += 1
        for job in self.jobs.values():
            job.cancelled.set()
        job = Search(self.generation, list(self.window.vaults.values()), self.query.text().casefold())
        job.signals.finished.connect(self.received)
        self.jobs[self.generation] = job
        QThreadPool.globalInstance().start(job)

    def received(self, generation, snapshots):
        self.jobs.pop(generation, None)
        if generation != self.generation:
            return
        self.results.clear()
        limited = False
        for key, (names, _, partial) in snapshots.items():
            limited |= partial
            for name in names[:300]:
                item = QListWidgetItem(f'{name}  ·  {self.window.vaults[key].root.name}')
                item.setData(Qt.UserRole, (key, name))
                self.results.addItem(item)
        self.results.setCurrentRow(0)
        self.hint.setText('Partial results—use a smaller vault for a full search.' if limited else '↑ ↓ to select · Enter to open · Esc to close')

    def eventFilter(self, watched, event):
        from PySide6.QtCore import QEvent
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Up, Qt.Key_Down):
            row = self.results.currentRow() + (1 if event.key() == Qt.Key_Down else -1)
            self.results.setCurrentRow(max(0, min(row, self.results.count()-1)))
            return True
        return super().eventFilter(watched, event)

    def open_current(self, *_):
        item = self.results.currentItem()
        if item:
            key, name = item.data(Qt.UserRole)
            self.window.open_reference(key, name)
            self.accept()

    def done(self, code):
        self.timer.stop()
        self.generation += 1
        for job in self.jobs.values():
            job.cancelled.set()
        super().done(code)


def format_markdown(editor, command):
    cursor = editor.textCursor()
    cursor.beginEditBlock()
    if command in {'bold', 'italic', 'code', 'link'}:
        selected = cursor.selectedText().replace('\u2029', '\n')
        before, after = {'bold': ('**', '**'), 'italic': ('*', '*'),
                         'code': ('`', '`'), 'link': ('[', '](https://)')}[command]
        start = cursor.selectionStart()
        text = selected or ('link text' if command == 'link' else 'text')
        cursor.insertText(before + text + after)
        cursor.setPosition(start+len(before))
        cursor.setPosition(start+len(before)+len(text), QTextCursor.KeepAnchor)
    else:
        start, end = cursor.selectionStart(), cursor.selectionEnd()
        cursor.setPosition(start)
        cursor.movePosition(QTextCursor.StartOfBlock)
        beginning = cursor.position()
        cursor.setPosition(end, QTextCursor.KeepAnchor)
        # Include all content of the final selected line.
        cursor.movePosition(QTextCursor.EndOfBlock, QTextCursor.KeepAnchor)
        text = cursor.selectedText().replace('\u2029', '\n')
        prefix = {'heading': '## ', 'list': '- ', 'task': '- [ ] ', 'quote': '> '}[command]
        cursor.insertText('\n'.join(prefix+line for line in text.split('\n')))
    cursor.endEditBlock()
    editor.setTextCursor(cursor)
    editor.setFocus()
