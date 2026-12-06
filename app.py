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
INSTANCE_PATH = Path(__file__).resolve().parent / "instance"


class ContactMessage(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(254), nullable=False)
    subject = db.Column(db.String(150), nullable=False)
    message = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))


def create_app(test_config=None):
    INSTANCE_PATH.mkdir(exist_ok=True)
    app = Flask(__name__, instance_path=str(INSTANCE_PATH))
    app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1, x_host=1)
    default_database = f"sqlite:///{(INSTANCE_PATH / 'contact_messages.db').as_posix()}"
    app.config.from_mapping(
        SECRET_KEY=os.getenv("SECRET_KEY") or secrets.token_hex(32),
        SQLALCHEMY_DATABASE_URI=os.getenv("DATABASE_URL", default_database),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAIL_SERVER=os.getenv("MAIL_SERVER", ""),
        MAIL_PORT=int(os.getenv("MAIL_PORT", "587")),
        MAIL_USERNAME=os.getenv("MAIL_USERNAME", ""),
        MAIL_PASSWORD=os.getenv("MAIL_PASSWORD", ""),
        MAIL_USE_TLS=os.getenv("MAIL_USE_TLS", "true").lower() == "true",
        MAIL_RECIPIENT=os.getenv("MAIL_RECIPIENT", CONTACT_EMAIL),
        ADMIN_PASSWORD=os.getenv("ADMIN_PASSWORD", ""),
    )
    if test_config:
        app.config.update(test_config)
    if app.config["SQLALCHEMY_DATABASE_URI"].startswith("postgres://"):
        app.config["SQLALCHEMY_DATABASE_URI"] = app.config["SQLALCHEMY_DATABASE_URI"].replace(
            "postgres://", "postgresql://", 1
        )

    db.init_app(app)
    csrf.init_app(app)
    limiter.init_app(app)
    with app.app_context():
        db.create_all()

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
        try:
            db.session.add(saved_message)
            db.session.commit()
        except SQLAlchemyError:
            db.session.rollback()
            app.logger.exception("Could not save an incoming contact message.")
            return jsonify(ok=False, error="Your message could not be saved. Please try again later."), 500

        try:
            if not all(
                (
                    app.config["MAIL_SERVER"],
                    app.config["MAIL_USERNAME"],
                    app.config["MAIL_PASSWORD"],
                    app.config["MAIL_RECIPIENT"],
                )
            ):
                raise RuntimeError("SMTP settings are incomplete.")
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
            app.logger.exception("Contact message %s was saved, but email delivery failed.", saved_message.id)
            return jsonify(ok=False, error="Your message was saved, but email delivery failed. Please try again later."), 500

        return jsonify(ok=True, error="")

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
