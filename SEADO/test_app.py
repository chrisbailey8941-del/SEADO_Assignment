import os
import tempfile
import unittest

from werkzeug.security import generate_password_hash

import app as app_module
from models import Action, Request, User, db


class InfoflexAppTestCase(unittest.TestCase):
    """Automated unit and security tests for the Infoflex Field Request & Action Log."""

    def setUp(self):
        # Create an isolated temporary SQLite database for each test
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")

        app_module.app.config["TESTING"] = True
        app_module.app.config["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{self.db_path}"
        app_module.app.config["WTF_CSRF_ENABLED"] = False

        self.client = app_module.app.test_client()

        with app_module.app.app_context():
            db.drop_all()
            db.create_all()

            self.analyst = User(
                username="analyst_user",
                password_hash=generate_password_hash("AnalystPass123!"),
                role="user",
            )
            self.other_user = User(
                username="other_user",
                password_hash=generate_password_hash("OtherPass123!"),
                role="user",
            )
            self.admin = User(
                username="admin_infoflex",
                password_hash=generate_password_hash("AdminPass123!"),
                role="admin",
            )
            db.session.add_all([self.analyst, self.other_user, self.admin])
            db.session.commit()

            self.sample_req = Request(
                user_id=self.analyst.user_id,
                request_type="Add Field",
                infoflex_module="COSD Core",
                field_name="Tumour Laterality",
                field_type="Dropdown",
                change_details="Add Left, Right, Bilateral options",
                reason="Required for national cancer dataset validation",
                status="Pending",
            )
            db.session.add(self.sample_req)
            db.session.commit()

            self.analyst_id = self.analyst.user_id
            self.other_user_id = self.other_user.user_id
            self.admin_id = self.admin.user_id
            self.sample_req_id = self.sample_req.request_id

    def tearDown(self):
        with app_module.app.app_context():
            db.session.remove()
            db.drop_all()
            db.engine.dispose()
        os.close(self.db_fd)
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

    def login(self, username, password):
        return self.client.post(
            "/login",
            data={"username": username, "password": password},
            follow_redirects=True,
        )

    # --- Authentication & Session Tests ---

    def test_unauthenticated_user_redirected_to_login(self):
        response = self.client.get("/", follow_redirects=False)
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_valid_login_and_logout(self):
        response = self.login("analyst_user", "AnalystPass123!")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Tumour Laterality", response.data)

        logout_res = self.client.get("/logout", follow_redirects=True)
        self.assertEqual(logout_res.status_code, 200)

        # Accessing dashboard after logout redirects back to /login
        after_logout = self.client.get("/", follow_redirects=False)
        self.assertEqual(after_logout.status_code, 302)
        self.assertIn("/login", after_logout.headers["Location"])

    def test_invalid_login_rejected(self):
        response = self.login("analyst_user", "WrongPassword")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Wrong username or password.", response.data)

    # --- Functional CRUD & Validation Tests ---

    def test_create_valid_request(self):
        self.login("analyst_user", "AnalystPass123!")
        response = self.client.post(
            "/",
            data={
                "action": "new_request",
                "request_type": "Modify Options",
                "infoflex_module": "Colorectal Treatment",
                "field_name": "Surgical Approach",
                "field_type": "Dropdown",
                "change_details": "Include robotic approach",
                "reason": "Audit requirement",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Surgical Approach", response.data)

        with app_module.app.app_context():
            created = Request.query.filter_by(field_name="Surgical Approach").first()
            self.assertIsNotNone(created)
            self.assertEqual(created.status, "Pending")
            self.assertEqual(created.user_id, self.analyst_id)

    def test_blank_or_whitespace_fields_rejected(self):
        self.login("analyst_user", "AnalystPass123!")
        response = self.client.post(
            "/",
            data={
                "action": "new_request",
                "request_type": "Add Field",
                "infoflex_module": "   ",
                "field_name": "",
                "field_type": "Text",
                "change_details": "",
                "reason": "   ",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"required", response.data.lower())

        with app_module.app.app_context():
            self.assertEqual(Request.query.count(), 1)

    def test_invalid_request_type_rejected(self):
        self.login("analyst_user", "AnalystPass123!")
        response = self.client.post(
            "/",
            data={
                "action": "new_request",
                "request_type": "Drop Entire Table",
                "infoflex_module": "COSD Core",
                "field_name": "Test Field",
                "field_type": "Text",
                "change_details": "",
                "reason": "Testing invalid option",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        with app_module.app.app_context():
            self.assertIsNone(Request.query.filter_by(field_name="Test Field").first())

    # --- OWASP A01: Broken Access Control Tests ---

    def test_non_admin_cannot_add_action_or_delete_request(self):
        self.login("analyst_user", "AnalystPass123!")

        action_res = self.client.post(
            "/",
            data={
                "action": "add_action",
                "request_id": self.sample_req_id,
                "action_type": "Completed",
                "action_note": "Unauthorized completion attempt",
            },
        )
        self.assertEqual(action_res.status_code, 403)

        delete_res = self.client.post(
            "/",
            data={
                "action": "delete_request",
                "request_id": self.sample_req_id,
            },
        )
        self.assertEqual(delete_res.status_code, 403)

        with app_module.app.app_context():
            self.assertIsNotNone(db.session.get(Request, self.sample_req_id))
            self.assertEqual(Action.query.count(), 0)

    def test_non_admin_cannot_edit_another_users_request(self):
        self.login("other_user", "OtherPass123!")
        response = self.client.post(
            "/",
            data={
                "action": "edit_request",
                "request_id": self.sample_req_id,
                "request_type": "Delete Field",
                "field_name": "Hijacked Field",
                "change_details": "",
                "reason": "Unauthorised edit",
            },
        )
        self.assertEqual(response.status_code, 403)

        with app_module.app.app_context():
            req = db.session.get(Request, self.sample_req_id)
            self.assertEqual(req.field_name, "Tumour Laterality")

    def test_admin_can_log_action_and_delete_request_with_cascade(self):
        self.login("admin_infoflex", "AdminPass123!")

        action_res = self.client.post(
            "/",
            data={
                "action": "add_action",
                "request_id": self.sample_req_id,
                "action_type": "Completed",
                "action_note": "Added field to Infoflex MDT form",
            },
            follow_redirects=True,
        )
        self.assertEqual(action_res.status_code, 200)

        with app_module.app.app_context():
            req = db.session.get(Request, self.sample_req_id)
            self.assertEqual(req.status, "Completed")
            self.assertEqual(Action.query.count(), 1)

        delete_res = self.client.post(
            "/",
            data={
                "action": "delete_request",
                "request_id": self.sample_req_id,
            },
            follow_redirects=True,
        )
        self.assertEqual(delete_res.status_code, 200)

        with app_module.app.app_context():
            self.assertIsNone(db.session.get(Request, self.sample_req_id))
            self.assertEqual(Action.query.count(), 0)

    # --- OWASP A02 & A03: Crypto, Injection, XSS & Headers ---

    def test_password_is_hashed_not_plaintext(self):
        with app_module.app.app_context():
            user = User.query.filter_by(username="analyst_user").first()
            self.assertNotEqual(user.password_hash, "AnalystPass123!")
            self.assertTrue(user.password_hash.startswith("pbkdf2:"))

    def test_sql_injection_payload_does_not_bypass_login_or_filter(self):
        login_res = self.login("' OR '1'='1", "' OR '1'='1")
        self.assertEqual(login_res.status_code, 200)
        self.assertIn(b"Wrong username or password.", login_res.data)

        self.login("analyst_user", "AnalystPass123!")
        search_res = self.client.get("/?q=%27%20OR%201%3D1%20--")
        self.assertEqual(search_res.status_code, 200)
        self.assertNotIn(b"Tumour Laterality", search_res.data)

    def test_xss_payload_is_escaped_and_security_headers_present(self):
        self.login("analyst_user", "AnalystPass123!")
        xss_payload = "<script>alert('XSS')</script>"
        response = self.client.post(
            "/",
            data={
                "action": "new_request",
                "request_type": "Add Field",
                "infoflex_module": "Lung Diagnosis",
                "field_name": xss_payload,
                "field_type": "Text",
                "change_details": "",
                "reason": "Testing XSS escaping",
            },
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(b"<script>alert('XSS')</script>", response.data)
        self.assertIn(b"&lt;script&gt;alert(&#39;XSS&#39;)&lt;/script&gt;", response.data)

        self.assertEqual(response.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertEqual(response.headers.get("X-Frame-Options"), "DENY")
        self.assertIn("default-src 'self'", response.headers.get("Content-Security-Policy", ""))


if __name__ == "__main__":
    unittest.main(verbosity=2)