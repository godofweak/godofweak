"""Fictional village routine, computed at render time in IST."""

from datetime import date, datetime, timedelta, timezone
from random import Random
from typing import NamedTuple


IST = timezone(timedelta(hours=5, minutes=30))
WAKE = 6 * 60
COMMUTE_WINDOW = 10  # Long enough for renders every ten minutes to catch it.

# Meals come from the world's meal hours and take priority when the student is home.
WEEKDAY = {0: 'reading', 16: 'tv', 18: 'studying', 19: 'walking',
           21: 'homework', 22: 'coding', 23: 'gaming'}
SATURDAY = {0: 'reading', 9: 'walking', 11: 'electronics', 14: 'coding',
            16: 'gaming', 18: 'studying', 21: 'homework', 22: 'tv'}
SUNDAY = {0: 'reading', 8: 'walking', 10: 'studying', 12: 'reading',
          14: 'gaming', 16: 'electronics', 19: 'coding', 21: 'tv', 23: 'reading'}


class DailyRoutine(NamedTuple):
    bedtime: int
    departure: int | None
    returning: int | None


def daily_routine(day: date, seed: str | int = '') -> DailyRoutine:
    # Date-scoped RNG: two renders on one local date pick the same minutes.
    seed = seed if type(seed) in (int, str) else ''
    rng = Random(f'{day.isoformat()}:{seed}')
    bedtime = rng.randint(0, 2 * 60)
    if day.weekday() >= 5:
        return DailyRoutine(bedtime, None, None)
    return DailyRoutine(bedtime, rng.randint(7 * 60 + 15, 7 * 60 + 30),
                        rng.randint(16 * 60 + 30, 18 * 60))


def activity_at(local_time: datetime, seed: str | int, meal: bool) -> str:
    minute = local_time.hour * 60 + local_time.minute
    bedtime, departure, returning = daily_routine(local_time.date(), seed)
    if bedtime <= minute < WAKE:
        return 'sleep'
    if departure is not None and returning is not None:
        if departure <= minute < departure + COMMUTE_WINDOW:
            return 'departure'
        if departure + COMMUTE_WINDOW <= minute < returning:
            return 'away'
        if returning <= minute < returning + COMMUTE_WINDOW:
            return 'return'
    if meal:
        return 'eating'
    weekday = local_time.weekday()
    schedule = SATURDAY if weekday == 5 else SUNDAY if weekday == 6 else WEEKDAY
    slot = max(hour for hour in schedule if hour <= local_time.hour)
    # Keep mornings and meal/commute transitions intact; rotate free-time blocks
    # as a group so a day still contains all its planned kinds of activities.
    free_slots = tuple(hour for hour in schedule if hour >= (14 if weekday >= 5 else 18))
    if slot not in free_slots:
        return schedule[slot]
    activities = [schedule[hour] for hour in free_slots]
    private_seed = seed if type(seed) in (str, int) else ''
    Random(f'{local_time.date().isoformat()}:{private_seed}:free-time').shuffle(activities)
    return activities[free_slots.index(slot)]
