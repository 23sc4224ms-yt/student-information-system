from io import StringIO
import os
from pathlib import Path
import secrets
import subprocess
import sys
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, TestCase
from django.urls import reverse


class JCRProductionConfigurationTests(SimpleTestCase):
    def test_serverless_entrypoints_load_from_the_repository_root(self):
        root = Path(__file__).resolve().parents[2]
        env = dict(
            os.environ, DJANGO_DEBUG='false', DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
            DATABASE_URL='postgresql://deployment_check:unused@127.0.0.1:5432/deployment_check',
            VERCEL='1', VERCEL_URL='entrypoint-check.vercel.app',
        )
        for filename in ('wsgi.py', 'asgi.py'):
            with self.subTest(entrypoint=filename):
                entrypoint = root / 'student_system' / 'student_system' / filename
                code = (
                    'import importlib.util, sys; '
                    'spec=importlib.util.spec_from_file_location("deployed_entrypoint",sys.argv[1]); '
                    'module=importlib.util.module_from_spec(spec); spec.loader.exec_module(module); '
                    'assert callable(module.application); '
                    'from django.test import Client; '
                    'response=Client().get("/healthz/",secure=True,HTTP_HOST="entrypoint-check.vercel.app"); '
                    'assert response.status_code==200 and response.content==b"ok"'
                )
                result = subprocess.run(
                    [sys.executable, '-c', code, str(entrypoint)], cwd=root, env=env,
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_production_security_checks_pass_without_accessing_the_database(self):
        manage = Path(__file__).resolve().parents[1] / 'manage.py'
        env = dict(
            os.environ,
            DJANGO_DEBUG='false',
            DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
            DATABASE_URL='postgresql://deployment_check:unused@127.0.0.1:5432/deployment_check',
            VERCEL='1',
            VERCEL_URL='deployment-check.vercel.app',
        )
        result = subprocess.run(
            [sys.executable, str(manage), 'check', '--deploy', '--fail-level', 'WARNING'],
            env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_preview_build_does_not_write_to_the_production_database(self):
        root = Path(__file__).resolve().parents[2]
        env = dict(
            os.environ,
            DJANGO_DEBUG='false',
            DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
            DATABASE_URL='postgresql://deployment_check:unused@127.0.0.1:5432/deployment_check',
            VERCEL='1', VERCEL_ENV='preview', VERCEL_URL='preview-check.vercel.app',
        )
        result = subprocess.run(
            [sys.executable, str(root / 'scripts' / 'build.py')],
            env=env, capture_output=True, text=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('administrator creation skipped', result.stdout)

    def test_health_endpoint_is_accessible_without_signing_in(self):
        response = self.client.get(reverse('healthz'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, b'ok')


class JCRBootstrapAdministratorTests(TestCase):
    password = 'Hosted!Campus!Pass!83472'

    def bootstrap(self, password=None):
        with patch.dict(os.environ, {
            'DJANGO_SUPERUSER_USERNAME': 'hosted_admin',
            'DJANGO_SUPERUSER_PASSWORD': password if password is not None else self.password,
        }):
            call_command('bootstrap_admin', stdout=StringIO())

    def test_initial_admin_has_a_hashed_password_and_restarts_do_not_reset_it(self):
        self.bootstrap()
        user = get_user_model().objects.get(username='hosted_admin')
        self.assertTrue(user.is_active and user.is_staff and user.is_superuser)
        self.assertNotEqual(user.password, self.password)
        self.assertTrue(user.check_password(self.password))
        self.bootstrap(password='Different!Deployment!Pass!5298')
        user.refresh_from_db()
        self.assertTrue(user.check_password(self.password))
        self.assertEqual(get_user_model().objects.count(), 1)

    def test_weak_or_missing_password_cannot_create_an_administrator(self):
        for password in ('', 'admin123'):
            with self.subTest(password=password), self.assertRaises(CommandError):
                self.bootstrap(password=password)
        self.assertFalse(get_user_model().objects.exists())

    def test_existing_regular_account_cannot_be_promoted_by_bootstrap(self):
        user = get_user_model().objects.create_user('hosted_admin', password=self.password)
        with self.assertRaises(CommandError):
            self.bootstrap()
        user.refresh_from_db()
        self.assertFalse(user.is_staff or user.is_superuser)
