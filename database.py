"""SQLite persistence for the local recipe collection."""

import sqlite3

from flask import current_app, g

FIELDS = ("name", "category", "area", "instructions", "ingredients", "notes")


def connection():
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.create_function("casefold", 1, str.casefold, deterministic=True)
    return g.db


def init_app(app):
    @app.teardown_appcontext
    def close_connection(error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    with app.app_context(), connection() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS recipes (
                id INTEGER PRIMARY KEY,
                external_id TEXT UNIQUE,
                name TEXT NOT NULL CHECK(length(trim(name)) BETWEEN 1 AND 160),
                category TEXT NOT NULL CHECK(length(trim(category)) BETWEEN 1 AND 100),
                area TEXT NOT NULL CHECK(length(trim(area)) BETWEEN 1 AND 100),
                instructions TEXT NOT NULL DEFAULT '',
                ingredients TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                image_url TEXT NOT NULL DEFAULT ''
            )
        """)


def list_recipes(query):
    rows = connection().execute("""
        SELECT * FROM recipes
        WHERE instr(casefold(name), ?) > 0 OR ? = ''
        ORDER BY id DESC
    """, (query.casefold(), query.casefold()))
    return [dict(row) for row in rows]


def get_recipe(recipe_id):
    row = connection().execute("SELECT * FROM recipes WHERE id = ?", (recipe_id,)).fetchone()
    return dict(row) if row is not None else None


def create_recipe(data):
    with connection() as db:
        row = db.execute("""
            INSERT INTO recipes
                (name, category, area, instructions, ingredients, notes, external_id, image_url)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(external_id) DO NOTHING
            RETURNING *
        """, (*[data.get(field, "") for field in FIELDS],
              data.get("external_id"), data.get("image_url", ""))).fetchone()
    return dict(row) if row is not None else None


def update_recipe(recipe_id, changes):
    fields = [field for field in FIELDS if field in changes]
    assignments = ", ".join(f"{field} = ?" for field in fields)
    with connection() as db:
        row = db.execute(
            f"UPDATE recipes SET {assignments} WHERE id = ? RETURNING *",
            (*[changes[field] for field in fields], recipe_id),
        ).fetchone()
    return dict(row) if row is not None else None


def delete_recipe(recipe_id):
    with connection() as db:
        return db.execute("DELETE FROM recipes WHERE id = ?", (recipe_id,)).rowcount == 1
