"""Watch loaded folders and protect the open document from external edits."""
from PySide6.QtCore import QObject, QFileSystemWatcher, QTimer


def signature(path):
    try:
        info = path.stat()
        return info.st_mtime_ns, info.st_size, info.st_ino
    except OSError:
        return None


class WorkspaceWatch(QObject):
    def __init__(self, window):
        super().__init__(window)
        self.window = window
        self.watcher = QFileSystemWatcher(self)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(220)
        self.watcher.directoryChanged.connect(lambda _: self.timer.start())
        self.watcher.fileChanged.connect(lambda _: self.timer.start())
        self.timer.timeout.connect(self.changed)

    def sync(self):
        w = self.window
        desired = set()
        for key, vault in w.vaults.items():
            for folder in w.expansions[key] | {'.'}:
                path = vault.path(folder)
                if path.is_dir():
                    desired.add(str(path))
                if len(desired) >= 300:
                    break
        if w.current and w.document_vault:
            path = w.document_vault.path(w.current)
            if path.exists():
                desired.add(str(path))
        old = set(self.watcher.directories()+self.watcher.files())
        if old-desired:
            self.watcher.removePaths(list(old-desired))
        if desired-old:
            self.watcher.addPaths(list(desired-old))

    def changed(self):
        w = self.window
        if w.current and w.document_vault:
            path = w.document_vault.path(w.current)
            if signature(path) != w.document_signature:
                if w.dirty:
                    w.timer.stop()
                    w.external_conflict = True
                    w.title.setText(path.name + ' · changed outside Folio')
                elif path.exists():
                    vault, name = w.document_vault, w.current
                    w.remember_tab_position()
                    w.current = None
                    w.activate_vault(str(vault.root))
                    w.select_file(name)
                else:
                    w.close_file()
        w.refresh()
        self.sync()
