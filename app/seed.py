import json
from collections import Counter
from pathlib import Path
from app.db import Dish, Restaurant, Session


def read(name):
    path = Path(__file__).resolve().parents[1] / "dataset" / f"{name}.json"
    return json.loads(path.read_text(encoding="utf8"))


def seed():
    restaurants, dishes = read("restaurants"), read("dishes")
    ids = {r["id"] for r in restaurants}
    if (
        len(ids) != 120
        or len(restaurants) != 120
        or len({d["id"] for d in dishes}) != 3000
        or Counter(d["restaurant_id"] for d in dishes) != {i: 25 for i in ids}
    ):
        raise ValueError("Unexpected catalogue IDs or dish counts")
    with Session.begin() as db:
        for model, rows in [(Restaurant, restaurants), (Dish, dishes)]:
            existing = {row.id: row for row in db.query(model)}
            for row in rows:
                obj = existing.get(row["id"])
                if obj is None:
                    db.add(model(**row))
                else:
                    for key, value in row.items():
                        setattr(obj, key, value)
            db.flush()
    print("Loaded 120 restaurants and 3000 dishes")


if __name__ == "__main__":
    seed()
