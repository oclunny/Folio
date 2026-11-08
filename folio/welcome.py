"""The welcome page and its rotating Folio tips."""
from PySide6.QtCore import Qt, QEvent, QPropertyAnimation, QSequentialAnimationGroup, QSize, QTimer
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget,
)
from .icons import file_icon

TIPS = (
    'Did you know? Type [[Note title]] to link to another note in your vault.',
    'Did you know? Press Enter in the vault browser to open a file or toggle a folder.',
    'Did you know? You can keep several vaults open and search them all at once.',
    'Did you know? Star a file to keep it within reach in Favorites.',
    'Did you know? Ctrl+Shift+P opens the Quick Switcher to jump to a file.',
)


class Welcome(QWidget):
    def __init__(self, choose_vault, choose_file):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addStretch()
        center = QWidget()
        intro = QVBoxLayout(center)
        intro.setContentsMargins(0, 0, 0, 0)
        intro.setSpacing(14)

        headline = QLabel('A home for your notes and files')
        headline.setObjectName('hero')
        headline.setAlignment(Qt.AlignCenter)
        headline.setWordWrap(True)
        intro.addWidget(headline)
        description = QLabel('Write, link ideas, and keep your files together in a folder you own.')
        description.setObjectName('welcomeText')
        description.setAlignment(Qt.AlignCenter)
        description.setWordWrap(True)
        intro.addWidget(description)

        actions = QHBoxLayout()
        actions.setSpacing(12)
        self.action_icons = {}
        for label, kind, callback in [('Choose a vault…', 'vault', choose_vault),
                                      ('Open a file…', 'file', choose_file)]:
            button = QPushButton(label)
            button.setObjectName('welcomeAction')
            button.setFixedWidth(168)
            button.setIconSize(QSize(17, 17))
            button.clicked.connect(callback)
            actions.addWidget(button)
            self.action_icons[kind] = button
        self.update_action_icons()
        intro.addLayout(actions)
        actions.setAlignment(Qt.AlignCenter)

        intro.addSpacing(16)
        caption = QLabel('FOLIO TIP')
        caption.setObjectName('welcomeTipCaption')
        caption.setAlignment(Qt.AlignCenter)
        intro.addWidget(caption)

        self.tip_index = 0
        self.tip = QLabel(TIPS[0])
        self.tip.setObjectName('welcomeTip')
        self.tip.setWordWrap(True)
        self.tip.setAlignment(Qt.AlignHCenter | Qt.AlignTop)
        self.tip.setMinimumHeight(56)
        self.tip.setMaximumWidth(480)
        intro.addWidget(self.tip, alignment=Qt.AlignHCenter)
        layout.addWidget(center)
        layout.addStretch()

        self.opacity = QGraphicsOpacityEffect(self.tip)
        self.opacity.setOpacity(1)
        self.tip.setGraphicsEffect(self.opacity)
        self.transition = QSequentialAnimationGroup(self)
        for start, end in [(1, 0), (0, 1)]:
            fade = QPropertyAnimation(self.opacity, b'opacity')
            fade.setStartValue(start)
            fade.setEndValue(end)
            fade.setDuration(180)
            self.transition.addAnimation(fade)
        self.transition.animationAt(0).finished.connect(self.advance_tip)
        self.timer = QTimer(self)
        self.timer.setInterval(9000)
        self.timer.timeout.connect(self.transition.start)

    def advance_tip(self):
        self.tip_index = (self.tip_index + 1) % len(TIPS)
        self.tip.setText(TIPS[self.tip_index])

    def update_action_icons(self):
        color = self.palette().color(QPalette.Text).name()
        for kind, button in self.action_icons.items():
            button.setIcon(file_icon(kind, color))

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.PaletteChange:
            self.update_action_icons()

    def showEvent(self, event):
        super().showEvent(event)
        self.timer.start()

    def hideEvent(self, event):
        self.timer.stop()
        self.transition.stop()
        self.opacity.setOpacity(1)
        super().hideEvent(event)
