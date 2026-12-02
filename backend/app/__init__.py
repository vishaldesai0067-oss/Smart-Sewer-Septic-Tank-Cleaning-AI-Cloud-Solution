import os
from flask import Flask, jsonify
from flask_cors import CORS
from flask_sqlalchemy import SQLAlchemy
from flask_migrate import Migrate
from flask_socketio import SocketIO

db = SQLAlchemy()
migrate = Migrate()
socketio = SocketIO(cors_allowed_origins=os.getenv('CORS_ORIGINS', 'http://localhost:5173').split(','), async_mode='threading')

def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        SECRET_KEY=os.getenv('SECRET_KEY', 'local-demo-only-change-before-deployment'),
        JWT_TTL_HOURS=int(os.getenv('JWT_TTL_HOURS', '8')),
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SQLALCHEMY_DATABASE_URI=os.getenv('DATABASE_URL', 'sqlite:///safesewer.db'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        CORS_ORIGINS=os.getenv('CORS_ORIGINS', 'http://localhost:5173').split(','),
        UPLOAD_FOLDER=os.getenv('UPLOAD_FOLDER', os.path.join(app.instance_path, 'uploads')),
    )
    if config: app.config.update(config)
    if os.getenv('APP_ENV', 'development').lower() == 'production' and (not os.getenv('SECRET_KEY') or len(os.getenv('SECRET_KEY', '')) < 32):
        raise RuntimeError('Production requires a SECRET_KEY of at least 32 characters supplied through the environment.')
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)
    CORS(app, resources={r'/api/*': {'origins': app.config['CORS_ORIGINS']}})
    db.init_app(app); migrate.init_app(app, db); socketio.init_app(app)
    # Keep the local SQLite prototype compatible with pre-location-label databases.
    # Production deployments should use generated Alembic migrations instead.
    with app.app_context():
        if app.config['SQLALCHEMY_DATABASE_URI'].startswith('sqlite'):
            from sqlalchemy import inspect, text
            try:
                inspector = inspect(db.engine)
                if 'complaint' in inspector.get_table_names():
                    columns = {c['name'] for c in inspector.get_columns('complaint')}
                    if 'location_label' not in columns:
                        db.session.execute(text('ALTER TABLE complaint ADD COLUMN location_label VARCHAR(255)'))
                        db.session.commit()
                    if 'priority_score' not in columns:
                        db.session.execute(text('ALTER TABLE complaint ADD COLUMN priority_score FLOAT'))
                        db.session.commit()
                    if 'priority_overridden' not in columns:
                        db.session.execute(text('ALTER TABLE complaint ADD COLUMN priority_overridden BOOLEAN DEFAULT 0'))
                        db.session.commit()
                    if 'priority_override_reason' not in columns:
                        db.session.execute(text('ALTER TABLE complaint ADD COLUMN priority_override_reason TEXT'))
                        db.session.commit()
            except Exception:
                db.session.rollback()
    from .routes import api
    app.register_blueprint(api, url_prefix='/api')
    @app.errorhandler(413)
    def too_large(_): return jsonify(error='Upload exceeds 5 MB limit'), 413
    return app
