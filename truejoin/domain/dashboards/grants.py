"""The read access a published dashboard needs, as statements a DBA can run.

A dashboard is read by the BI tool's own database account, not by this
server. That account must be allowed to read every table the profile names,
and nothing else is asked for.
"""

from __future__ import annotations

from truejoin.domain.dashboards.profile import Profile


def tables_read(profile: Profile) -> tuple[str, ...]:
    """Every table the profile reads, once each, in the order it names them."""
    names = [profile.fact.table, *(join.table for join in profile.joins)]
    return tuple(dict.fromkeys(names))


def grants(profile: Profile, account: str) -> tuple[str, ...]:
    """One ``GRANT SELECT`` per table, in the profile's dialect."""
    return tuple(_grant(profile.dialect, table, account) for table in tables_read(profile))


def _grant(dialect: str, table: str, account: str) -> str:
    if dialect == "mysql":
        quoted = "`" + table.replace("`", "``") + "`"
        # The host part is the DBA's to fill in: it is not known from here.
        return f"GRANT SELECT ON {quoted} TO '{account.replace(chr(39), chr(39) * 2)}'@'%';"
    if dialect == "tsql":
        return f"GRANT SELECT ON [{table.replace(']', ']]')}] TO [{account.replace(']', ']]')}];"
    quoted = '"' + table.replace('"', '""') + '"'
    grantee = '"' + account.replace('"', '""') + '"'
    return f"GRANT SELECT ON {quoted} TO {grantee};"
