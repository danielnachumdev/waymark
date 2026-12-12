from waymark.schemas.recurrence import RecurrenceRule

_WEEKDAY_LABELS = {
    "MO": "Mon",
    "TU": "Tue",
    "WE": "Wed",
    "TH": "Thu",
    "FR": "Fri",
    "SA": "Sat",
    "SU": "Sun",
}


class RecurrenceSummary:
    """Locale-neutral English token summary for API / SPA i18n formatting."""

    def summarize(self, rule: RecurrenceRule) -> str:
        base = self._freq_phrase(rule)
        ends = self._ends_phrase(rule)
        mode = " after completion" if rule.mode == "completion" else ""
        if ends:
            return f"{base}{mode}; {ends}"
        return f"{base}{mode}"

    def _freq_phrase(self, rule: RecurrenceRule) -> str:
        n = rule.interval
        if rule.freq == "daily":
            return "Every day" if n == 1 else f"Every {n} days"
        if rule.freq == "weekly":
            days = ""
            if rule.by_weekday:
                days = " on " + ", ".join(_WEEKDAY_LABELS[d] for d in rule.by_weekday)
            if n == 1:
                return f"Every week{days}"
            return f"Every {n} weeks{days}"
        if rule.freq == "monthly":
            day = f" on day {rule.by_monthday}" if rule.by_monthday else ""
            if n == 1:
                return f"Every month{day}"
            return f"Every {n} months{day}"
        if n == 1:
            return "Every year"
        return f"Every {n} years"

    def _ends_phrase(self, rule: RecurrenceRule) -> str:
        if rule.ends.type == "never":
            return ""
        if rule.ends.type == "until":
            return f"until {rule.ends.until.isoformat()}"
        return f"{rule.ends.count} times"
