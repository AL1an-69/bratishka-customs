from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.utils import normalize_email

from .models import Booking, Order
from .notifications import queue_booking_notification


@transaction.atomic
def attach_verified_records(user):
    if not user.is_active or not user.email_verified:
        return
    email = normalize_email(user.email)
    for model in (Booking, Order):
        model.objects.filter(email=email, email_verified=True, owner__isnull=True).update(owner=user)


@transaction.atomic
def confirm_guest_record(*, purpose, target_id, email):
    model = {"booking": Booking, "order": Order}.get(purpose)
    email = normalize_email(email)
    if model is None or target_id is None:
        raise ValidationError("Подтверждаемая запись не найдена.")

    record = model.objects.filter(pk=target_id, email=email).first()
    if record is None:
        raise ValidationError("Подтверждаемая запись не найдена.")
    if record.email_verified:
        return record

    record.email_verified = True
    if record.owner_id is None:
        record.owner = get_user_model().objects.filter(
            email=email, is_active=True, email_verified=True,
        ).first()
    record.save(update_fields=["email_verified", "owner"])

    if purpose == "booking":
        queue_booking_notification(record, event_key="created", changes={"created": True})
    return record
