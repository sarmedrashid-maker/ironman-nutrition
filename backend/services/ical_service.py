"""
TrainingPeaks iCal integration.

Fetches the user's TP calendar feed and extracts planned workouts for a given date.
Multiple workouts on the same day (e.g. swim + run) are combined into one result.
"""

import re
import ssl
import urllib.request
from datetime import date, datetime
from typing import Optional

import certifi
from icalendar import Calendar

TP_ICAL_URL = "https://www.trainingpeaks.com/ical/O2LY3RDD7GDRG.ics"
_SSL_CTX = ssl.create_default_context(cafile=certifi.where())


def _clean_description(raw: str) -> str:
    """Strip HTML tags and collapse excessive whitespace from an iCal description."""
    text = re.sub(r"<[^>]+>", "", raw)
    text = re.sub(r"&nbsp;", " ", text)
    text = re.sub(r"&amp;", "&", text)
    text = re.sub(r"&lt;", "<", text)
    text = re.sub(r"&gt;", ">", text)
    text = re.sub(r"\r\n|\r", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


def _parse_duration_seconds(component, dtstart) -> Optional[int]:
    dur = component.get("DURATION")
    if dur:
        return int(dur.dt.total_seconds())
    dtend = component.get("DTEND")
    if dtend:
        end = dtend.dt
        start = dtstart.dt
        if isinstance(end, datetime) and isinstance(start, datetime):
            return int((end - start).total_seconds())
    return None


def _format_duration(seconds: int) -> str:
    h, rem = divmod(seconds, 3600)
    m = rem // 60
    if h and m:
        return f"{h}h {m}m"
    if h:
        return f"{h}h"
    return f"{m}m"


def fetch_workout_for_date(target_date: date) -> Optional[dict]:
    """
    Fetch the TrainingPeaks iCal feed and return the planned workout(s) for target_date.
    Returns None if no workout is scheduled.
    Multiple workouts on the same day are merged into a single response.
    """
    try:
        req = urllib.request.Request(
            TP_ICAL_URL,
            headers={"User-Agent": "IronmanNutritionApp/1.0"},
        )
        with urllib.request.urlopen(req, timeout=15, context=_SSL_CTX) as resp:
            data = resp.read()
    except Exception as e:
        raise RuntimeError(f"Could not fetch TrainingPeaks calendar: {e}")

    cal = Calendar.from_ical(data)

    events = []
    for component in cal.walk():
        if component.name != "VEVENT":
            continue

        dtstart = component.get("DTSTART")
        if dtstart is None:
            continue

        event_date = dtstart.dt
        if isinstance(event_date, datetime):
            event_date = event_date.date()

        if event_date != target_date:
            continue

        title = str(component.get("SUMMARY", "")).strip()
        raw_desc = str(component.get("DESCRIPTION", "")).strip()
        description = _clean_description(raw_desc)
        duration_secs = _parse_duration_seconds(component, dtstart)

        events.append({
            "title": title,
            "description": description,
            "duration_secs": duration_secs,
        })

    if not events:
        return None

    # Merge multiple workouts (swim + bike + run) into one
    titles = [e["title"] for e in events if e["title"]]
    descriptions = [e["description"] for e in events if e["description"]]
    total_secs = sum(e["duration_secs"] for e in events if e["duration_secs"])

    return {
        "title": " + ".join(titles) if titles else "Workout",
        "description": "\n\n---\n\n".join(descriptions) if descriptions else "",
        "duration": _format_duration(total_secs) if total_secs else None,
        "workout_count": len(events),
    }
