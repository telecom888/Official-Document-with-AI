import os

from flask import Flask, send_from_directory
from flask_cors import CORS

from .routes import register_routes
from .runtime import setup_logging


setup_logging()


def create_app(frontend_dir: str | None = None) -> Flask:
    app = Flask(__name__)
    app.config['JSON_AS_ASCII'] = False
    app.config['JSONIFY_MIMETYPE'] = 'application/json; charset=utf-8'
    CORS(app, resources={
        r"/api/*": {
            "origins": "*",
            "methods": ["GET", "POST", "OPTIONS"],
            "allow_headers": ["Content-Type", "Authorization"]
        }
    })
    register_routes(app)

    # Serve frontend static files
    if frontend_dir and os.path.isdir(frontend_dir):
        @app.route('/')
        def serve_index():
            return send_from_directory(frontend_dir, 'index.html')

        @app.route('/<path:path>')
        def serve_static(path):
            file_path = os.path.join(frontend_dir, path)
            if os.path.isfile(file_path):
                return send_from_directory(frontend_dir, path)
            return send_from_directory(frontend_dir, 'index.html')

    return app
