import logging
import re

_PRIVATE = [(re.compile(r"Bearer \S+"), "Bearer [KEY]"), (re.compile(r"\b(sk-ant|dlv|tms)[-_][\w-]{8,}", re.I), "[KEY]"),
            (re.compile(r"(?<!\d)(?:\+?91[\s-]?)?[6-9]\d{4}[\s-]?\d{5}(?!\d)"), "[PHONE]")]


class Redact(logging.Filter):
    """A safety net. The code logs ids and codes only; this catches whatever a library lets slip."""

    def filter(self, record: logging.LogRecord) -> bool:
        text = record.getMessage()
        for pattern, name in _PRIVATE:
            text = pattern.sub(name, text)
        record.msg, record.args = text, ()
        return True


def setup() -> None:
    handler = logging.StreamHandler()
    handler.addFilter(Redact())
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler], force=True)
    for noisy in ("httpx", "httpx2", "httpcore", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
