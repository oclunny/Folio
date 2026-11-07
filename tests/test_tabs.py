import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
from PySide6.QtCore import QPoint, QPointF, QSettings, Qt
from PySide6.QtGui import QTextCursor, QWheelEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton, QTabBar
from folio.app import Window
from folio.preferences import Preferences


class TabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = QApplication.instance() or QApplication([])

    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        QSettings.setPath(QSettings.NativeFormat, QSettings.UserScope, temporary.name)
        self.root = Path(temporary.name) / 'vault'
        self.root.mkdir()
        (self.root / 'first.txt').write_text('First document', encoding='utf-8')
        (self.root / 'second.txt').write_text('Second document', encoding='utf-8')
        self.window = Window()
        self.addCleanup(self.window.close)
        self.window.load_vault(self.root)

    def test_session_restores_tab_order_active_file_and_cursor(self):
        w = self.window
        settings = Preferences(w)
        self.assertFalse(settings.restore_session.isChecked())
        settings.restore_session.setChecked(True)
        settings.close()
        w.select_file('first.txt')
        w.select_file('second.txt')
        cursor = w.editor.textCursor()
        cursor.setPosition(6)
        w.editor.setTextCursor(cursor)
        w.tabs.moveTab(1, 0)
        w.tabs.setCurrentIndex(1)
        self.assertTrue(w.close())

        restored = Window()
        self.addCleanup(restored.close)
        restored.show()
        QTest.qWait(30)
        self.assertEqual([restored.tabs.tabData(i)[1] for i in range(restored.tabs.count())],
                         ['second.txt', 'first.txt'])
        self.assertEqual(restored.current, 'first.txt')
        restored.tabs.setCurrentIndex(0)
        self.assertEqual(restored.editor.textCursor().position(), 6)

        settings = Preferences(restored)
        settings.restore_session.setChecked(False)
        settings.close()
        restored.close()
        fresh = Window()
        self.addCleanup(fresh.close)
        QTest.qWait(20)
        self.assertEqual(fresh.tabs.count(), 0)
        self.assertIn(str(self.root), fresh.vaults)

    def test_session_skips_deleted_active_file(self):
        w = self.window
        w.settings.setValue('session/restore', True)
        w.select_file('first.txt')
        w.select_file('second.txt')
        w.close()
        (self.root / 'second.txt').unlink()

        restored = Window()
        self.addCleanup(restored.close)
        QTest.qWait(20)
        self.assertEqual(restored.tabs.count(), 1)
        self.assertEqual(restored.current, 'first.txt')

    def test_switch_preserves_selection_saves_edits_and_reuses_tab(self):
        w = self.window
        w.select_file('first.txt')
        w.editor.setPlainText('First document edited')
        cursor = w.editor.textCursor()
        cursor.setPosition(1)
        cursor.setPosition(5, QTextCursor.KeepAnchor)
        w.editor.setTextCursor(cursor)
        w.select_file('second.txt')
        self.assertEqual((self.root / 'first.txt').read_text(), 'First document edited')
        w.tabs.setCurrentIndex(0)
        self.assertEqual(w.current, 'first.txt')
        self.assertEqual(w.editor.textCursor().selectedText(), 'irst')
        w.select_file('second.txt')
        self.assertEqual(w.tabs.count(), 2)
        w.close_file()
        self.assertEqual(w.current, 'first.txt')
        self.assertEqual(w.tabs.count(), 1)

    def test_failed_save_keeps_active_tab_and_text(self):
        w = self.window
        w.select_file('first.txt')
        w.select_file('second.txt')
        w.editor.setPlainText('Unsaved')
        with patch.object(w, 'save', return_value=False):
            w.tabs.setCurrentIndex(0)
            self.assertFalse(w.close_file())
        self.assertEqual(w.tabs.currentIndex(), 1)
        self.assertEqual(w.current, 'second.txt')
        self.assertEqual(w.editor.toPlainText(), 'Unsaved')

    def test_overflow_scrolls_and_close_button_stays_inside_its_tab(self):
        w = self.window
        w.show()
        for number in range(20):
            name = f'Working document {number:02}.txt'
            (self.root / name).touch()
            w.select_file(name)
        QTest.qWait(30)
        bar = w.tabs
        scroll = w.tab_strip.scroll
        self.assertTrue(scroll.isVisible())
        self.assertLess(bar.tabRect(bar.currentIndex()).right(),
                        scroll.value() + w.tab_strip.area.viewport().width())
        start = scroll.value()
        self.assertGreater(start, 100)
        point = QPointF(40, 16)
        wheel = QWheelEvent(point, point, QPoint(), QPoint(0, 120), Qt.NoButton,
                            Qt.NoModifier, Qt.NoScrollPhase, False)
        self.app.sendEvent(bar, wheel)
        QTest.qWait(45)
        self.assertLess(scroll.value(), start)
        self.assertGreater(scroll.value(), start - 96)
        QTest.qWait(160)
        self.assertEqual(scroll.value(), start - 96)
        touch = QWheelEvent(point, point, QPoint(7, 0), QPoint(), Qt.NoButton,
                            Qt.NoModifier, Qt.ScrollUpdate, False)
        self.app.sendEvent(bar, touch)
        self.assertEqual(scroll.value(), start - 103)
        self.assertEqual(w.current, 'Working document 19.txt')
        for index in range(bar.count()):
            self.assertFalse(bar.tabIcon(index).isNull())
            slot = bar.tabButton(index, QTabBar.RightSide)
            button = slot.findChild(QPushButton)
            self.assertTrue(bar.tabRect(index).adjusted(0, 0, -6, 0)
                            .contains(button.geometry().translated(slot.pos())))
        bar.moveTab(17, 18)
        key = tuple(bar.tabData(17))
        bar.tabButton(17, QTabBar.RightSide).findChild(QPushButton).click()
        self.assertEqual(w.tab_index(key), -1)
        self.assertEqual(bar.count(), 19)

    def test_close_vault_only_removes_its_tabs(self):
        w = self.window
        w.select_file('first.txt')
        w.select_file('second.txt')
        other = self.root.parent / 'other'
        other.mkdir()
        (other / 'first.txt').write_text('Different vault', encoding='utf-8')
        w.load_vault(other)
        w.select_file('first.txt')
        self.assertEqual(w.tabs.count(), 3)
        w.tabs.setCurrentIndex(0)
        w.close_vault(str(self.root))
        self.assertEqual(w.tabs.count(), 1)
        self.assertEqual(w.document_vault.root, other)
        self.assertEqual(w.editor.toPlainText(), 'Different vault')
