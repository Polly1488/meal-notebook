# Книга рецептів

Навчальний застосунок на Flask і SQLite. Він знаходить рецепти за назвою через TheMealDB, відкриває сторінку з інгредієнтами та приготуванням і зберігає вибрані рецепти до локальної колекції. Збережені дані можна переглядати, шукати, редагувати й видаляти без доступу до TheMealDB.

## Запуск

Потрібні Python 3.10+ і SQLite 3.35+ (версію SQLite можна перевірити командою `python -c "import sqlite3; print(sqlite3.sqlite_version)"`).

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -m flask --app app run
```

Відкрийте http://127.0.0.1:5000 і введіть назву страви англійською, наприклад `Arrabiata`. Файл `instance/recipes.sqlite3` створюється автоматично. Для окремої демонстраційної бази можна задати шлях у `MEAL_NOTEBOOK_DB`.

## Власний REST API

- `GET /api/recipes?q=pasta` — список рецептів із необов’язковим пошуком за частиною назви.
- `GET /api/recipes/<id>` — рецепт за локальним ID.
- `POST /api/recipes` — створення. Обов’язкові текстові поля: `name`, `category`, `area`.
- `PATCH /api/recipes/<id>` — зміна переданих полів.
- `DELETE /api/recipes/<id>` — видалення.

Додаткові текстові поля для створення та редагування: `ingredients` (по одному інгредієнту на рядок), `instructions`, `notes`. Для POST і PATCH вкажіть `Content-Type: application/json`. Успішна відповідь має статус 200 або 201, помилки вхідних даних — 400, відсутній ресурс — 404. API створений для локального запуску і не вимагає автентифікації.

Приклад завантаження демонстраційного запису:

```sh
curl -X POST http://127.0.0.1:5000/api/recipes \
  -H 'Content-Type: application/json' \
  -d '{"name":"Pasta with Tomatoes","category":"Vegetarian","area":"Italian"}'
```

У Postman виконайте `GET http://127.0.0.1:5000/api/recipes?q=pasta`. Після створення запису очікується статус `200 OK` і масив `recipes` із цим рецептом.

## Зовнішній сервіс

[TheMealDB API v1](https://www.themealdb.com/api.php) використовує тестовий ключ `1` для розробки та навчання. Застосунок викликає `search.php?s=...` і `lookup.php?i=...`. Фільтр за кількома інгредієнтами та інші позначені в документації Premium-методи потребують платного доступу. Для публікації в магазині застосунків TheMealDB вимагає статусу спонсора.
