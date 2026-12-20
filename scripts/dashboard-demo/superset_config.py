# Superset for the dashboard demo: its own data in the demo's PostgreSQL.
import os

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]
SQLALCHEMY_DATABASE_URI = os.environ["SUPERSET_META_URI"]
WTF_CSRF_ENABLED = True
TALISMAN_ENABLED = False
