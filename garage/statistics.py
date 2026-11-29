from datetime import UTC

from django.utils import timezone

from .models import Booking


def get_booking_status_times(booking, *, as_of=None):
    as_of = as_of or timezone.now()
    events = list(booking.status_events.filter(changed_at__lte=as_of).order_by('changed_at', 'pk'))
    intervals = []
    totals = dict.fromkeys(Booking.Status.values, 0)

    for index, event in enumerate(events):
        is_current = index == len(events) - 1
        left_at = as_of if is_current else events[index + 1].changed_at
        duration = (left_at.astimezone(UTC) - event.changed_at.astimezone(UTC)).total_seconds()
        intervals.append({
            'status': event.status,
            'entered_at': event.changed_at,
            'left_at': left_at,
            'duration_seconds': duration,
            'is_current': is_current,
        })
        totals[event.status] += duration

    return intervals, totals


def format_duration(seconds):
    days, minutes = divmod(int(seconds) // 60, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    parts = []
    if days:
        parts.append(f'{days} дн.')
    if hours:
        parts.append(f'{hours} ч.')
    parts.append(f'{minutes} мин.')
    return ' '.join(parts)
