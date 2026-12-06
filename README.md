# Ismail Aufi Portfolio

A Flask application for the portfolio, with shared Jinja templates, project data, a persistent contact-message store, and light/dark themes.

## Run locally on Windows

From the project directory in PowerShell:

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
Copy-Item .env.example .env
```

Edit `.env` before running:

- Set `SECRET_KEY` to a long, random value. For example, generate one with `python -c "import secrets; print(secrets.token_hex(32))"`.
- Set `MAIL_SERVER`, `MAIL_PORT`, `MAIL_USE_TLS`, `MAIL_USERNAME`, and `MAIL_PASSWORD` to SMTP credentials. For Gmail, use an app password rather than an account password.
- Keep `MAIL_RECIPIENT=ismailaufiydt@gmail.com`, or change it to another inbox.
- Set a unique `ADMIN_PASSWORD`.
- `DATABASE_URL=sqlite:///contact_messages.db` stores messages in `instance/contact_messages.db`. The `instance` directory is ignored by Git.

Start the application:

```powershell
flask --app app run --debug
```

Alternatively, run `python app.py`. Open `http://127.0.0.1:5000`.

## Contact form

The form submits JSON to `POST /contact`. It includes a Flask-WTF CSRF token and a honeypot field; the endpoint also limits submissions to five per IP address per hour. Valid messages are committed to SQLite before SMTP delivery is attempted, so SMTP errors do not discard them. If delivery fails, the form reports the error and the saved message remains available in the admin view.

Visit `/admin/messages` and enter the `ADMIN_PASSWORD` when prompted to view saved messages. Configure SMTP before treating the form as a live email channel. Use the Flask development server only for local testing.

To check validation without sending an email, submit an invalid or overlong field and confirm the endpoint returns HTTP 400 with `{ "ok": false, "error": "..." }`. To check successful storage and delivery, configure working SMTP credentials, send the form once, confirm the success message, and verify the message in the inbox and at `/admin/messages`. To test the failure-safe storage path, temporarily use an invalid SMTP host, submit a valid form, confirm the server returns HTTP 500, and confirm the submitted message is still listed in the admin view. Restore the valid SMTP host afterward.

Run the automated backend checks with `python -m unittest discover -s tests`.

## Theme

The first visit follows the operating system color preference. Use the sun/moon control in the header or mobile menu to switch themes; the selection is saved in browser `localStorage` and applies across pages. Clear the saved `theme` item in browser storage to return to following the system preference.

## Deployment

Set all required environment variables (`SECRET_KEY`, SMTP settings, `MAIL_RECIPIENT`, `ADMIN_PASSWORD`, and `DATABASE_URL`) in the hosting provider's environment settings. Never commit `.env` or SMTP credentials.

### Render

Create a Python web service for this repository. Use `pip install -r requirements.txt` as the build command and `gunicorn app:app` as the start command (also included in `Procfile`). Add the environment variables in the service dashboard. Render's local filesystem is ephemeral unless a persistent disk is attached; attach one and set `DATABASE_URL` to a SQLite file on that disk, or use a managed PostgreSQL URL for durable storage.

### PythonAnywhere

Create a Python web app, install `requirements.txt` in its virtual environment, and configure the WSGI entry point to import `app` from this repository (`from app import app as application`). Set environment variables in the WSGI configuration before importing the application, and use an absolute SQLite path in `DATABASE_URL` within your PythonAnywhere account. Reload the web app after configuration.
