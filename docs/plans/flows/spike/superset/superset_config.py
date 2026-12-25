# Trial only: Superset 6.1.0 reading through Truejoin, each user as themselves.
from sqlalchemy.dialects import registry

registry.register("truejoin", "truejoin_sa", "TruejoinDialect")

SECRET_KEY = "trial-only-not-a-secret-0123456789abcdef0123456789abcdef"
SQLALCHEMY_DATABASE_URI = "postgresql+psycopg2://superset:superset@127.0.0.1:5544/superset_meta"
WTF_CSRF_ENABLED = False          # the trial drives the API with a script
TALISMAN_ENABLED = False

# Which Truejoin key a Superset user reads with. In a product this is not a table of keys:
# Truejoin would have to accept the user's own sign-in (the same identity provider) or let a
# trusted Superset act for a named user. Neither exists today; the trial stands in for it.
TRUEJOIN_KEYS = {
    "ayse": "trial-ayse-a-000000000001",
    "burak": "trial-burak-b-000000000002",
    "admin": "trial-admin-0000000000003",
}


def DB_CONNECTION_MUTATOR(uri, params, username, security_manager, source):  # noqa: N802
    if uri.get_backend_name() == "truejoin":
        connect_args = dict(params.get("connect_args") or {})
        # No key for an unknown user: Truejoin then refuses, which is the right failure.
        connect_args["api_key"] = TRUEJOIN_KEYS.get(username or "", "")
        params["connect_args"] = connect_args
    return uri, params

# The cache part of the trial: switched on from the environment so one file serves every run.
import os

if os.environ.get("TRIAL_CACHE") == "1":
    DATA_CACHE_CONFIG = {"CACHE_TYPE": "SimpleCache", "CACHE_DEFAULT_TIMEOUT": 300}
if os.environ.get("TRIAL_CACHE_IMPERSONATION") == "1":
    FEATURE_FLAGS = {"CACHE_IMPERSONATION": True}
