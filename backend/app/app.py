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


@app.cli.command("create-admin")
@click.option("--email", prompt=True)
@click.option("--name", prompt="Administrator name")
@click.option("--password", prompt=True, hide_input=True, confirmation_prompt=True)
def create_admin(email, name, password):
    """Create or promote an administrator from a trusted server shell."""
    email = email.strip().lower()
    name_parts = name.strip().split(maxsplit=1)
    if "@" not in email or len(password) < 12:
        raise click.ClickException("Enter a valid email and a password of at least 12 characters.")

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


@app.cli.command("release-expired-orders")
def release_expired_orders_command():
    """Release inventory held by expired, unpaid checkout orders."""
    count = release_expired_orders()
    click.echo(f"Released inventory for {count} expired order(s).")
