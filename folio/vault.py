"""Filesystem storage independent of the desktop interface."""
from pathlib import Path
import shutil
import tempfile
import os
from itertools import islice
from stat import S_IMODE
from .index import VaultIndex, WikiLookup, WIKI_LINK


class Vault:
    def __init__(self, folder):
        self.root = Path(folder).expanduser().resolve()
        if not self.root.is_dir():
            raise ValueError("Choose an existing folder for your vault.")
        self.index = VaultIndex(self)

    def path(self, relative):
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root):
            raise ValueError("Files must stay inside the vault.")
        return path

    def entries(self, folder='.', limit=2000):
        """Read one level only; never descend into caches or symlinks."""
        return list(islice(self.iter_entries(folder), limit))

    def iter_entries(self, folder):
        with os.scandir(self.path(folder)) as entries:
            for entry in entries:
                if entry.name.startswith('.') or entry.is_symlink():
                    continue
                try:
                    directory = entry.is_dir(follow_symlinks=False)
                    if directory or entry.is_file(follow_symlinks=False):
                        yield (Path(folder) / entry.name).as_posix(), directory
                except OSError:
                    continue

    def scan(self, query='', cancelled=lambda: False, limit=None, seconds=None):
        return self.index.search(query, cancelled, limit=limit, seconds=seconds)

    def files(self):
        return self.scan(seconds=.2)[0]

    def read(self, relative):
        return self.path(relative).read_text(encoding='utf-8')

    def save(self, relative, text, *, exclusive=False):
        requested = Path(relative)
        path = self.path(requested.parent) / requested.name if exclusive else self.path(relative)
        path.parent.mkdir(parents=True, exist_ok=True)
        mode = S_IMODE(path.stat().st_mode) if path.exists() and not exclusive else None
        # Atomic replacement keeps an interrupted save from truncating a note.
        temporary = None
        try:
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', newline='', dir=path.parent,
                                             prefix='.folio-', delete=False) as stream:
                temporary = stream.name
                stream.write(text)
                stream.flush()
                if mode is not None:
                    os.fchmod(stream.fileno(), mode)
                os.fsync(stream.fileno())
            if exclusive:
                os.link(temporary, path)
            else:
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

    def save_copy(self, relative, text):
        path = Path(relative)
        number = 1
        while True:
            suffix = '' if number == 1 else f' {number}'
            copy = path.with_name(f'{path.stem} (Folio copy{suffix}){path.suffix}').as_posix()
            try:
                self.save(copy, text, exclusive=True)
                return copy
            except FileExistsError:
                number += 1

    def link_candidates(self, title, source=None):
        files, _, _, _ = self.index.snapshot(read_notes=False)
        return WikiLookup(name for name in files if name.lower().endswith('.md')).candidates(title, source)

    def resolve_link(self, title):
        matches = self.link_candidates(title)
        return matches[0] if len(matches) == 1 else None

    def backlinks(self, relative, cancelled=lambda: False):
        files, _, notes, _ = self.index.snapshot(cancelled)
        lookup = WikiLookup(name for name in files if name.lower().endswith('.md'))
        matches = []
        for name, note in notes.items():
            if cancelled():
                return []
            if name != relative and any(lookup.candidates(link, name) == [relative] for link in note.links):
                matches.append(name)
        return sorted(matches)

    def wiki_link_updates(self, old, new):
        """Plan rewrites against the paths that exist before a relocation."""
        files, _, notes, _ = self.index.snapshot()
        lookup = WikiLookup(name for name in files if name.lower().endswith('.md'))

        def relocated(name):
            return new + name[len(old):] if name == old or name.startswith(old + '/') else name

        new_lookup = WikiLookup(path for path in map(relocated, files) if path.lower().endswith('.md'))
        def updated_target(link, source):
            matches = lookup.candidates(link, source)
            if len(matches) != 1:
                return None
            target = relocated(matches[0])
            if not target.lower().endswith('.md') or any(c in target for c in '|]\n'):
                return None
            if target == matches[0] and new_lookup.candidates(link, relocated(source)) == [target]:
                return None
            return './' + target if '/' not in target else target

        for name, note in notes.items():
            if not note.truncated and not any(updated_target(link, name) for link in note.links):
                continue

            def rewrite(match):
                link = match['link']
                target = updated_target(link, name) if link is not None else None
                if not target:
                    return match[0]
                _, separator, alias = link.partition('|')
                return f'[[{target}{separator}{alias}]]'

            path = self.path(name)
            try:
                with path.open(encoding='utf-8', newline='') as stream:
                    original = stream.read()
                updated = WIKI_LINK.sub(rewrite, original)
                if updated != original:
                    yield relocated(name), original, updated
            except (OSError, UnicodeError):
                continue

    def apply_wiki_link_updates(self, updates):
        failed = []
        for name, original, updated in updates:
            try:
                with self.path(name).open(encoding='utf-8', newline='') as stream:
                    if stream.read() != original:
                        failed.append(name)
                        continue
                self.save(name, updated)
            except (OSError, ValueError, UnicodeError):
                failed.append(name)
        return failed
