# app.py
from flask import Flask, jsonify
from flask_cors import CORS
from pymongo import MongoClient, ASCENDING
from dotenv import load_dotenv
import os

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.getenv("SECRET_KEY", "dev-secret"),
    JSON_SORT_KEYS=False,
)

# CORS: allow your dev frontend; comma-separate to allow multiple
cors_origins = [o.strip() for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",") if o.strip()]
CORS(app, resources={r"/api/*": {"origins": cors_origins}}, supports_credentials=True)

# Mongo connection
mongo_uri = os.getenv("MONGO_URI", "mongodb://localhost:27017")
client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
db = client[os.getenv("MONGO_DB", "fit_assess")]

# Fail fast if DB unavailable (optional but handy in dev)
try:
    client.admin.command("ping")
except Exception as e:
    # Raise to surface the misconfig early; or log/print if you prefer
    raise RuntimeError(f"Mongo connection failed: {e}")

# Indexes (note: unique index on email will fail if duplicates already exist)
db.users.create_index("email", unique=True)
db.assessment_invites.create_index("token", unique=True)
db.assessment_submissions.create_index([("invite_id", ASCENDING)])

# Import routes after db is initialized to avoid circulars
from routes_public import public_bp
from routes_admin import admin_bp

# Route prefixes (consistent and explicit)
app.register_blueprint(public_bp, url_prefix="/api")
app.register_blueprint(admin_bp, url_prefix="/api/admin")

@app.get("/api/health")
def health():
    return {"ok": True}

# Simple JSON errors (nice for frontend)
@app.errorhandler(404)
def _404(e): return jsonify(error=str(e)), 404

@app.errorhandler(400)
def _400(e): return jsonify(error=str(e)), 400

if __name__ == "__main__":
    app.run(port=int(os.getenv("PORT", "5001")), debug=True)
