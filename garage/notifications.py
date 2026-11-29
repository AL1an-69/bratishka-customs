from functools import partial
from smtplib import SMTPResponseException

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import F
from django.template import TemplateDoesNotExist
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from .models import Booking, BookingNotification


def booking_change_lines(changes):
    lines = []
    if changes.get('created'):
        lines.append('Заявка принята.')
    if 'new_status' in changes:
        new_label = Booking.Status(changes['new_status']).label
        if changes.get('old_status'):
            old_label = Booking.Status(changes['old_status']).label
            lines.append(f'Статус изменился с «{old_label}» на «{new_label}».')
        else:
            lines.append(f'Новый статус — «{new_label}».')
    for note in changes.get('notes', []):
        lines.append(f'Комментарий мастера: {note}')
    if changes.get('has_new_photos'):
        lines.append('Мастер добавил фотографию. Она доступна в кабинете.')
    if 'agreed_price' in changes:
        price = 'Уточняется' if changes['agreed_price'] is None else f"{changes['agreed_price']} ₽"
        lines.append(f'Согласованная стоимость: {price}.')
    if 'estimated_ready_date' in changes:
        ready_date = changes['estimated_ready_date'] or 'Уточняется'
        lines.append(f'Плановая дата выдачи: {ready_date}.')
    return lines


def booking_message(context):
    try:
        return render_to_string('emails/booking_notification.txt', context)
    except TemplateDoesNotExist:
        lines = [
            f"Bratishka Customs · Заявка №{context['booking_number']}",
            f"Услуга: {context['service_title']}",
            f"Автомобиль: {context['car_model']}",
            f"Статус: {context['status_label']}",
            *context['change_lines'],
            f"Открыть заявку: {context['details_url']}",
        ]
        if context['registration_url']:
            lines.append(f"Регистрация: {context['registration_url']}")
        return '\n'.join(lines)


def queue_booking_notification(booking, *, event_key, changes):
    if not booking.email_verified:
        return
    lines = booking_change_lines(changes)
    if not lines:
        return

    site_url = settings.SITE_BASE_URL.rstrip('/')
    context = {
        'booking_number': booking.pk,
        'service_title': booking.service.title,
        'car_model': booking.car_model,
        'status_label': booking.get_status_display(),
        'change_lines': lines,
        'details_url': site_url + reverse('garage:booking_detail', args=[booking.pk]),
        'registration_url': site_url + reverse('accounts:register') if not booking.owner_id else '',
    }
    notification, created = BookingNotification.objects.get_or_create(
        booking=booking,
        event_key=event_key,
        defaults={
            'recipient': booking.email,
            'subject': f'Bratishka Customs · Заявка №{booking.pk}',
            'body': booking_message(context),
        },
    )
    if created:
        transaction.on_commit(partial(send_booking_notification, notification.pk), robust=True)


def send_booking_notification(notification_id):
    status = BookingNotification.Status
    claimed = BookingNotification.objects.filter(
        pk=notification_id, status__in=[status.PENDING, status.FAILED],
    ).update(status=status.SENDING, attempts=F('attempts') + 1, last_error='')
    if not claimed:
        return False

    notification = BookingNotification.objects.get(pk=notification_id)
    try:
        sent_count = send_mail(notification.subject, notification.body, settings.DEFAULT_FROM_EMAIL, [notification.recipient])
        if sent_count != 1:
            raise RuntimeError('Почтовый сервер не подтвердил отправку.')
    except Exception as error:
        description = type(error).__name__
        if isinstance(error, SMTPResponseException):
            description += f' (SMTP {error.smtp_code})'
        BookingNotification.objects.filter(pk=notification_id).update(status=status.FAILED, last_error=description)
        return False

    BookingNotification.objects.filter(pk=notification_id).update(status=status.SENT, sent_at=timezone.now())
    return True
