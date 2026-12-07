import os
import re
import secrets
import smtplib
import ssl
from collections.abc import Mapping
from datetime import datetime, timezone
from email.message import EmailMessage
from functools import wraps
from pathlib import Path
from xml.etree import ElementTree

from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request, url_for
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from flask_sqlalchemy import SQLAlchemy
from flask_wtf.csrf import CSRFError, CSRFProtect
from sqlalchemy.exc import SQLAlchemyError
from werkzeug.middleware.proxy_fix import ProxyFix

from projects import CONTACT_EMAIL, CONTACT_PROFILES, PROJECTS

load_dotenv()

db = SQLAlchemy()
csrf = CSRFProtect()
limiter = Limiter(
    key_func=get_remote_address,
    default_limits=[],
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://"),
)
EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


def create_app(test_config=None):
    instance_path = Path("/tmp/instance") if os.getenv("VERCEL") else Path(__file__).resolve().parent / "instance"
    instance_path.mkdir(parents=True, exist_ok=True)
    app = Flask(__name__, static_folder="public", static_url_path="", instance_path=str(instance_path))
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    database_url = os.getenv("DATABASE_URL", "").strip()
    if database_url.startswith("postgres://"):
        database_url = database_url.replace("postgres://", "postgresql://", 1)
    sqlite_database_url = f"sqlite:///{(instance_path / 'contact_messages.db').as_posix()}"
    secret_key = os.getenv("SECRET_KEY", "").strip()
    try:
        mail_port = int(os.getenv("MAIL_PORT", "587"))
    except ValueError:
        mail_port = 0
    app.config.from_mapping(
        SECRET_KEY=secret_key or secrets.token_hex(32),
        SECRET_KEY_CONFIGURED=bool(secret_key),
        DATABASE_ENABLED=True,
        SQLALCHEMY_DATABASE_URI=database_url or sqlite_database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAIL_SERVER=os.getenv("MAIL_SERVER", ""),
        MAIL_PORT=mail_port,
        MAIL_USERNAME=os.getenv("MAIL_USERNAME", ""),
        MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", ""),
        MAIL_USE_TLS=os.getenv("MAIL_USE_TLS", "true").lower() == "true",
        MAIL_RECIPIENT=os.getenv("MAIL_RECIPIENT", CONTACT_EMAIL),
        ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD", ""),
    )
    if test_config:
        app.config.update(test_config)
        if "SECRET_KEY_CONFIGURED" not in test_config and "SECRET_KEY" in test_config:
            app.config["SECRET_KEY_CONFIGURED"] = bool(test_config["SECRET_KEY"])
        if "DATABASE_ENABLED" not in test_config and "SQLALCHEMY_DATABASE_URI" in test_config:
            app.config["DATABASE_ENABLED"] = True

    if not app.config["SECRET_KEY_CONFIGURED"]:
        app.logger.warning("SECRET_KEY is unset; configure it for stable CSRF protection across serverless instances.")

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)

    @app.context_processor
    def inject_shared_data():
        return {"contact_email": CONTACT_EMAIL, "contact_profiles": CONTACT_PROFILES}

    def projects_for_template():
        return [
            {
                **project,
                "image_available": (Path(app.static_folder) / "images" / project["image"]).is_file(),
            }
            for project in PROJECTS
        ]

    @app.get("/")
    def home():
        return render_template("index.html", projects=projects_for_template())

    @app.get("/about")
    def about():
        return render_template("about.html")

    @app.get("/skills")
    def skills():
        return render_template("skills.html")

    @app.get("/projects")
    def projects():
        return render_template("projects.html", projects=projects_for_template())

    @app.get("/journey")
    def journey():
        return render_template("journey.html")

    @app.get("/contact")
    def contact():
        return render_template("contact.html")

    @app.post("/contact")
    @limiter.limit("5 per hour")
    def submit_contact():
        data = request.get_json(silent=True) if request.is_json else request.form
        if not isinstance(data, Mapping):
            return jsonify(ok=False, error="Submit the contact form using valid form data."), 400
        if str(data.get("website", "")).strip():
            return jsonify(ok=False, error="Unable to accept this submission."), 400

        fields = ("name", "email", "subject", "message")
        raw_values = {field: data.get(field, "") for field in fields}
        if any(not isinstance(value, str) for value in raw_values.values()):
            return jsonify(ok=False, error="Please enter text in each contact form field."), 400
        values = {field: value.strip() for field, value in raw_values.items()}
        limits = {"name": 100, "email": 254, "subject": 150, "message": 5000}
        if any(not values[field] or len(values[field]) > limit for field, limit in limits.items()):
            return jsonify(ok=False, error="Please complete each field within its allowed length."), 400
        if any(char in values[field] for field in ("name", "email", "subject") for char in "\r\n"):
            return jsonify(ok=False, error="Please remove line breaks from the name, email, and subject fields."), 400
        if not EMAIL_PATTERN.fullmatch(values["email"]):
            return jsonify(ok=False, error="Enter an email address in a valid format."), 400

        saved_message = ContactMessage(**values)
        database_error = None
        if app.config["DATABASE_ENABLED"]:
            try:
                db.create_all()
                db.session.add(saved_message)
                db.session.commit()
            except SQLAlchemyError:
                db.session.rollback()
                app.logger.exception("Could not save an incoming contact message; continuing with email delivery.")
                database_error = "Your message could not be saved to the database."

        missing_mail_settings = [
            setting
            for setting, value in (
                ("MAIL_SERVER", app.config["MAIL_SERVER"]),
                ("MAIL_USERNAME", app.config["MAIL_USERNAME"]),
                ("MAIL_PASSWORD", app.config["MAIL_PASSWORD"]),
                ("MAIL_RECIPIENT", app.config["MAIL_RECIPIENT"]),
            )
            if not value
        ]
        if not 1 <= app.config["MAIL_PORT"] <= 65535:
            missing_mail_settings.append("MAIL_PORT")
        if missing_mail_settings:
            app.logger.error("Contact email is unavailable; configure: %s", ", ".join(missing_mail_settings))
            if app.config["DATABASE_ENABLED"] and not database_error:
                error = "Your message was saved, but email is not configured. Set the SMTP environment variables."
            elif database_error:
                error = f"{database_error} Contact email is not configured. Set the SMTP environment variables."
            else:
                error = "Contact email is not configured. Set the SMTP environment variables and try again."
            return jsonify(ok=False, error=error), 503

        try:
            email = EmailMessage()
            email["Subject"] = f"Portfolio enquiry: {saved_message.subject}"
            email["From"] = app.config["MAIL_USERNAME"]
            email["To"] = app.config["MAIL_RECIPIENT"]
            email["Reply-To"] = saved_message.email
            email.set_content(
                f"Name: {saved_message.name}\n"
                f"Email: {saved_message.email}\n\n"
                f"{saved_message.message}"
            )
            if app.config["MAIL_PORT"] == 465:
                with smtplib.SMTP_SSL(
                    app.config["MAIL_SERVER"],
                    app.config["MAIL_PORT"],
                    context=ssl.create_default_context(),
                    timeout=15,
                ) as smtp:
                    smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
                    smtp.send_message(email)
            else:
                with smtplib.SMTP(app.config["MAIL_SERVER"], app.config["MAIL_PORT"], timeout=15) as smtp:
                    if app.config["MAIL_USE_TLS"]:
                        smtp.starttls(context=ssl.create_default_context())
                    smtp.login(app.config["MAIL_USERNAME"], app.config["MAIL_PASSWORD"])
                    smtp.send_message(email)
        except (smtplib.SMTPException, RuntimeError, OSError):
            if app.config["DATABASE_ENABLED"] and not database_error:
                app.logger.exception("Contact message %s was saved, but email delivery failed.", saved_message.id)
                error = "Your message was saved, but email delivery failed. Please try again later."
            elif database_error:
                app.logger.exception("Contact message could not be saved or delivered.")
                error = f"{database_error} Email delivery failed; please try again later."
            else:
                app.logger.exception("Contact email delivery failed; no database is configured.")
                error = "Email delivery failed and no database is configured to save your message. Please try again later."
            return jsonify(ok=False, error=error), 502

        result = {"ok": True, "error": ""}
        if database_error:
            result["warning"] = f"{database_error} Your email was sent successfully."
        return jsonify(result)

    def require_admin(view):
        @wraps(view)
        def wrapped(*args, **kwargs):
            expected = app.config["ADMIN_PASSWORD"]
            supplied = request.authorization.password if request.authorization else ""
            if not expected:
                return render_template("errors/500.html"), 503
            if not secrets.compare_digest(supplied, expected):
                return Response(
                    "Authentication required",
                    401,
                    {"WWW-Authenticate": 'Basic realm="Portfolio messages"'},
                )
            return view(*args, **kwargs)

        return wrapped

    @app.get("/admin/messages")
    @require_admin
    def admin_messages():
        if not app.config["DATABASE_ENABLED"]:
            return render_template("errors/500.html"), 503
        db.create_all()
        messages = ContactMessage.query.order_by(ContactMessage.created_at.desc()).all()
        return render_template("admin/messages.html", messages=messages)

    @app.get("/robots.txt")
    def robots():
        return Response(
            f"User-agent: *\nAllow: /\nDisallow: /admin/\nSitemap: {url_for('sitemap', _external=True)}\n",
            mimetype="text/plain",
        )

    @app.get("/sitemap.xml")
    def sitemap():
        pages = ("home", "about", "skills", "projects", "journey", "contact")
        namespace = "http://www.sitemaps.org/schemas/sitemap/0.9"
        ElementTree.register_namespace("", namespace)
        sitemap_root = ElementTree.Element(f"{{{namespace}}}urlset")
        for endpoint in pages:
            entry = ElementTree.SubElement(sitemap_root, f"{{{namespace}}}url")
            ElementTree.SubElement(entry, f"{{{namespace}}}loc").text = url_for(endpoint, _external=True)
        return Response(
            ElementTree.tostring(sitemap_root, encoding="utf-8", xml_declaration=True),
            mimetype="application/xml",
        )

    @app.errorhandler(CSRFError)
    def handle_csrf_error(error):
        if not app.config["SECRET_KEY_CONFIGURED"]:
            return jsonify(ok=False, error="Contact form security is not configured. Set SECRET_KEY in the deployment environment."), 503
        return jsonify(ok=False, error="Your session expired. Reload the page and try again."), 400

    @app.errorhandler(429)
    def handle_rate_limit(error):
        return jsonify(ok=False, error="Too many messages were submitted. Please try again later."), 429

    @app.errorhandler(404)
    def not_found(error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(500)
    def server_error(error):
        db.session.rollback()
        if request.endpoint == "submit_contact":
            return jsonify(ok=False, error="The server could not process your message. Please try again later."), 500
        return render_template("errors/500.html"), 500

    return app


app = create_app()


if __name__ == "__main__":
    app.run()
