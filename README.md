# Student Information System

A Django and PostgreSQL application for student and teacher records. Administrators manage records, courses, subjects, and sign-in accounts. Teachers can view, add, and edit student records; students can view their own profile.

Student IDs are generated as `26-SC-0001` for registrations in 2026. Teacher IDs use `T-SC-0001`. The numeric suffix is always the same as the record's primary key: `id=12` means `26-SC-0012` or `T-SC-0012`. Migration `0013` aligns the existing IDs and updates account links and admin history to the new primary keys. New records reserve both identifiers from one transactional counter; failed or rolled-back registrations do not use up a record number. The student year prefix changes each year while its record number continues. Student and teacher lists and profiles display one computed Full Name. Create and edit forms collect first, middle, and last names separately. Directory headings and values are centered. New database attributes should be appended after the existing columns.

The existing `students` and `teachers` tables contain only their record fields; migration `0011` removes their stored full names, account foreign keys, and the teacher subject. Migration `0012` puts the physical columns in the requested order inside those same tables, preserving records, primary keys, indexes, and constraints. `SELECT *` in Neon or pgAdmin now returns the requested column order. The student ID database column is `jcr_student__id` (the Python field remains `jcr_student_id`). Existing account links are preserved in Django's existing authentication groups using `sis:student:<pk>` and `sis:teacher:<pk>`; no new table is created. Account links use record IDs, so editing a name or email does not change ownership.

## Run locally

Use Python 3.14. The local app, the online Vercel website, and pgAdmin use the same Neon database named `student_db`. Django selects it through `DATABASE_URL`. From the repository root:

```powershell
python -m venv venv
.\venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```

On a fresh checkout, fill in `DJANGO_SECRET_KEY` and copy the Vercel Production `DATABASE_URL` into your private `.env`. Include `sslmode=require`. Keep `DJANGO_DEBUG=true` locally. Generate a secret key with:

```powershell
.\venv\Scripts\python.exe -c "from django.core.management.utils import get_random_secret_key; print(get_random_secret_key())"
```

Keep an existing local `.env` when updating a checkout. It is ignored by Git.

Changes made through either website are saved directly in the same Neon `student_db`. The existing pgAdmin entry named `PostgreSQL` connects to that Neon endpoint, despite its generic display name. Re-run the table query to see saved changes; an already open result grid is a snapshot. `NEON_DATABASE_URL` retains a private copy of the hosted connection URL for pgAdmin password retrieval, while Django reads `DATABASE_URL`. The old database at `127.0.0.1:5432/student_db` is a separate retained copy and is not the active website connection.

```powershell
.\venv\Scripts\python.exe student_system\manage.py migrate
.\venv\Scripts\python.exe student_system\manage.py runserver 127.0.0.1:8000
```

Open `http://127.0.0.1:8000/students/sign-in/`. Sign in with a username and password; the account determines access automatically.

Use your existing account from the online website. Administrator creation is only needed when initializing a new database.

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

New hosted databases start with the course catalog and the administrator. This project's existing local records and accounts have been merged into Neon while preserving hosted records. The local website, online website, and pgAdmin now connect directly to that shared Neon database. Keep database exports and backups out of GitHub.

Preview builds skip migrations and administrator creation, so they cannot modify a shared production database during a build. Set up a separate Neon branch and initialize it explicitly if you want a working database for previews. Do not give preview deployments the production database credentials.

Production uses HTTPS redirects, secure cookies, and collected static files. Vercel's deployment, branch, and production hostnames are allowed from its system environment variables. For a custom domain, set `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` to its hostname and HTTPS origin respectively.

The [Vercel Django guide](https://vercel.com/docs/frameworks/full-stack/django) describes the runtime and static file support. Vercel Hobby and Neon Free have usage limits and require connected accounts. The application uses PostgreSQL for persistent records rather than a local database file in the function.

The current sign-in and password-change flows do not send email. If email features are added, configure `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, and `SMTP_USE_TLS` in the hosting environment. Name-based addresses stored in records do not create mailboxes.

## Checks

Before running automated tests, override `DATABASE_URL` in that PowerShell session with a separate local PostgreSQL connection. Do not run the test command against the shared Neon connection.

```powershell
.\venv\Scripts\python.exe student_system\manage.py check
.\venv\Scripts\python.exe student_system\manage.py makemigrations --check --dry-run
.\venv\Scripts\python.exe student_system\manage.py test students --noinput
```

Django creates a `test_` database on the selected test server. GitHub Actions supplies its own PostgreSQL service. Vercel loads the existing WSGI application; local development uses Django's `runserver`.
