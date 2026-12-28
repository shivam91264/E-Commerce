import os
import click
from flask import Flask
from flask_migrate import Migrate
from flask_cors import CORS
from flask_jwt_extended import JWTManager
from werkzeug.security import generate_password_hash

from app.models.models import db, User
from app.config.config import Config
from app.extensions import cache

app = Flask(__name__)
app.config.from_object(Config)

db.init_app(app)
cache.init_app(app)
CORS(app, resources={r"/api/*": {"origins": app.config["CORS_ORIGINS"]}})
Migrate(app, db, compare_type=True)
JWTManager(app)


@app.route('/')
def home():
    return {"msg": "hello-flask"}

# Register blueprints
from app.resources.authentication.register import register_bp
app.register_blueprint(register_bp, url_prefix="/api")

from app.resources.authentication.login import login_bp
app.register_blueprint(login_bp, url_prefix="/api")

from app.resources.productlisting.admin_operations import admin_bp
app.register_blueprint(admin_bp, url_prefix="/api")

from app.resources.productlisting.user_operations import release_expired_orders, user_bp
app.register_blueprint(user_bp, url_prefix="/api")


def _create_or_update_admin(email, name, password):
    email = email.strip().lower()
    name_parts = name.strip().split(maxsplit=1)
    if (
        "@" not in email
        or len(email) > 120
        or not name_parts
        or any(len(part) > 80 for part in name_parts)
        or not password.strip()
        or not 12 <= len(password) <= 128
    ):
        raise click.ClickException(
            "Enter a valid email and name, and a password between 12 and 128 characters."
        )

    user = User.query.filter_by(email=email).first()
    if user is None:
        user = User(
            email=email,
            first_name=name_parts[0],
            last_name=name_parts[1] if len(name_parts) > 1 else "",
            password_hash=generate_password_hash(password),
            is_admin=True,
            is_active=True,
        )
        db.session.add(user)
    else:
        user.is_admin = True
        user.is_active = True
        user.password_hash = generate_password_hash(password)

    db.session.commit()
    click.echo("Administrator account created or updated.")


@app.cli.command("create-admin")
@click.option("--email", prompt=True)
@click.option("--name", prompt="Administrator name")
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin(email, name, password):
    """Create or promote an administrator from a trusted server shell."""
    _create_or_update_admin(email, name, password)


@app.cli.command("create-admin-from-env")
def create_admin_from_env():
    """Create or promote an administrator using ADMIN_* environment variables."""
    admin_email = os.getenv("ADMIN_EMAIL")
    admin_name = os.getenv("ADMIN_NAME")
    admin_password = os.getenv("ADMIN_PASSWORD")
    missing = [
        key for key, value in (
            ("ADMIN_EMAIL", admin_email),
            ("ADMIN_NAME", admin_name),
            ("ADMIN_PASSWORD", admin_password),
        )
        if not value
    ]
    if missing:
        raise click.ClickException(
            f"Set the following environment variables first: {', '.join(missing)}"
        )

    _create_or_update_admin(admin_email, admin_name, admin_password)


@app.cli.command("release-expired-orders")
def release_expired_orders_command():
    """Release inventory held by expired, unpaid checkout orders."""
    count = release_expired_orders()
    click.echo(f"Released inventory for {count} expired order(s).")
