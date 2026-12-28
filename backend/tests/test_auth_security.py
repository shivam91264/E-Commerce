import os
import unittest
from unittest.mock import patch

os.environ["APP_ENV"] = "development"
os.environ["DATABASE_URL"] = "sqlite:///development.db"

from flask_jwt_extended import create_access_token
from werkzeug.security import check_password_hash, generate_password_hash

from app.app import app
from app.models.models import User, db


class AuthenticationSecurityTests(unittest.TestCase):
    def setUp(self):
        app.config.update(
            TESTING=True,
            SQLALCHEMY_DATABASE_URI="sqlite://",
            JWT_SECRET_KEY="test-secret-key-that-is-long-enough",
        )
        with app.app_context():
            db.drop_all()
            db.create_all()
        self.client = app.test_client()

    def tearDown(self):
        with app.app_context():
            db.session.remove()
            db.drop_all()

    def test_public_registration_cannot_create_an_admin(self):
        response = self.client.post("/api/auth/register", json={
            "full_name": "Store Customer",
            "email": "CUSTOMER@example.com",
            "password": "valid-password",
            "is_admin": True,
        })

        self.assertEqual(response.status_code, 201)
        with app.app_context():
            user = User.query.filter_by(email="customer@example.com").one()
            self.assertFalse(user.is_admin)

    def test_environment_command_creates_an_admin_with_a_hashed_password(self):
        password = "admin-password-that-is-unique"
        with patch.dict(os.environ, {
            "ADMIN_EMAIL": "owner@example.com",
            "ADMIN_NAME": "Store Owner",
            "ADMIN_PASSWORD": password,
        }):
            result = app.test_cli_runner().invoke(args=["create-admin-from-env"])

        self.assertEqual(result.exit_code, 0, result.output)
        with app.app_context():
            user = User.query.filter_by(email="owner@example.com").one()
            self.assertTrue(user.is_admin)
            self.assertTrue(check_password_hash(user.password_hash, password))
            self.assertNotEqual(user.password_hash, password)

    def test_admin_api_rejects_anonymous_and_regular_users(self):
        anonymous_response = self.client.get("/api/admin/products")
        self.assertEqual(anonymous_response.status_code, 401)

        with app.app_context():
            user = User(
                email="customer@example.com",
                password_hash=generate_password_hash("valid-password"),
                is_admin=False,
                is_active=True,
            )
            db.session.add(user)
            db.session.commit()
            token = create_access_token(identity=user.email)

        response = self.client.get(
            "/api/admin/products",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)

    def test_deactivated_users_cannot_use_account_apis(self):
        with app.app_context():
            user = User(
                email="disabled@example.com",
                password_hash=generate_password_hash("valid-password"),
                is_admin=False,
                is_active=False,
            )
            db.session.add(user)
            db.session.commit()
            token = create_access_token(identity=user.email)

        response = self.client.get(
            "/api/user/profile",
            headers={"Authorization": f"Bearer {token}"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
