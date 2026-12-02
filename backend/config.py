import os
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

load_dotenv()

MYSQL_URL = os.getenv("MYSQL_URL")
# "1" = encrypted connection that checks the server's certificate (Azure). Off for the local database.
MYSQL_TLS = os.getenv("MYSQL_TLS") == "1"
MONGO_URI = os.getenv("MONGO_URI", "mongodb://localhost:27017")
MONGO_DB = os.getenv("MONGO_DB", "recruittrack")

# The demo (scripts/demo.py) has its own databases, named ..._demo, with invented data about real companies.
DEMO = MONGO_DB.endswith("_demo")
if MYSQL_URL and (make_url(MYSQL_URL).database or "").endswith("_demo") != DEMO:
    raise RuntimeError("MySQL and MongoDB must both be the demo database, or both not.")

# Comma-separated list of frontend URLs allowed to call the API.
# Default is the Vite dev server; on Render set it to the Vercel URL.
CORS_ORIGINS = [
    o.strip().rstrip("/")  # browsers send the origin without a slash, so "https://x.app/" would never match
    for o in os.getenv("CORS_ORIGINS", "http://localhost:5173").split(",")
    if o.strip()
]
