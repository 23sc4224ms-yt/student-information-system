"""Prepare the production Neon database during Vercel's Django build."""

import os
from pathlib import Path
import subprocess
import sys


root = Path(__file__).resolve().parent.parent
manage = str(root / 'student_system' / 'manage.py')
subprocess.run([sys.executable, manage, 'check', '--deploy', '--fail-level', 'WARNING'], check=True)

# Preview builds must not apply changes to a shared production database.
if os.environ.get('VERCEL_ENV') == 'production':
    subprocess.run([sys.executable, manage, 'migrate', '--noinput'], check=True)
    subprocess.run([sys.executable, manage, 'bootstrap_admin'], check=True)
else:
    print('Preview build: database migrations and administrator creation skipped.')

# The native Vercel Django preset installs dependencies and runs collectstatic.
