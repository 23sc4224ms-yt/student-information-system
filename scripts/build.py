"""Render build: install the pinned dependencies and collect static assets."""

from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parent.parent
subprocess.run([sys.executable, '-m', 'pip', 'install', '-r', str(root / 'requirements.txt')], check=True)
subprocess.run([sys.executable, str(root / 'student_system' / 'manage.py'), 'collectstatic', '--noinput'], check=True)
