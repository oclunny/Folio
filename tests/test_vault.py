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

    def test_save_preserves_mode_and_copy_preserves_both_versions(self):
        vault = self.vault
        vault.save('Existing.MD', 'old')
        vault.path('Existing.MD').chmod(0o640)
        vault.save('Existing.MD', 'disk')
        self.assertEqual(vault.path('Existing.MD').stat().st_mode & 0o777, 0o640)
        self.assertEqual(vault.save_copy('Existing.MD', 'first'), 'Existing (Folio copy).MD')
        self.assertEqual(vault.save_copy('Existing.MD', 'second'), 'Existing (Folio copy 2).MD')
        self.assertEqual(vault.read('Existing.MD'), 'disk')
        self.assertEqual(vault.read('Existing (Folio copy).MD'), 'first')

    def test_duplicate_wiki_links_and_folder_rename(self):
        vault = self.vault
        vault.save('Work/Idea.MD', 'work')
        vault.save('Home/Idea.md', 'home')
        vault.save('Work/Local.md', '[[Idea]]')
        original = b'```\r\n[[Work/Idea]]\r\n```\r\n[[Work/Idea|Alias]] and `[[Work/Idea]]`\r\n'
        vault.path('References.md').write_bytes(original)
        self.assertEqual(vault.link_candidates('Idea'), ['Home/Idea.md', 'Work/Idea.MD'])
        self.assertEqual(vault.link_candidates('Idea', 'Work/Local.md'), ['Work/Idea.MD'])
        self.assertEqual(vault.backlinks('Work/Idea.MD'), ['References.md', 'Work/Local.md'])
        updates = list(vault.wiki_link_updates('Work', 'Archive'))
        vault.rename('Work', 'Archive')
        self.assertEqual(vault.apply_wiki_link_updates(updates), [])
        self.assertEqual(vault.path('References.md').read_bytes(),
                         original.replace(b'[[Work/Idea|Alias]]', b'[[Archive/Idea.MD|Alias]]'))
        self.assertEqual(vault.backlinks('Archive/Idea.MD'), ['Archive/Local.md', 'References.md'])

    def test_index_searches_past_browser_cap_and_updates_changed_notes(self):
        vault = self.vault
        for index in range(2001):
            vault.path(f'file-{index:04}.txt').touch()
        vault.save('Last.MD', 'initial needle')
        self.assertEqual(vault.scan('initial needle'), (['Last.MD'], [], False))
        vault.save('Last.MD', 'new needle')
        self.assertEqual(vault.scan('initial needle')[0], [])
        self.assertEqual(vault.scan('new needle')[0], ['Last.MD'])
        vault.path('Last.MD').unlink()
        self.assertEqual(vault.scan('new needle')[0], [])
