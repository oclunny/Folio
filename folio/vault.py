"""Filesystem storage independent of the desktop interface."""
from pathlib import Path
import re
import shutil
import tempfile
import os
import time


class Vault:
    def __init__(self, folder):
        self.root = Path(folder).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError("Choose an existing folder for your vault.")

    def path(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Files must stay inside the vault.")
        return path

    def entries(self, folder='.', limit=2000):
        """Read one level only; never descend into caches or symlinks."""
        result = []
        with os.scandir(self.path(folder)) as entries:
            for entry in entries:
                if entry.name.startswith('.') or entry.is_symlink():
                    continue
                try:
                    directory = entry.is_dir(follow_symlinks=False)
                    if not directory and not entry.is_file(follow_symlinks=False):
                        continue
                    result.append(((Path(folder) / entry.name).as_posix(), directory))
                    if len(result) >= limit:
                        break
                except OSError:
                    continue
        return result

    def scan(self, query='', cancelled=lambda: False, limit=5000, seconds=1.5):
        """Bound recursive work, prune hidden/generated folders before descent."""
        found, directories = [], set()
        deadline = time.monotonic() + seconds
        count = 0
        excluded = {'node_modules', '__pycache__', 'target', 'venv', '.venv', '.git'}
        pending = ['.']
        while pending:
            folder = pending.pop()
            try:
                entries = self.entries(folder)
            except OSError:
                continue
            for name, directory in entries:
                count += 1
                if cancelled() or count > limit or time.monotonic() > deadline:
                    return found, sorted(directories), True
                if directory:
                    if Path(name).name not in excluded:
                        pending.append(name)
                    if query in name.casefold():
                        directories.add(name)
                    continue
                matches = query in name.casefold()
                if not matches and name.endswith('.md'):
                    try:
                        with self.path(name).open(encoding='utf-8') as stream:
                            matches = query in stream.read(256_000).casefold()
                    except (OSError, UnicodeError):
                        pass
                if matches:
                    found.append(name)
            if len(entries) >= 2000:
                return found, sorted(directories), True
        return sorted(found, key=str.casefold), sorted(directories), False

    def files(self):
        return self.scan(seconds=.2)[0]

    def read(self, relative):
        return self.path(relative).read_text(encoding='utf-8')

    def save(self, relative, text):
        path = self.path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        # Atomic replacement keeps an interrupted save from truncating a note.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                             prefix='.folio-', delete=False) as stream:
                temporary = stream.name
                stream.write(text)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, path)
        finally:
            if temporary and os.path.exists(temporary):
                os.unlink(temporary)

    def create_note(self, title, folder="."):
        title = title.strip()
        if not title or title.startswith('.') or any(c in title for c in '/\\\0'):
            raise ValueError("Use a note title without slashes.")
        relative = title if title.lower().endswith('.md') else title + '.md'
        relative = (Path(folder) / relative).as_posix()
        path = self.path(relative)
        with path.open('x', encoding='utf-8') as stream:
            stream.write('# ' + Path(relative).stem + '\n\n')
        return relative

    def create_entry(self, name, folder='.', directory=False):
        name = name.strip()
        if not name or name.startswith('.') or any(c in name for c in '/\\\0'):
            raise ValueError('Use a name without slashes or a leading dot.')
        relative = (Path(folder) / name).as_posix()
        path = self.path(relative)
        if directory:
            path.mkdir()
        else:
            with path.open('x', encoding='utf-8'):
                pass
        return relative

    def rename(self, relative, name):
        name = name.strip()
        if not name or name.startswith('.') or any(c in name for c in '/\\\0'):
            raise ValueError('Use a name without slashes or a leading dot.')
        source = self.path(relative)
        if source == self.root:
            raise ValueError('The vault root cannot be renamed here.')
        target = self.path((Path(relative).parent / name).as_posix())
        if target.exists():
            raise FileExistsError('An entry with that name already exists.')
        source.rename(target)
        return target.relative_to(self.root).as_posix()

    def move_entry(self, relative, folder):
        source = self.path(relative)
        destination = self.path((Path(folder) / source.name).as_posix())
        if source == self.root or destination == source or destination.is_relative_to(source):
            raise ValueError('Choose a different destination folder.')
        if destination.exists():
            raise FileExistsError('An item with that name already exists.')
        source.rename(destination)
        return destination.relative_to(self.root).as_posix()

    def import_file(self, source, folder='.'):
        source = Path(source)
        if not source.is_file() or source.is_symlink():
            raise ValueError('Drop regular files; move folders within the vault.')
        destination = self.path((Path(folder) / source.name).as_posix())
        counter = 2
        while destination.exists():
            destination = self.path((Path(folder) / f'{source.stem}-{counter}{source.suffix}').as_posix())
            counter += 1
        with source.open('rb') as incoming, destination.open('xb') as outgoing:
            shutil.copyfileobj(incoming, outgoing)
        return destination.relative_to(self.root).as_posix()

    def attach(self, source):
        source = Path(source)
        folder = self.path('attachments')
        folder.mkdir(exist_ok=True)
        destination = folder / source.name
        counter = 2
        while destination.exists():
            destination = folder / f'{source.stem}-{counter}{source.suffix}'
            counter += 1
        shutil.copy2(source, destination)
        return destination.relative_to(self.root).as_posix()

    def resolve_link(self, title):
        title = title.split('|', 1)[0].strip()
        for name in self.files():
            if name.endswith('.md') and (Path(name).stem.casefold() == title.casefold()
                                         or name[:-3].casefold() == title.casefold()):
                return name
        return None

    def backlinks(self, relative):
        names = self.files()
        targets = {}
        for name in names:
            if name.endswith('.md'):
                targets.setdefault(Path(name).stem.casefold(), name)
                targets.setdefault(name[:-3].casefold(), name)
        result = []
        deadline = time.monotonic() + .15
        for name in names:
            if time.monotonic() > deadline:
                break
            if name.endswith('.md') and name != relative:
                try:
                    with self.path(name).open(encoding='utf-8') as stream:
                        text = stream.read(256_000)
                    if any(targets.get(link.split('|', 1)[0].strip().casefold()) == relative
                           for link in re.findall(r'\[\[([^\]]+)\]\]', text)):
                        result.append(name)
                except (OSError, UnicodeError):
                    continue
        return result
