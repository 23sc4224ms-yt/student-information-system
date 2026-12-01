"""
ASGI config for student_system project.

It exposes the ASGI callable as a module-level variable named ``application``.

For more information on this file, see
https://docs.djangoproject.com/en/6.1/howto/deployment/asgi/
"""

import os
from pathlib import Path
import sys

from django.core.asgi import get_asgi_application

JCR_PROJECT_DIRECTORY = str(Path(__file__).resolve().parent.parent)
if JCR_PROJECT_DIRECTORY not in sys.path:
    sys.path.insert(0, JCR_PROJECT_DIRECTORY)

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'student_system.settings')

application = get_asgi_application()
