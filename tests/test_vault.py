import tempfile
import unittest
from pathlib import Path
from folio.vault import Vault

class VaultTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.vault = Vault(self.folder.name)

    def test_notes_and_links(self):
        name = self.vault.create_note('An idea')
        self.vault.save('Other.md', 'See [[an idea]]')
        self.assertEqual(self.vault.resolve_link('an idea'), name)
        self.assertEqual(self.vault.backlinks(name), ['Other.md'])
        self.assertEqual(self.vault.read(name), '# An idea\n\n')
        with self.assertRaises(FileExistsError):
            self.vault.create_note('An idea')

    def test_containment(self):
        with self.assertRaises(ValueError):
            self.vault.save('../outside.md', 'no')
        with tempfile.TemporaryDirectory() as outside:
            Path(self.folder.name, 'escape').symlink_to(outside)
            with self.assertRaises(ValueError):
                self.vault.save('escape/note.md', 'no')

    def test_attachment_collisions(self):
        source = Path(self.folder.name, 'image.png')
        source.write_bytes(b'example')
        first = self.vault.attach(source)
        second = self.vault.attach(source)
        self.assertNotEqual(first, second)
        self.assertEqual(self.vault.path(second).read_bytes(), b'example')

    def test_nested_creation_and_rename_do_not_overwrite(self):
        folder = self.vault.create_entry('Projects', directory=True)
        note = self.vault.create_note('Idea', folder)
        text = self.vault.create_entry('todo.txt', folder)
        self.vault.save(text, 'keep this')
        with self.assertRaises(FileExistsError):
            self.vault.create_entry('todo.txt', folder)
        with self.assertRaises(FileExistsError):
            self.vault.rename(note, 'todo.txt')
        self.assertEqual(self.vault.read(text), 'keep this')
        renamed = self.vault.rename(folder, 'Work')
        self.assertEqual(renamed, 'Work')
        self.assertEqual(self.vault.read('Work/todo.txt'), 'keep this')
        with self.assertRaises(ValueError):
            self.vault.create_entry('../escape')
        with self.assertRaises(ValueError):
            self.vault.rename('.', 'Other')
