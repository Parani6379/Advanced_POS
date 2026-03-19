import os
from datetime import datetime
from flask import Flask, redirect, url_for
from app.config import config
from app.extensions import db, migrate, login_manager, mail, csrf, socketio, limiter


def create_app(config_name=None):
    if config_name is None:
        config_name = os.environ.get('FLASK_ENV', 'default')

    app = Flask(__name__)
    app.config.from_object(config[config_name])

    # Create upload folder if missing
    os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

    # Init extensions
    db.init_app(app)
    migrate.init_app(app, db)
    login_manager.init_app(app)
    mail.init_app(app)
    csrf.init_app(app)
    socketio.init_app(app, cors_allowed_origins="same-origin")
    limiter.init_app(app)

    # Register blueprints
    from app.blueprints.auth import auth_bp
    from app.blueprints.admin import admin_bp
    from app.blueprints.api import api_bp
    from app.blueprints.pos import pos_bp
    from app.blueprints.customer import customer_bp

    app.register_blueprint(auth_bp, url_prefix='/auth')
    app.register_blueprint(admin_bp, url_prefix='/admin')
    app.register_blueprint(api_bp, url_prefix='/api')
    app.register_blueprint(pos_bp, url_prefix='/pos')
    app.register_blueprint(customer_bp, url_prefix='/customer')

    # Exempt JSON API from CSRF (uses header-based auth instead)
    csrf.exempt(api_bp)

    # Root redirect
    @app.route('/')
    def index():
        return redirect(url_for('auth.login'))

    # Inject globals into all templates
    @app.context_processor
    def inject_globals():
        return {'now': datetime.utcnow()}

    return app
