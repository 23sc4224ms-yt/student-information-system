"""
WSGI config for student_system project.

It exposes the WSGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/wsgi/
"""

import os
from pathlib import Path
import sys

from django.core.wsgi import get_wsgi_application

# Serverless loaders start at the repository root, above manage.py.
JCR_PROJECT_DIRECTORY = str(Path(__file__).resolve().parent.parent)
if JCR_PROJECT_DIRECTORY not in sys.path:
    sys.path.insert(0, JCR_PROJECT_DIRECTORY)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'student_system.settings')

application = get_wsgi_application()
