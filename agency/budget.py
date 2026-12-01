from datetime import datetime
from zoneinfo import ZoneInfo

from .db import RuleError, encode, event, setting


def reserve(db, *, operation: str, estimate: int, category: str, timezone: str):
    if type(estimate) is not int or estimate < 0:
        raise RuleError("Invalid cost estimate")
    now = datetime.now(ZoneInfo(timezone))
    day, month = now.date().isoformat(), now.strftime("%Y-%m")
    if db.execute("SELECT 1 FROM expenses WHERE operation=?", (operation,)).fetchone():
        raise RuleError("This operation already has a cost record. Reconcile it before new spending.")
    limits = setting(db, "budget", {"day": 0, "month": 0})
    for period, value in (("day", day), ("month", month)):
        used = db.execute(
            f"""SELECT coalesce(sum(coalesce(actual,estimate)),0) FROM expenses
                WHERE {period}=? OR (actual IS NULL AND status IN ('reserved','uncertain'))""",
            (value,)
        ).fetchone()[0]
        if estimate and used + estimate > limits[period]:
            raise RuleError(f"Estimated cost exceeds the approved {period} budget")
    db.execute(
        "INSERT INTO expenses(operation,at,day,month,category,estimate,status) VALUES(?,?,?,?,?,?,'reserved')",
        (operation, now.timestamp(), day, month, category, estimate)
    )
    event(db, "cost.reserved", operation=operation, estimate=estimate)


def settle(db, operation: str, actual: int | None, usage: dict):
    if actual is not None and (type(actual) is not int or actual < 0):
        raise RuleError("Invalid actual cost")
    status = "recorded" if actual is not None else "uncertain"
    changed = db.execute(
        """UPDATE expenses SET actual=?,usage=?,status=? WHERE operation=?
           AND status IN ('reserved','uncertain')""",
        (actual, encode(usage), status, operation)
    ).rowcount
    if not changed:
        raise RuleError("No unsettled cost reservation exists")
    event(db, "cost." + status, operation=operation, actual=actual)

