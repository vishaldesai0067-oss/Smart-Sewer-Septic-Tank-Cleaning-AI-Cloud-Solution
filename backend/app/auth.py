from functools import wraps
from datetime import datetime, timedelta, timezone
from flask import request, jsonify, current_app
import jwt
from . import db
from .models import User, AuditEvent


def token_for(user):
    now = datetime.now(timezone.utc)
    payload = {
        'sub': str(user.id),
        'role': user.role,
        'name': user.name,
        'email': user.email,
        'iat': now,
        'exp': now + timedelta(hours=current_app.config.get('JWT_TTL_HOURS', 8))
    }
    return jwt.encode(payload, current_app.config['SECRET_KEY'], algorithm='HS256')


def current_user():
    auth_header = request.headers.get('Authorization', '')
    if not auth_header.startswith('Bearer '):
        return None
    token = auth_header[7:].strip()
    if not token:
        return None
    try:
        decoded = jwt.decode(
            token,
            current_app.config['SECRET_KEY'],
            algorithms=['HS256'],
            options={'require': ['exp', 'sub', 'role']}
        )
        user_id = int(decoded['sub'])
        return db.session.get(User, user_id)
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, ValueError, KeyError):
        return None


def roles(*allowed):
    """
    Role-based access control decorator.
    Enforces authentication and role verification strictly on the server.
    """
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args, **kwargs):
            user = current_user()
            if not user:
                return jsonify(error='Authentication required'), 401
            if allowed and user.role not in allowed:
                return jsonify(error='Insufficient permission for requested operation'), 403
            return fn(user, *args, **kwargs)
        return wrapped
    return decorator
