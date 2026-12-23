import secrets

from flask import Flask, jsonify, request
from werkzeug.exceptions import HTTPException

from .core import Problem, check
from .provider import ChatCompletions
from .showcase import showcase
from .workspace import Workspace, routes


def build_app(path, key, provider=None):
    app = Flask(__name__)
    app.config.update(
        MAX_CONTENT_LENGTH=50_000_000, TRUSTED_HOSTS=["127.0.0.1", "localhost"], MAX_FORM_PARTS=10
    )
    workspace = Workspace(path, provider or ChatCompletions(""))
    app.extensions["workspace"] = workspace
    app.register_blueprint(routes(workspace))

    @app.before_request
    def authorise():
        if request.path.startswith("/api/"):
            check(
                secrets.compare_digest(
                    request.headers.get("Authorization", "").encode(), f"Bearer {key}".encode()
                ),
                "Open the workspace link from the launcher.",
                401,
            )

    @app.after_request
    def headers(response):
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            }
        )
        return response

    @app.errorhandler(HTTPException)
    def http_error(exc):
        return jsonify(error=exc.description), exc.code

    @app.errorhandler(Problem)
    def problem(exc):
        return jsonify(error=str(exc)), exc.status

    app.register_blueprint(showcase(path))
    return app
