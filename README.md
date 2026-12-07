# Ismail Aufi Portfolio

A Flask application for the portfolio, with shared Jinja templates, project data, an optional contact-message database, and light/dark themes.

## Run locally on Windows

From the project directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
New-Item -ItemType Directory -Force instance
```

Edit `.env` before running:

- Set `SECRET_KEY` to a long, random value. For example, generate one with `python -c "import secrets; print(secrets.token_hex(32))"`.
- Set `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, and `MAIL_PASSWORD` to SMTP credentials. For Gmail, use an app password rather than an account password.
- Keep `MAIL_RECIPIENT=ismailaufiydt@gmail.com`, or change it to another inbox.
- Set a unique `ADMIN_PASSWORD`.
- `DATABASE_URL=sqlite:///contact_messages.db` stores messages in `instance/contact_messages.db`. On Vercel, the default SQLite database is placed under `/tmp/instance` and is temporary; use PostgreSQL for durable storage.

Start the application:

```powershell
flask --app app run --debug
```

Alternatively, run `python app.py`. Open `http://127.0.0.1:5000`.

## Contact form

The form submits JSON to `POST /contact`. It includes a Flask-WTF CSRF token and a honeypot field; the endpoint also limits submissions to five per IP address per hour. The default database is SQLite under `instance/` locally and `/tmp/instance/` on Vercel. When database storage fails, the app still attempts email delivery and reports a warning if the email succeeds. If SMTP fails too, the endpoint returns a clear gateway error. Use PostgreSQL through `DATABASE_URL` for durable Vercel storage.

Visit `/admin/messages` and enter the `ADMIN_PASSWORD` when prompted to view saved messages. The admin view requires `ADMIN_PASSWORD`. Configure SMTP before treating the form as a live email channel. Use the Flask development server only for local testing.

To check validation without sending an email, submit an invalid or overlong field and confirm the endpoint returns HTTP 400 with `{ "ok": false, "error": "..." }`. To check successful storage and delivery, configure working SMTP credentials, send the form once, confirm the success message, and verify the message in the inbox and at `/admin/messages`. To test the failure-safe storage path, temporarily use an invalid SMTP host, submit a valid form, confirm the server returns HTTP 500, and confirm the submitted message is still listed in the admin view. Restore the valid SMTP host afterward.

Run the automated backend checks with `python -m unittest discover -s tests`.

## Theme

The first visit follows the operating system color preference. Use the sun/moon control in the header or mobile menu to switch themes; the selection is saved in browser `localStorage` and applies across pages. Clear the saved `theme` item in browser storage to return to following the system preference.

## Deployment

Set `SECRET_KEY` and the SMTP settings (`MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, and `MAIL_RECIPIENT`) in the hosting provider's environment settings to enable secure contact-form email delivery. Set a long, random `SECRET_KEY`; without it, CSRF tokens may not work across serverless instances. Never commit `.env` or SMTP credentials.

`DATABASE_URL` is optional. When unset, the app uses SQLite under `instance/` locally and `/tmp/instance/` on Vercel. Vercel's `/tmp` storage is ephemeral, so configure a hosted PostgreSQL URL (Neon or Supabase) for durable message storage. The app creates the message table on the first contact submission or admin request. `ADMIN_PASSWORD` is optional unless you enable the admin view. `RATELIMIT_STORAGE_URI` can point to shared Redis-compatible storage; otherwise limits are held in process memory.

### Vercel

Vercel auto-detects the top-level Flask `app` in `app.py`; no `vercel.json` is needed. The Vercel Python runtime serves files from `public/`, so the deployable CSS, JavaScript, and images are mirrored there; keep those copies in sync with the lowercase `static/` source assets. `templates/`, `static/`, and `public/` must remain committed with their exact lowercase names.

Import the repository into Vercel with the project root as the Root Directory. Add these environment variables in **Project Settings → Environment Variables**:

- Required for the contact form: `SECRET_KEY`, `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, `MAIL_PASSWORD`, and `MAIL_RECIPIENT`.
- Optional: `DATABASE_URL` for hosted PostgreSQL message storage; `ADMIN_PASSWORD` to enable `/admin/messages`; `RATELIMIT_STORAGE_URI` for shared rate-limit storage.

Redeploy after adding or changing environment variables. If SMTP settings are missing or invalid, the site still loads and the contact endpoint returns a clear configuration error. At startup, Vercel uses `/tmp/instance` rather than writing to the read-only project directory. If database access fails during a contact submission, the app still attempts email delivery and surfaces a warning when the email succeeds.

### Render

Create a Python web service for this repository. Use `pip install -r requirements.txt` as the build command and `gunicorn app:app` as the start command (also included in `Procfile`). Add the environment variables in the service dashboard. Render's local filesystem is ephemeral unless a persistent disk is attached; attach one and set `DATABASE_URL` to a SQLite file on that disk, or use a managed PostgreSQL URL for durable storage.

### PythonAnywhere

Create a Python web app, install `requirements.txt` in its virtual environment, and configure the WSGI entry point to import `app` from this repository (`from app import app as application`). Set environment variables in the WSGI configuration before importing the application, and use an absolute SQLite path in `DATABASE_URL` within your PythonAnywhere account. Reload the web app after configuration.
