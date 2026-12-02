"""TheMealDB client and conversion to the application's recipe fields."""

import json
import ssl
from urllib.error import URLError
from urllib.parse import urlencode, urlparse
from urllib.request import urlopen

import certifi

BASE_URL = "https://www.themealdb.com/api/json/v1/1/"
TLS_CONTEXT = ssl.create_default_context()
TLS_CONTEXT.load_verify_locations(certifi.where())


class MealServiceError(Exception):
    pass


def clean(value):
    return value.strip() if isinstance(value, str) else ""


def normalize(meal):
    external_id = clean(meal.get("idMeal"))
    name = clean(meal.get("strMeal"))[:160]
    if not external_id.isascii() or not external_id.isdecimal() or not name:
        raise ValueError("Invalid meal")
    ingredients = []
    for index in range(1, 21):
        name_of_ingredient = clean(meal.get(f"strIngredient{index}"))
        measure = clean(meal.get(f"strMeasure{index}"))
        if name_of_ingredient:
            ingredients.append(f"{name_of_ingredient} — {measure}" if measure else name_of_ingredient)
    image = clean(meal.get("strMealThumb"))
    parsed = urlparse(image)
    return {
        "external_id": external_id,
        "name": name,
        "category": clean(meal.get("strCategory"))[:100] or "Без категорії",
        "area": clean(meal.get("strArea"))[:100] or "Невідомо",
        "instructions": clean(meal.get("strInstructions"))[:16000],
        "ingredients": "\n".join(ingredients)[:8000],
        "image_url": image if parsed.scheme == "https" and parsed.netloc == "www.themealdb.com" else "",
    }


def request_recipes(endpoint, parameters):
    try:
        with urlopen(f"{BASE_URL}{endpoint}?{urlencode(parameters)}",
                     timeout=8, context=TLS_CONTEXT) as response:
            meals = json.load(response)["meals"]
        if meals is None:
            return []
        if not isinstance(meals, list):
            raise ValueError("Invalid meal list")
        return [normalize(meal) for meal in meals]
    except (URLError, OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        raise MealServiceError from error


def search(query):
    return request_recipes("search.php", {"s": query})


def find(external_id):
    return next(iter(request_recipes("lookup.php", {"i": external_id})), None)
