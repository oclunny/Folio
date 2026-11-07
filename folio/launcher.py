"""Register this checkout in the current Linux user's application menu."""
import os
from pathlib import Path
from shutil import which
from tempfile import NamedTemporaryFile

from PySide6.QtCore import QProcess, QSettings
from .icons import app_icon_path


def desktop_value(value):
    return str(value).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')


def exec_argument(path):
    # Exec has a separate quoting layer on top of desktop-entry escaping.
    argument = str(path).replace('%', '%%')
    for character in ('\\', '"', '`', '$'):
        argument = argument.replace(character, '\\' + character)
    return desktop_value(f'"{argument}"')


PROJECT = Path(__file__).resolve().parents[1]


def launcher_path():
    data_home = Path(os.environ.get('XDG_DATA_HOME') or Path.home() / '.local/share')
    return data_home / 'applications/folio.desktop'


def sync_launcher_icon(name):
    launcher = launcher_path()
    try:
        contents = launcher.read_text(encoding='utf-8')
    except FileNotFoundError:
        return
    lines = contents.splitlines(keepends=True)
    if f'Path={desktop_value(PROJECT)}' not in contents.splitlines():
        return
    for index, line in enumerate(lines):
        if line.startswith('Icon='):
            updated = f'Icon={desktop_value(app_icon_path(name))}\n'
            if line == updated:
                return
            lines[index] = updated
            # Replace atomically so desktop indexers always see a complete entry.
            with NamedTemporaryFile(mode='w', encoding='utf-8', dir=launcher.parent,
                                    prefix='.folio-', delete=False) as stream:
                temporary = Path(stream.name)
                try:
                    stream.writelines(lines)
                    stream.close()
                    temporary.chmod(launcher.stat().st_mode & 0o777)
                    temporary.replace(launcher)
                finally:
                    temporary.unlink(missing_ok=True)
            # Plasma reloads task icons when its desktop-entry index changes.
            desktops = os.environ.get('XDG_CURRENT_DESKTOP', '').upper().split(':')
            if 'KDE' in desktops:
                rebuild = which('kbuildsycoca6') or which('kbuildsycoca5')
                if rebuild:
                    QProcess.startDetached(rebuild, [])
            return


def main():
    project = PROJECT
    python = project / '.venv/bin/python'
    launcher = launcher_path()
    launcher.parent.mkdir(parents=True, exist_ok=True)
    icon = app_icon_path(QSettings('Folio', 'Folio').value('appearance/icon', 'Editorial'))
    launcher.write_text(
        '[Desktop Entry]\n'
        'Type=Application\n'
        'Name=Folio\n'
        'Comment=Local notes and files\n'
        f'Exec={exec_argument(python)} -m folio\n'
        f'Path={desktop_value(project)}\n'
        f'Icon={desktop_value(icon)}\n'
        'Terminal=false\n'
        'Categories=Office;\n',
        encoding='utf-8',
    )
    print(f'Installed Folio launcher at {launcher}')


if __name__ == '__main__':
    main()
