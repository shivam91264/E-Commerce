from flask import Blueprint, current_app, jsonify, request
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from app.models.models import db, User

register_bp = Blueprint('register', __name__)


@register_bp.route('/auth/register', methods=['POST'])
def register():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "A JSON request body is required"}), 400

    required_fields = ['full_name', 'email', 'password']
    for field in required_fields:
        if not isinstance(data.get(field), str) or not data[field].strip():
            return jsonify({"msg": f"Field '{field}' is required"}), 400

    email = data['email'].strip().lower()
    password = data.get('password')
    full_name = data['full_name'].strip()
    phone = data.get('phone')

    if len(email) > 120 or '@' not in email:
        return jsonify({"msg": "Enter a valid email address"}), 400
    if len(password) < 8 or len(password) > 128:
        return jsonify({"msg": "Password must be between 8 and 128 characters"}), 400
    if len(full_name) > 160 or (phone is not None and (not isinstance(phone, str) or len(phone) > 20)):
        return jsonify({"msg": "Name or phone number is invalid"}), 400

    name_parts = full_name.split(" ", 1)
    first_name = name_parts[0]
    last_name = name_parts[1] if len(name_parts) > 1 else ""

    new_user = User(
        first_name=first_name,
        last_name=last_name,
        email=email,
        password_hash=generate_password_hash(password),
        phone=phone,
        is_admin=False,
        is_active=True,
    )

    try:
        db.session.add(new_user)
        db.session.commit()
        return jsonify({"msg": "Registration successful", "user_id": new_user.id}), 201
    except IntegrityError:
        db.session.rollback()
        return jsonify({"msg": "Email already registered"}), 409
    except Exception:
        db.session.rollback()
        current_app.logger.exception("Registration failed")
        return jsonify({"msg": "Registration failed"}), 500
