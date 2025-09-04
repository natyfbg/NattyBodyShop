# backend/seed.py
from datetime import datetime
from app import db  # assumes your app.py exposes a connected `db` (PyMongo)

# ---- Templates to seed -------------------------------------------------------

TEMPLATES = [
    {
        "_id": "tpl_gen",
        "name": "General Fitness Assessment",
        "description": "Baseline strength, endurance, and core tests.",
        "schema": {
            "title": "General",
            "sections": [
                {
                    "title": "Strength",
                    "fields": [
                        {"key": "pushups_max", "label": "Push-ups", "type": "number"},
                        {"key": "squat_5rm", "label": "Squat 5RM (kg)", "type": "number"},
                    ],
                }
            ],
        },
        "scoring_rules": {
            "placement": {
                "beginner": {"pushups_max": "< 10"},
                "intermediate": {"pushups_max": "10-25"},
                "advanced": {"pushups_max": ">= 26"},
            },
            "formula": "(pushups_max * 1.0) + (squat_5rm * 0.2)",
            # optional explicit order:
            "order": ["advanced", "intermediate", "beginner"],
        },
        "created_at": datetime.utcnow(),
    }
]

# ---- Seeding helpers ---------------------------------------------------------

def seed_templates():
    """
    Upsert templates so running this multiple times is safe.
    Returns simple stats dict.
    """
    inserted = 0
    updated = 0

    # Ensure helpful indexes
    db.assessment_templates.create_index("name")

    for tpl in TEMPLATES:
        doc = tpl.copy()
        doc["updated_at"] = datetime.utcnow()

        # Build $set and $setOnInsert to preserve created_at on updates
        set_on_insert = {"created_at": doc.get("created_at", datetime.utcnow())}
        to_set = {k: v for k, v in doc.items() if k not in {"_id", "created_at"}}

        res = db.assessment_templates.update_one(
            {"_id": doc["_id"]},
            {"$set": to_set, "$setOnInsert": set_on_insert},
            upsert=True,
        )

        if res.upserted_id is not None:
            inserted += 1
        elif res.modified_count:
            updated += 1

    total = db.assessment_templates.count_documents({})
    return {"inserted": inserted, "updated": updated, "total": total}


# ---- Entrypoint --------------------------------------------------------------

if __name__ == "__main__":
    stats = seed_templates()
    print(f"Templates seeded. Inserted: {stats['inserted']}, Updated: {stats['updated']}, Total now: {stats['total']}")
