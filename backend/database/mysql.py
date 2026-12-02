import ssl

import certifi
from sqlalchemy import create_engine
from backend.config import MYSQL_TLS, MYSQL_URL

_engine = None


def get_engine():
    global _engine

    if _engine is None:
        # certifi = the same public certificate authorities browsers trust; also checks the host name
        args = {"ssl": ssl.create_default_context(cafile=certifi.where())} if MYSQL_TLS else {}
        # pre_ping: replace a connection the server closed while the app was asleep
        _engine = create_engine(MYSQL_URL, pool_pre_ping=True, connect_args=args)

    return _engine
