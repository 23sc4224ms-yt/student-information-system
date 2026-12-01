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

## Deploy with Vercel and Neon

The repository uses Vercel's native Django preset in `vercel.json` and PostgreSQL on Neon. Keep the Vercel project on the Hobby plan and the Neon project on the Free plan.

1. Push this repository to GitHub. Do not upload `.env`, `backups/`, `venv/`, or database files.
2. Create a project on the [Neon Free plan](https://neon.com/docs/introduction/plans). Copy its PostgreSQL connection URL, including `sslmode=require`.
3. In [Vercel New Project](https://vercel.com/new), import this GitHub repository. Use the Django framework preset and the repository root as the Root Directory. Django's `manage.py` is in the `student_system/` subdirectory.
4. Set these environment variables for **Production** before deploying:

   | Variable | Value |
   | --- | --- |
   | `DATABASE_URL` | Neon PostgreSQL connection URL with `sslmode=require` |
   | `DJANGO_DEBUG` | `false` |
   | `DJANGO_SECRET_KEY` | A newly generated random secret key |
   | `DJANGO_SUPERUSER_USERNAME` | `campus_admin` |
   | `DJANGO_SUPERUSER_PASSWORD` | A strong private password for the initial administrator |

5. Deploy. The production build runs security checks, migrations, and initial administrator creation. Vercel installs dependencies and collects static files using its Django preset. Further deployments do not reset existing passwords.
6. Open the Vercel project URL and sign in with the configured administrator credentials. The health endpoint is `/healthz/`.

The hosted database starts with the course catalog and the administrator. Existing local records and passwords are not uploaded automatically. Importing local records is a separate database operation; keep exports out of GitHub.

Preview builds skip migrations and administrator creation, so they cannot modify a shared production database during a build. Set up a separate Neon branch and initialize it explicitly if you want a working database for previews. Do not give preview deployments the production database credentials.

Production uses HTTPS redirects, secure cookies, and collected static files. Vercel's deployment, branch, and production hostnames are allowed from its system environment variables. For a custom domain, set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` to its hostname and HTTPS origin respectively.

The [Vercel Django guide](https://vercel.com/docs/frameworks/full-stack/django) describes the runtime and static file support. Vercel Hobby and Neon Free have usage limits and require connected accounts. The application uses PostgreSQL for persistent records rather than a local database file in the function.

The current sign-in and password-change flows do not send email. If email features are added, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_USE_TLS` in the hosting environment. Name-based addresses stored in records do not create mailboxes.

## Checks

```powershell
.\venv\Scripts\python.exe student_system\manage.py check
.\venv\Scripts\python.exe student_system\manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe student_system\manage.py test students --noinput
```

Tests use a separate PostgreSQL test database. GitHub Actions runs these checks with PostgreSQL on Linux. Vercel loads the existing WSGI application; local development uses Django's `runserver`.
