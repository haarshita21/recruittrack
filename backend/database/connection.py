import os
from pathlib import Path
import mysql.connector
from dotenv import load_dotenv
from sqlalchemy.engine import make_url

# Merged app: one .env in the project root (two folders up from this file), shared with Person 2's code.
env_path = Path(__file__).resolve().parents[2] / ".env"
load_dotenv(dotenv_path=env_path)


def get_connection():
    # Same database as Person 2's code: host, port, user, password and database all come from MYSQL_URL
    # (mysql+pymysql://user:password@host:port/database). make_url also decodes %-escaped characters in the password.
    url = os.getenv("MYSQL_URL")
    if not url:
        raise RuntimeError("MYSQL_URL is not set (root .env).")
    parts = make_url(url)
    return mysql.connector.connect(
        host=parts.host or "localhost",
        port=parts.port or 3306,
        database=parts.database,
        user=parts.username,
        password=parts.password or "",
    )
