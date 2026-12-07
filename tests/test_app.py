import base64
import os
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from flask import Flask

from app import ContactMessage, create_app, db


class SMTPStub:
    def __init__(self):
        self.message = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def starttls(self, **kwargs):
        pass

    def login(self, *args):
        pass

    def send_message(self, message):
        self.message = message


class ContactRouteTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        database_path = (Path(self.temp_dir.name) / "messages.sqlite").as_posix()
        self.app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{database_path}",
                "RATELIMIT_ENABLED": False,
                "MAIL_SERVER": "smtp.example.test",
                "MAIL_PORT": 587,
                "MAIL_USERNAME": "sender@example.test",
                "MAIL_PASSWORD": "test-password",
                "MAIL_RECIPIENT": "recipient@example.test",
                "ADMIN_PASSWORD": "admin-test-password",
            }
        )
        self.assertFalse(Path(database_path).exists())
        with self.app.app_context():
            db.create_all()
        self.client = self.app.test_client()
        form = self.client.get("/contact").get_data(as_text=True)
        self.csrf_token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', form).group(1)
        self.csrf_headers = {"X-CSRFToken": self.csrf_token}
        self.valid_message = {
            "name": "Test Sender",
            "email": "sender@example.com",
            "subject": "Test enquiry",
            "message": "Hello portfolio",
        }

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()
        self.temp_dir.cleanup()

    def message_count(self):
        with self.app.app_context():
            return ContactMessage.query.count()

    def test_contact_requires_csrf_and_rejects_invalid_or_honeypot_input(self):
        missing_csrf = self.client.post("/contact", json=self.valid_message)
        invalid_email = self.client.post(
            "/contact",
            json={**self.valid_message, "email": "not-an-email"},
            headers=self.csrf_headers,
        )
        honeypot = self.client.post(
            "/contact",
            json={**self.valid_message, "website": "filled"},
            headers=self.csrf_headers,
        )

        self.assertEqual(missing_csrf.status_code, 400)
        self.assertEqual(invalid_email.status_code, 400)
        self.assertEqual(honeypot.status_code, 400)
        self.assertEqual(self.message_count(), 0)

    def test_contact_saves_message_before_reporting_smtp_failure(self):
        with patch("app.smtplib.SMTP", side_effect=OSError("SMTP unavailable")):
            response = self.client.post(
                "/contact",
                json=self.valid_message,
                headers=self.csrf_headers,
            )

        self.assertEqual(response.status_code, 502)
        self.assertFalse(response.json["ok"])
        self.assertEqual(self.message_count(), 1)

    def test_contact_sends_email_after_saving_message(self):
        smtp = SMTPStub()
        with patch("app.smtplib.SMTP", return_value=smtp):
            response = self.client.post(
                "/contact",
                json=self.valid_message,
                headers=self.csrf_headers,
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"ok": True, "error": ""})
        self.assertEqual(self.message_count(), 1)
        self.assertEqual(smtp.message["To"], "recipient@example.test")
        self.assertEqual(smtp.message["Reply-To"], "sender@example.com")

    def test_admin_messages_requires_configured_password(self):
        unauthenticated = self.client.get("/admin/messages")
        credentials = base64.b64encode(b"user:admin-test-password").decode()
        authenticated = self.client.get(
            "/admin/messages",
            headers={"Authorization": f"Basic {credentials}"},
        )

        self.assertEqual(unauthenticated.status_code, 401)
        self.assertEqual(authenticated.status_code, 200)

    def test_email_only_mode_reports_missing_smtp_configuration(self):
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE_ENABLED": False,
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "RATELIMIT_ENABLED": False,
                "MAIL_SERVER": "",
                "MAIL_USERNAME": "",
                "MAIL_PASSWORD": "",
                "MAIL_RECIPIENT": "",
                "ADMIN_PASSWORD": "",
            }
        )
        client = app.test_client()
        form = client.get("/contact").get_data(as_text=True)
        csrf_token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', form).group(1)
        response = client.post(
            "/contact",
            json=self.valid_message,
            headers={"X-CSRFToken": csrf_token},
        )

        self.assertEqual(response.status_code, 503)
        self.assertIn("SMTP environment variables", response.json["error"])
        self.assertEqual(client.get("/admin/messages").status_code, 503)

    def test_email_only_mode_delivers_without_database_configuration(self):
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "DATABASE_ENABLED": False,
                "SQLALCHEMY_DATABASE_URI": "sqlite://",
                "RATELIMIT_ENABLED": False,
                "MAIL_SERVER": "smtp.example.test",
                "MAIL_PORT": 587,
                "MAIL_USERNAME": "sender@example.test",
                "MAIL_PASSWORD": "test-password",
                "MAIL_RECIPIENT": "recipient@example.test",
            }
        )
        client = app.test_client()
        form = client.get("/contact").get_data(as_text=True)
        csrf_token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', form).group(1)
        smtp = SMTPStub()
        with patch("app.smtplib.SMTP", return_value=smtp):
            response = client.post(
                "/contact",
                json=self.valid_message,
                headers={"X-CSRFToken": csrf_token},
            )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"ok": True, "error": ""})
        self.assertEqual(smtp.message["To"], "recipient@example.test")
        self.assertEqual(smtp.message["Reply-To"], "sender@example.com")

    def test_email_delivery_succeeds_when_database_is_unavailable(self):
        broken_database_path = Path(self.temp_dir.name) / "missing-directory" / "messages.sqlite"
        app = create_app(
            {
                "TESTING": True,
                "SECRET_KEY": "test-secret",
                "SQLALCHEMY_DATABASE_URI": f"sqlite:///{broken_database_path.as_posix()}",
                "RATELIMIT_ENABLED": False,
                "MAIL_SERVER": "smtp.example.test",
                "MAIL_PORT": 587,
                "MAIL_USERNAME": "sender@example.test",
                "MAIL_PASSWORD": "test-password",
                "MAIL_RECIPIENT": "recipient@example.test",
            }
        )
        client = app.test_client()
        form = client.get("/contact").get_data(as_text=True)
        csrf_token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', form).group(1)
        smtp = SMTPStub()
        try:
            with patch("app.smtplib.SMTP", return_value=smtp):
                response = client.post(
                    "/contact",
                    json=self.valid_message,
                    headers={"X-CSRFToken": csrf_token},
                )
        finally:
            with app.app_context():
                db.session.remove()
                db.engine.dispose()

        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json["ok"])
        self.assertIn("could not be saved", response.json["warning"])
        self.assertEqual(smtp.message["To"], "recipient@example.test")

    def test_vercel_uses_tmp_instance_directory(self):
        config = {
            "TESTING": True,
            "SECRET_KEY": "test-secret",
            "DATABASE_ENABLED": False,
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        }
        flask_factory = Flask

        def build_flask(*args, **kwargs):
            kwargs["instance_path"] = self.temp_dir.name
            return flask_factory(*args, **kwargs)

        with (
            patch.dict(os.environ, {"VERCEL": "1"}),
            patch.object(Path, "mkdir") as mkdir,
            patch("app.Flask", side_effect=build_flask) as flask_mock,
        ):
            app = create_app(config)

        self.assertEqual(Path(flask_mock.call_args.kwargs["instance_path"]), Path("/tmp/instance"))
        self.assertEqual(Path(app.instance_path), Path(self.temp_dir.name))
        mkdir.assert_called_once_with(parents=True, exist_ok=True)


if __name__ == "__main__":
    unittest.main()
