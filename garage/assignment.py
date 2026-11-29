from django.db import transaction

from .models import AssignmentCursor, Booking, Order
from .permissions import eligible_managers


def _assign(instance, candidates, cursor):
    manager = next((user for user in candidates if user.pk > cursor.last_manager_id), candidates[0])
    instance.assigned_manager = manager
    instance.save(update_fields=['assigned_manager'])
    cursor.last_manager_id = manager.pk


def assign_next_manager(instance):
    """Call in the same write transaction that creates or loads the record."""
    if instance.assigned_manager_id is not None:
        return

    candidates = eligible_managers()
    if not candidates:
        return

    cursor, _ = AssignmentCursor.objects.get_or_create(pk=1)
    _assign(instance, candidates, cursor)
    cursor.save(update_fields=['last_manager_id'])


@transaction.atomic
def distribute_unassigned():
    candidates = eligible_managers()
    if not candidates:
        return []

    records = [*Booking.objects.filter(assigned_manager=None), *Order.objects.filter(assigned_manager=None)]
    records.sort(key=lambda record: (record.created_at, record._meta.model_name, record.pk))
    if not records:
        return []

    cursor, _ = AssignmentCursor.objects.get_or_create(pk=1)
    for record in records:
        _assign(record, candidates, cursor)
    cursor.save(update_fields=['last_manager_id'])
    return records
