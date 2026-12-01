"""Migrate PostgreSQL, create the initial administrator, then serve Django."""

import os
from pathlib import Path
import subprocess
import sys


project = Path(__file__).resolve().parent.parent / 'student_system'
manage = str(project / 'manage.py')
subprocess.run([sys.executable, manage, 'migrate', '--noinput'], check=True)
subprocess.run([sys.executable, manage, 'bootstrap_admin'], check=True)
os.chdir(project)
os.execvp('gunicorn', [
    'gunicorn', 'student_system.wsgi:application',
    '--bind', f'0.0.0.0:{int(os.environ.get("PORT", "10000"))}',
    '--workers', str(max(1, int(os.environ.get('WEB_CONCURRENCY', '2')))),
    '--threads', '2', '--timeout', '60',
    '--access-logfile', '-', '--error-logfile', '-',
])
