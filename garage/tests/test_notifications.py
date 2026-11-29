from smtplib import SMTPAuthenticationError
from unittest.mock import patch

from django.core import mail
from django.db import transaction
from django.test import TestCase, override_settings
from django.urls import reverse

from accounts.models import User
from catalog.models import Service
from garage.models import Booking, BookingNotification, BookingStatusEvent
from garage.notifications import queue_booking_notification, send_booking_notification


@override_settings(SITE_BASE_URL='http://example.test')
class NotificationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('admin@example.test', email_verified=True)
        cls.booking = Booking.objects.create(
            email='client@example.test', email_verified=True, customer_name='Клиент', phone='+79000000001',
            car_model='ВАЗ-2106', service=Service.objects.create(title='Осмотр', price=1500),
        )
        BookingStatusEvent.objects.create(booking=cls.booking, status=cls.booking.status, changed_at=cls.booking.created_at)

    def test_unverified_email_and_duplicate_creation_do_not_send(self):
        self.booking.email_verified = False
        with self.captureOnCommitCallbacks(execute=True):
            queue_booking_notification(self.booking, event_key='created', changes={'created': True})
        self.assertFalse(self.booking.notifications.exists())

        self.booking.email_verified = True
        with self.captureOnCommitCallbacks(execute=True):
            queue_booking_notification(self.booking, event_key='created', changes={'created': True})
            queue_booking_notification(self.booking, event_key='created', changes={'created': True})

        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, [self.booking.email])
        self.assertIn('http://example.test' + reverse('garage:booking_detail', args=[self.booking.pk]), mail.outbox[0].body)
        self.assertEqual(self.booking.notifications.get().status, BookingNotification.Status.SENT)

    def test_rollback_does_not_archive_or_send_notification(self):
        with self.captureOnCommitCallbacks(execute=True):
            with self.assertRaises(RuntimeError), transaction.atomic():
                queue_booking_notification(self.booking, event_key='created', changes={'created': True})
                raise RuntimeError()
        self.assertFalse(self.booking.notifications.exists())
        self.assertEqual(len(mail.outbox), 0)

    def test_smtp_failure_can_be_retried_once(self):
        error = SMTPAuthenticationError(535, b'credentials are not valid')
        with patch('garage.notifications.send_mail', side_effect=error):
            with self.captureOnCommitCallbacks(execute=True):
                queue_booking_notification(self.booking, event_key='created', changes={'created': True})
        stored = self.booking.notifications.get()
        self.assertTrue(Booking.objects.filter(pk=self.booking.pk).exists())
        self.assertEqual(stored.status, BookingNotification.Status.FAILED)
        self.assertIn('535', stored.last_error)
        self.assertNotIn('credentials', stored.last_error)

        self.assertTrue(send_booking_notification(stored.pk))
        self.assertFalse(send_booking_notification(stored.pk))
        self.assertEqual(len(mail.outbox), 1)
        stored.refresh_from_db()
        self.assertEqual(stored.status, BookingNotification.Status.SENT)
        self.assertEqual(stored.attempts, 2)

    def test_admin_save_with_only_note_does_not_start_a_status_interval(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session['email_otp_user_id'] = self.admin.pk
        session.save()
        url = reverse('admin:garage_booking_change', args=[self.booking.pk])
        page = self.client.get(url)
        data = {'status': self.booking.status}
        for inline in page.context['inline_admin_formsets']:
            for field in inline.formset.management_form:
                data[field.html_name] = field.value()

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, {**data, 'new_note': 'Деталь заказа уточнена.'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(self.booking.status_events.count(), 1)
        self.assertEqual(self.booking.updates.get().note, 'Деталь заказа уточнена.')
        self.assertEqual(len(mail.outbox), 1)

        page = self.client.get(url)
        for inline in page.context['inline_admin_formsets']:
            for field in inline.formset.management_form:
                data[field.html_name] = field.value()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(url, data)
        self.assertEqual(response.status_code, 302)
        self.assertEqual(len(mail.outbox), 1)

    def test_admin_can_retry_mail_from_journal(self):
        self.client.force_login(self.admin)
        session = self.client.session
        session['email_otp_user_id'] = self.admin.pk
        session.save()
        with patch('garage.notifications.send_mail', side_effect=OSError):
            with self.captureOnCommitCallbacks(execute=True):
                queue_booking_notification(self.booking, event_key='created', changes={'created': True})
        stored = self.booking.notifications.get()
        self.assertEqual(stored.status, BookingNotification.Status.FAILED)
        response = self.client.post(reverse('admin:garage_bookingnotification_changelist'), {
            'action': 'retry_notifications', '_selected_action': stored.pk,
        })
        self.assertEqual(response.status_code, 302)
        stored.refresh_from_db()
        self.assertEqual(stored.status, BookingNotification.Status.SENT)
