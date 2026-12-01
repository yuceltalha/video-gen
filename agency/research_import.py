import csv
from io import StringIO

from .db import RuleError
from .editorial import record_observation


COLUMNS = {"url", "collected", "topic", "hook", "seconds", "narration", "visual", "views", "engagement"}


def import_observations(db, competitor, contents):
    if len(contents) > 250_000:
        raise RuleError("Import up to 250 KB of CSV observations")
    try:
        reader = csv.DictReader(StringIO(contents.decode("utf-8-sig")))
        if not reader.fieldnames or set(reader.fieldnames) != COLUMNS or len(reader.fieldnames) != len(COLUMNS):
            raise RuleError("Use the columns url, collected, topic, hook, seconds, narration, visual, views, engagement")
        count = 0
        for line in reader:
            if None in line or any(value is None for value in line.values()):
                raise RuleError(f"CSV row {reader.line_num} has missing or extra cells")
            record_observation(db, competitor, line["url"], line["collected"], line["topic"], line["hook"],
                               line["seconds"], line["narration"], line["visual"], line["views"], line["engagement"])
            count += 1
        if not count:
            raise RuleError("The CSV contains no observations")
        return count
    except (UnicodeDecodeError, csv.Error) as exc:
        raise RuleError("Provide a UTF-8 CSV file") from exc
