# Student Information System

A Django and PostgreSQL application for student and teacher records. Administrators manage records, courses, subjects, and sign-in accounts. Teachers can view, add, and edit student records; students can view their own profile.

Student IDs are generated as `26-SC-0001` for registrations in 2026. Teacher IDs use `T-SC-0001`. Both record forms have first, middle, and last name fields and display the combined full name in lists.

## Run locally

Use Python 3.14 and a running PostgreSQL database. From the repository root:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On a fresh checkout, fill in `DJANGO_SECRET_KEY` and `DB_PASSWORD` in `.env`. Generate a secret key with:

```powershell
.\venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Keep an existing local `.env` when updating a checkout. It is ignored by Git.

```powershell
.\venv\Scripts\python.exe student_system\manage.py migrate
.\venv\Scripts\python.exe student_system\manage.py createsuperuser
.\venv\Scripts\python.exe student_system\manage.py runserver
```

Open `http://127.0.0.1:8000/students/sign-in/`. Sign in with a username and password; the account determines access automatically.

## Deploy with Render and Neon

The repository includes a free-plan Render Blueprint in `render.yaml`. It uses an external PostgreSQL database, so records survive web-service restarts. It does not provision a paid Render database.

1. Push this repository to GitHub. Do not upload `.env`, `backups/`, `venv/`, or database files.
2. Create a project on the [Neon Free plan](https://neon.com/docs/introduction/plans). Copy its PostgreSQL connection URL, including `sslmode=require`.
3. In [Render Blueprints](https://dashboard.render.com/blueprints), create a Blueprint from the GitHub repository. Keep the web-service plan set to **Free**.
4. Put the Neon connection URL in the Blueprint's `DATABASE_URL` environment variable. Render generates `DJANGO_SECRET_KEY` and the initial `DJANGO_SUPERUSER_PASSWORD`; keep these values private.
5. Deploy. The build installs dependencies and collects static files. Startup runs migrations and creates `campus_admin` if that account does not already exist. Restarts do not reset its password.
6. Open the service's Render URL and sign in with `campus_admin` and the generated password from Render's environment settings. The health endpoint is `/healthz/`.

The hosted database starts with the course catalog and the administrator. Existing local records and passwords are not uploaded automatically. Importing local records is a separate database operation; keep exports out of GitHub.

The [Render Free plan](https://render.com/docs/free) can sleep after inactivity and has usage limits. Neon also has free-plan quotas. These services need their own connected accounts.

Production runs with debug disabled, HTTPS redirects, secure cookies, and WhiteNoise static file serving. Render's hostname is automatically allowed. For a custom domain, set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` to its hostname and HTTPS origin respectively.

The current sign-in and password-change flows do not send email. If email features are added, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_USE_TLS` in the hosting environment. Name-based addresses stored in records do not create mailboxes.

## Checks

```powershell
.\venv\Scripts\python.exe student_system\manage.py check
.\venv\Scripts\python.exe student_system\manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe student_system\manage.py test students --noinput
```

Tests use a separate PostgreSQL test database. GitHub Actions runs these checks with PostgreSQL on Linux. The Render startup command runs Gunicorn on Linux; local Windows development uses Django's `runserver`.
