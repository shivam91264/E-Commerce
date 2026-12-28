from flask import Blueprint, current_app, jsonify, request
from werkzeug.security import check_password_hash
from flask_jwt_extended import create_access_token

from app.models.models import User


login_bp = Blueprint('login', __name__)


@login_bp.route('/auth/login', methods=['POST'])
def login():
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify({"msg": "A JSON request body is required"}), 400

    email = data.get('email')
    password = data.get('password')
    if not isinstance(email, str) or not isinstance(password, str) or not email.strip() or not password:
        return jsonify({"msg": "Email and password are required"}), 400
    if len(password) > 128:
        return jsonify({"msg": "Invalid email or password"}), 401

    user = User.query.filter_by(email=email.strip().lower()).first()
    if not user or not user.is_active or not check_password_hash(user.password_hash, password):
        return jsonify({"msg": "Invalid email or password"}), 401

    try:
        access_token = create_access_token(identity=user.email)
    except Exception:
        current_app.logger.exception("Could not issue login token")
        return jsonify({"msg": "Login failed"}), 500

    return jsonify({
        "msg": "Login successful",
        "access_token": access_token,
        "user": user.serialize(),
        "is_admin": user.is_admin
    }), 200