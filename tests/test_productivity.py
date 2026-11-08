import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt, QMimeData, QUrl, QThreadPool
from PySide6.QtGui import QTextCursor, QImage, QColor
from PySide6.QtWidgets import QApplication, QMessageBox
from PySide6.QtTest import QTest
from folio.app import Window
from folio.productivity import format_markdown, QuickSwitcher


class ProductivityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, self.temp.name+'/config')
        self.root = Path(self.temp.name)/'vault'
        self.root.mkdir()
        (self.root/'Folder').mkdir()
        (self.root/'note.md').write_text('# Original')
        (self.root/'Backlink.md').write_text('Read [[note]]')
        self.window = Window()
        self.window.load_vault(self.root)
        self.window.reveal_entry('note.md')
        self.addCleanup(self.finish)

    def finish(self):
        self.window.close()
        QThreadPool.globalInstance().waitForDone(3000)
        self.app.processEvents()

    def wait_for(self, predicate):
        deadline = time.monotonic()+3
        while not predicate() and time.monotonic()<deadline:
            QTest.qWait(15)
        self.assertTrue(predicate())

    def test_formatting_and_undo(self):
        editor = self.window.editor
        editor.setPlainText('hello')
        cursor = editor.textCursor()
        cursor.select(QTextCursor.Document)
        editor.setTextCursor(cursor)
        format_markdown(editor, 'bold')
        self.assertEqual(editor.toPlainText(), '**hello**')
        editor.undo()
        self.assertEqual(editor.toPlainText(), 'hello')
        format_markdown(editor, 'task')
        self.assertEqual(editor.toPlainText(), '- [ ] hello')

    def test_favorites_recent_and_clickable_backlinks(self):
        w = self.window
        w.toggle_current_favorite()
        self.assertIn([str(self.root), 'note.md'], w.references('favorites'))
        self.wait_for(lambda: 'href=' in w.backlinks.text())
        w.open_backlink('Backlink.md')
        self.assertEqual(w.current, 'Backlink.md')
        self.assertEqual(w.references('recent')[0], [str(self.root), 'Backlink.md'])
        w.open_reference(str(self.root), 'note.md')
        self.assertTrue(w.favorite_button.property('favorite'))

    def test_quick_switcher_finds_and_opens(self):
        dialog = QuickSwitcher(self.window)
        try:
            dialog.query.setText('Backlink')
            dialog.search()
            self.wait_for(lambda: dialog.results.count()==1)
            dialog.open_current()
            self.assertEqual(self.window.current, 'Backlink.md')
            shortcuts = [action.shortcut().toString() for action in self.window.actions()]
            self.assertIn('Ctrl+Shift+P', shortcuts)
        finally:
            dialog.reject()

    def test_drop_move_import_and_no_overwrite(self):
        w = self.window
        w.toggle_current_favorite()
        import json
        mime = QMimeData()
        mime.setData('application/x-folio-entry', json.dumps([str(self.root), 'note.md']).encode())
        folder = next(w.files.topLevelItem(0).child(i) for i in range(w.files.topLevelItem(0).childCount())
                      if w.files.topLevelItem(0).child(i).text(0)=='Folder')
        with patch('folio.app.QMessageBox.question', return_value=QMessageBox.Yes):
            w.drop_entries(mime, folder)
        self.assertEqual((self.root/'Backlink.md').read_text(), 'Read [[Folder/note.md]]')
        self.assertEqual(w.current, 'Folder/note.md')
        self.assertTrue((self.root/'Folder/note.md').exists())
        self.assertIn([str(self.root), 'Folder/note.md'], w.references('favorites'))
        external = Path(self.temp.name)/'outside.txt'
        external.write_text('Imported')
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(str(external))])
        w.drop_entries(mime, w.files.topLevelItem(0))
        w.drop_entries(mime, w.files.topLevelItem(0))
        self.assertEqual((self.root/'outside.txt').read_text(), 'Imported')
        self.assertTrue((self.root/'outside-2.txt').exists())
        self.assertTrue(external.exists())

    def test_watcher_refresh_reload_and_unsaved_conflict(self):
        w = self.window
        (self.root/'added.txt').write_text('new')
        self.wait_for(lambda: any(w.files.topLevelItem(0).child(i).text(0)=='added.txt'
                                 for i in range(w.files.topLevelItem(0).childCount())))
        (self.root/'note.md').write_text('# External version')
        self.wait_for(lambda: w.editor.toPlainText()=='# External version')
        w.editor.setPlainText('# My unsaved version')
        (self.root/'note.md').write_text('# Other editor')
        self.wait_for(lambda: w.external_conflict)
        self.assertEqual(w.editor.toPlainText(), '# My unsaved version')
        with patch.object(w, 'conflict_choice', return_value='cancel'):
            self.assertFalse(w.save())
        self.assertEqual((self.root/'note.md').read_text(), '# Other editor')
        with patch.object(w, 'conflict_choice', return_value='reload'):
            self.assertTrue(w.save())
        self.assertEqual(w.editor.toPlainText(), '# Other editor')

    def test_zoom_fit_and_original_size(self):
        w = self.window
        image = QImage(1800, 1000, QImage.Format_RGB32)
        image.fill(QColor('#7daea3'))
        image.save(str(self.root/'photo.png'))
        w.select_file('photo.png')
        w.show()
        self.app.processEvents()
        viewer = w.image_preview
        fit = viewer.canvas.image_rect()
        viewer.set_zoom(1.0)
        self.assertEqual(viewer.canvas.image_rect().width(), 1800)
        viewer.change_zoom(1.25)
        self.assertEqual(viewer.zoom_label.text(), '125%')
        viewer.set_zoom(None)
        self.assertAlmostEqual(viewer.canvas.image_rect().width(), fit.width())

    def test_move_rejects_overwrite_and_descendant(self):
        vault = self.window.vault
        (self.root/'Folder/note.md').write_text('Do not overwrite')
        with self.assertRaises(FileExistsError):
            vault.move_entry('note.md', 'Folder')
        self.assertEqual((self.root/'Folder/note.md').read_text(), 'Do not overwrite')
        (self.root/'Folder/Sub').mkdir()
        with self.assertRaises(ValueError):
            vault.move_entry('Folder', 'Folder/Sub')
        self.assertTrue((self.root/'Folder/Sub').is_dir())

    def test_external_deletion_closes_clean_document(self):
        w = self.window
        (self.root/'note.md').unlink()
        self.wait_for(lambda: w.current is None)
        self.assertFalse((self.root/'note.md').exists())

    def test_conflict_copy_keeps_disk_and_editor_versions(self):
        w = self.window
        w.editor.setPlainText('my version')
        (self.root/'note.md').write_text('disk version')
        with patch.object(w, 'conflict_choice', return_value='copy'):
            self.assertTrue(w.save())
        self.assertEqual(w.editor.toPlainText(), 'disk version')
        self.assertEqual((self.root/'note.md').read_text(), 'disk version')
        self.assertEqual((self.root/'note (Folio copy).md').read_text(), 'my version')

    def test_find_replace_wraps_and_replaces_as_one_undo(self):
        w = self.window
        w.editor.setPlainText('😀 One two ONE')
        w.show()
        w.activateWindow()
        self.app.processEvents()
        QTest.keyClick(w.editor, Qt.Key_F, Qt.ControlModifier)
        panel = w.find_replace
        self.assertTrue(panel.isVisible())
        panel.query.setText('one')
        panel.update_count()
        self.assertEqual(panel.count.text(), '2 matches')
        panel.navigate(backward=True)
        self.assertEqual(w.editor.textCursor().selectedText(), 'ONE')
        panel.navigate()
        self.assertEqual(w.editor.textCursor().selectedText(), 'One')
        panel.replacement.setText('three')
        panel.replace_all()
        self.assertEqual(w.editor.toPlainText(), '😀 three two three')
        w.editor.undo()
        self.assertEqual(w.editor.toPlainText(), '😀 One two ONE')
        QTest.keyClick(panel.query, Qt.Key_Escape)
        self.assertFalse(panel.isVisible())
