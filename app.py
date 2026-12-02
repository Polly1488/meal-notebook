import os
import secrets
from pathlib import Path

from flask import Flask, abort, flash, jsonify, redirect, render_template, request, session, url_for

import database
import meal_api

LIMITS = dict(name=160, category=100, area=100, instructions=16000, ingredients=8000, notes=8000)
REQUIRED = {"name", "category", "area"}
SERVICE_ERROR = "TheMealDB тимчасово недоступний. Спробуйте ще раз."
NOT_FOUND = "Рецепт не знайдено."


def validate(data, partial=False):
    if not isinstance(data, dict) or not data or data.keys() - LIMITS.keys():
        raise ValueError("Передайте JSON-об’єкт із дозволеними полями рецепта.")
    values = {}
    for field, value in data.items():
        if not isinstance(value, str) or "\0" in value or len(value.strip()) > LIMITS[field]:
            raise ValueError(f"Поле {field} має бути текстом до {LIMITS[field]} символів.")
        values[field] = value.strip()
    required = REQUIRED & values.keys() if partial else REQUIRED
    if any(not values.get(field) for field in required):
        raise ValueError("Назва, категорія та кухня мають бути заповнені.")
    return values


def create_app(config=None):
    app = Flask(__name__)
    app.config.from_mapping(
        DATABASE=os.environ.get("MEAL_NOTEBOOK_DB") or Path(app.instance_path) / "recipes.sqlite3",
        SECRET_KEY=os.environ.get("MEAL_NOTEBOOK_SECRET") or secrets.token_hex(32),
        MAX_CONTENT_LENGTH=256 * 1024,
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config or {})
    Path(app.config["DATABASE"]).parent.mkdir(parents=True, exist_ok=True)
    database.init_app(app)

    @app.context_processor
    def form_token():
        if "form_token" not in session:
            session["form_token"] = secrets.token_hex(32)
        return {"form_token": session["form_token"]}

    @app.before_request
    def verify_form_token():
        recipe_id = (request.view_args or {}).get("recipe_id")
        if recipe_id is not None and not 1 <= recipe_id <= 2**63 - 1:
            abort(404)
        if request.method == "POST" and not request.path.startswith("/api/"):
            expected = session.get("form_token")
            token = request.form.get("form_token", "")
            if not expected or not secrets.compare_digest(expected.encode(), token.encode()):
                abort(400, description="Оновіть сторінку та повторіть дію.")

    @app.errorhandler(400)
    @app.errorhandler(404)
    @app.errorhandler(405)
    @app.errorhandler(413)
    @app.errorhandler(500)
    def error_response(error):
        if request.path.startswith("/api/"):
            if error.code == 405:
                response = error.get_response()
                response.data = app.json.dumps({"error": "Метод не підтримується."})
                response.content_type = "application/json"
                return response
            message = NOT_FOUND if error.code == 404 else error.description
            return jsonify(error=message), error.code
        return render_template("error.html", status=error.code, message=(
            NOT_FOUND if error.code == 404 else error.description
        )), error.code

    @app.get("/")
    def index():
        query = request.args.get("q", "").strip()
        results = []
        message = ""
        status = 200
        if "q" in request.args:
            if not query or len(query) > 100:
                message, status = "Введіть від 1 до 100 символів.", 400
            else:
                try:
                    results = meal_api.search(query)
                    if not results:
                        message = "Страв за цим запитом не знайдено."
                except meal_api.MealServiceError:
                    message, status = SERVICE_ERROR, 503
        return render_template("index.html", query=query, recipes=results, message=message), status

    def external_recipe(external_id):
        try:
            recipe = meal_api.find(str(external_id))
        except meal_api.MealServiceError:
            return None, (render_template("error.html", status=503, message=SERVICE_ERROR), 503)
        if recipe is None:
            abort(404)
        return recipe, None

    @app.get("/discover/<int:external_id>")
    def discover(external_id):
        recipe, error = external_recipe(external_id)
        if error:
            return error
        return render_template("detail.html", recipe=recipe, local=False)

    @app.post("/discover/<int:external_id>/save")
    def save(external_id):
        recipe, error = external_recipe(external_id)
        if error:
            return error
        saved = database.create_recipe(recipe)
        flash("Рецепт збережено." if saved else "Цей рецепт уже є в колекції.")
        return redirect(url_for("collection"), code=303)

    @app.get("/collection")
    def collection():
        query = request.args.get("q", "").strip()
        if len(query) > 100:
            abort(400, description="Пошуковий запит має містити до 100 символів.")
        return render_template("collection.html", query=query, recipes=database.list_recipes(query))

    def local_recipe(recipe_id):
        recipe = database.get_recipe(recipe_id)
        if recipe is None:
            abort(404)
        return recipe

    @app.get("/collection/<int:recipe_id>")
    def details(recipe_id):
        return render_template("detail.html", recipe=local_recipe(recipe_id), local=True)

    @app.route("/collection/<int:recipe_id>/edit", methods=["GET", "POST"])
    def edit(recipe_id):
        recipe = local_recipe(recipe_id)
        if request.method == "POST":
            submitted = {field: request.form.get(field, "") for field in LIMITS}
            try:
                changes = validate(submitted)
            except ValueError as error:
                return render_template("edit.html", recipe=recipe | submitted, limits=LIMITS,
                                       error=str(error)), 400
            if database.update_recipe(recipe_id, changes) is None:
                abort(404)
            flash("Зміни збережено.")
            return redirect(url_for("details", recipe_id=recipe_id), code=303)
        return render_template("edit.html", recipe=recipe, limits=LIMITS)

    @app.post("/collection/<int:recipe_id>/delete")
    def delete(recipe_id):
        if not database.delete_recipe(recipe_id):
            abort(404)
        flash("Рецепт видалено.")
        return redirect(url_for("collection"), code=303)

    @app.route("/api/recipes", methods=["GET", "POST"])
    def api_recipes():
        if request.method in ("GET", "HEAD"):
            query = request.args.get("q", "").strip()
            if len(query) > 100:
                return jsonify(error="Параметр q має містити до 100 символів."), 400
            return jsonify(recipes=database.list_recipes(query))
        try:
            values = validate(request.get_json(silent=True))
        except ValueError as error:
            return jsonify(error=str(error)), 400
        recipe = database.create_recipe(values)
        return jsonify(recipe), 201, {"Location": url_for("api_recipe", recipe_id=recipe["id"])}

    @app.route("/api/recipes/<int:recipe_id>", methods=["GET", "PATCH", "DELETE"])
    def api_recipe(recipe_id):
        if request.method in ("GET", "HEAD"):
            return jsonify(local_recipe(recipe_id))
        if request.method == "DELETE":
            if not database.delete_recipe(recipe_id):
                abort(404)
            return jsonify(deleted=True, id=recipe_id)
        try:
            values = validate(request.get_json(silent=True), partial=True)
        except ValueError as error:
            return jsonify(error=str(error)), 400
        recipe = database.update_recipe(recipe_id, values)
        if recipe is None:
            abort(404)
        return jsonify(recipe)

    return app
