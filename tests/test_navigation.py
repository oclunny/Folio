import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QSettings, Qt, QPoint, QPointF, QThreadPool
from PySide6.QtGui import QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from folio.app import Window


class NavigationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def test_arrow_repeat_coalesces_previews_and_wheel_is_small(self):
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp+'/config')
            root = Path(tmp)/'vault'
            root.mkdir()
            for i in range(40):
                (root/f'{i:02}.txt').write_text('A note')
            w = Window()
            try:
                w.load_vault(root)
                w.show()
                self.app.processEvents()
                w.files.setCurrentItem(w.files.topLevelItem(0).child(0))
                with patch.object(w, 'select_file', wraps=w.select_file) as select:
                    for _ in range(8):
                        QTest.keyClick(w.files, Qt.Key_Down)
                    self.assertEqual(select.call_count, 0)
                    QTest.qWait(160)
                    self.assertEqual(select.call_count, 1)
                self.assertEqual(w.current, '08.txt')
                bar = w.files.verticalScrollBar()
                bar.setValue(0)
                position = QPointF(w.files.viewport().rect().center())
                wheel = QWheelEvent(position, position, QPoint(), QPoint(0, -120),
                                    Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
                QApplication.sendEvent(w.files.viewport(), wheel)
                QTest.qWait(160)
                self.assertGreater(bar.value(), 0)
                self.assertLessEqual(bar.value(), 24)
                # Closing before the delayed preview must not reopen a file.
                QTest.keyClick(w.files, Qt.Key_Down)
                w.close_file()
                QTest.qWait(160)
                self.assertEqual(w.current, '00.txt')
            finally:
                w.close()
                QThreadPool.globalInstance().waitForDone(3000)

    def test_images_follow_arrow_selection_and_ignore_stale_decodes(self):
        from PySide6.QtGui import QImage, QColor
        from folio.image_preview import decode_image
        import time
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp+'/config')
            root = Path(tmp)/'vault'
            root.mkdir()
            for i in range(8):
                image = QImage(320, 200, QImage.Format_RGB32)
                image.fill(QColor.fromHsv(i*30, 150, 180))
                image.save(str(root/f'{i:02}.png'))
            w = Window()
            try:
                w.load_vault(root)
                w.show()
                self.app.processEvents()
                w.files.setCurrentItem(w.files.topLevelItem(0).child(0))

                def slow_decode(path):
                    time.sleep(.04)
                    return decode_image(path)

                with patch('folio.image_preview.decode_image', side_effect=slow_decode):
                    for _ in range(6):
                        QTest.keyClick(w.files, Qt.Key_Down)
                        QTest.qWait(10)
                    self.assertEqual(w.current, '06.png')
                    deadline = time.monotonic()+2
                    while w.image_preview.job is not None and time.monotonic()<deadline:
                        QTest.qWait(10)
                    self.assertEqual(w.image_preview.path, root/'06.png')
                    self.assertFalse(w.image_preview.canvas.pixmap.isNull())
                    self.assertTrue(w.image_preview.open_button.isEnabled())
                    self.assertLessEqual(len(w.image_preview.cache), 4)
                    QTest.keyClick(w.files, Qt.Key_Down)
                    w.close_file()
                    QTest.qWait(150)
                    self.assertEqual(w.current, '06.png')
                    self.assertEqual(w.image_preview.path, root/'06.png')
                    self.assertFalse(w.image_preview.canvas.pixmap.isNull())
            finally:
                w.close()
                QThreadPool.globalInstance().waitForDone(3000)

    def test_vault_shortcuts_toggle_folders_and_open_files_without_leaving_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, tmp+'/config')
            root = Path(tmp)/'vault'
            folder = root/'Folder'
            folder.mkdir(parents=True)
            (folder/'note.txt').write_text('A note')
            w = Window()
            try:
                w.load_vault(root)
                w.show()
                w.activateWindow()
                self.app.processEvents()
                tree = w.files
                QTest.keyClick(w, Qt.Key_E, Qt.ControlModifier | Qt.ShiftModifier)
                self.assertTrue(tree.hasFocus())
                QTest.keyClick(tree, Qt.Key_Down)
                QTest.keyClick(tree, Qt.Key_Return)
                self.app.processEvents()
                self.assertTrue(tree.currentItem().isExpanded())
                QTest.keyClick(tree, Qt.Key_Enter, Qt.KeypadModifier)
                self.assertFalse(tree.currentItem().isExpanded())
                QTest.keyClick(tree, Qt.Key_Right)
                self.app.processEvents()
                QTest.keyClick(tree, Qt.Key_Down)
                QTest.keyClick(tree, Qt.Key_Return)
                self.assertEqual(w.current, 'Folder/note.txt')
                self.assertFalse(w.navigation_timer.isActive())
                QTest.keyClick(tree, Qt.Key_E, Qt.ControlModifier | Qt.AltModifier)
                self.assertTrue(w.editor.hasFocus())
                QTest.keyClick(w.editor, Qt.Key_End)
                QTest.keyClick(w.editor, Qt.Key_Return)
                self.assertEqual(w.editor.toPlainText(), 'A note\n')
            finally:
                w.close()
                QThreadPool.globalInstance().waitForDone(3000)
