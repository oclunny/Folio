"""Register this checkout in the current Linux user's application menu."""
from pathlib import Path
import subprocess


def main():
    project = Path(__file__).resolve().parents[1]
    python = project / '.venv/bin/python'
    if not python.is_file():
        raise SystemExit('Set up the Folio virtual environment using the README first.')
    if subprocess.run([str(python), '-c', 'import PySide6'], check=False).returncode:
        raise SystemExit('Install requirements.txt into the Folio virtual environment first.')
    raise SystemExit(subprocess.call([str(python), '-m', 'folio.launcher'], cwd=project))


if __name__ == '__main__':
    main()
