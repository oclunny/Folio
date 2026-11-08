"""An in-memory vault index shared by search, backlinks, and wiki links."""
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
import re
from threading import Lock
from time import monotonic

WIKI_LINK = re.compile(
    r'(?ms)^(?: {0,3})(?P<fence>`{3,}|~{3,})[^\n]*\n.*?'
    r'(?:^ {0,3}(?P=fence)[`~]*[ \t]*\r?$|\Z)'
    r'|(?P<ticks>`+)[^\n]*?(?P=ticks)'
    r'|(?<!\\)\[\[(?P<link>[^\]\n]+)\]\]'
)
EXCLUDED = {'node_modules', '__pycache__', 'target', 'venv'}
NOTE_LIMIT = 256_000


def wiki_targets(text):
    return (match['link'] for match in WIKI_LINK.finditer(text) if match['link'] is not None)


@dataclass
class Note:
    signature: tuple
    content: str
    links: tuple
    truncated: bool


class VaultIndex:
    def __init__(self, vault):
        self.vault = vault
        self.notes = {}
        self.lock = Lock()

    def snapshot(self, cancelled=lambda: False, *, limit=None, seconds=None, read_notes=True):
        files, directories, notes = [], [], {}
        pending = ['.']
        partial = False
        deadline = monotonic() + seconds if seconds is not None else None
        with self.lock if read_notes else nullcontext():
            while pending:
                if cancelled():
                    return [], [], {}, True
                folder = pending.pop()
                try:
                    entries = self.vault.iter_entries(folder)
                    for name, directory in entries:
                        if cancelled():
                            return [], [], {}, True
                        if ((limit is not None and len(files) + len(directories) >= limit)
                                or (deadline is not None and monotonic() >= deadline)):
                            return files, directories, notes, True
                        if directory:
                            directories.append(name)
                            if Path(name).name not in EXCLUDED:
                                pending.append(name)
                        else:
                            files.append(name)
                            if read_notes and name.lower().endswith('.md'):
                                try:
                                    notes[name] = self.read_note(name)
                                except (OSError, ValueError, UnicodeError):
                                    partial = True
                except (OSError, ValueError):
                    partial = True
            if read_notes:
                self.notes = notes
        return files, directories, notes, partial

    def read_note(self, name):
        path = self.vault.path(name)
        info = path.stat()
        signature = (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns)
        existing = self.notes.get(name)
        if existing and existing.signature == signature:
            return existing
        with path.open(encoding='utf-8') as stream:
            text = stream.read(NOTE_LIMIT + 1)
        excerpt = text[:NOTE_LIMIT]
        return Note(signature, excerpt.casefold(), tuple(wiki_targets(excerpt)), len(text) > NOTE_LIMIT)

    def search(self, query, cancelled, **bounds):
        files, dirs, notes, partial = self.snapshot(cancelled, **bounds)
        names = []
        for name in files:
            if cancelled():
                return [], [], True
            note = notes.get(name)
            if query in name.casefold() or (note and query in note.content):
                names.append(name)
            elif note and note.truncated:
                partial = True
        directories = [name for name in dirs if query and query in name.casefold()]
        names.sort(key=str.casefold)
        directories.sort(key=str.casefold)
        limit = 5000
        return names[:limit], directories[:max(0, limit-len(names))], partial or len(names)+len(directories) > limit


class WikiLookup:
    def __init__(self, names):
        self.paths, self.titles = {}, {}
        self.names = set(names)
        for name in sorted(self.names, key=lambda value: (value.casefold(), value)):
            self.paths.setdefault(name[:-3].casefold(), []).append(name)
            self.titles.setdefault(Path(name).stem.casefold(), []).append(name)

    def candidates(self, link, source=None):
        target = link.split('|', 1)[0].strip()
        if '/' in target:
            path = target.removeprefix('./')
            if path in self.names:
                return [path]
            matches = self.paths.get(path.casefold(), [])
            if not matches and path.lower().endswith('.md'):
                matches = self.paths.get(path[:-3].casefold(), [])
            return matches
        matches = self.titles.get(target.casefold(), [])
        if not matches and target.lower().endswith('.md'):
            matches = self.titles.get(target[:-3].casefold(), [])
        if len(matches) > 1 and source:
            parent = Path(source).parent
            nearby = [name for name in matches if Path(name).parent == parent]
            if len(nearby) == 1:
                return nearby
        return matches
