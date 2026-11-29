from datetime import datetime, timedelta, timezone as datetime_timezone
from unittest.mock import patch

from django.test import TestCase
from django.urls import reverse

from accounts.models import User
from catalog.models import Service
from garage.models import Booking, BookingStatusEvent, Order
from garage.statistics import format_duration, get_booking_status_times


class StatisticsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.admin = User.objects.create_superuser('admin@example.test', email_verified=True)
        cls.client_user = User.objects.create_user('customer@example.test', email_verified=True)
        cls.service = Service.objects.create(title='Осмотр', price=1000)
        cls.start = datetime(2026, 11, 14, 22, 0, tzinfo=datetime_timezone.utc)

    def booking(self, **fields):
        return Booking.objects.create(
            email='guest@example.test', customer_name='Клиент', phone='+79000000001', car_model='ВАЗ-2106',
            service=self.service, **fields,
        )

    def sign_in(self, user):
        self.client.force_login(user)
        session = self.client.session
        session['email_otp_user_id'] = user.pk
        session.save()

    def test_timing_sums_revisited_status_and_keeps_zero_length_intervals(self):
        booking = self.booking(status=Booking.Status.IN_PROGRESS)
        stages = [Booking.Status.NEW, Booking.Status.IN_PROGRESS, Booking.Status.WAITING_PARTS, Booking.Status.IN_PROGRESS]
        for status, hours in zip(stages, [0, 2, 42, 42]):
            BookingStatusEvent.objects.create(booking=booking, status=status, changed_at=self.start + timedelta(hours=hours))

        intervals, totals = get_booking_status_times(booking, as_of=self.start + timedelta(hours=49))
        self.assertEqual([item['status'] for item in intervals], stages)
        self.assertEqual([item['duration_seconds'] for item in intervals], [7200, 144000, 0, 25200])
        self.assertEqual(totals[Booking.Status.IN_PROGRESS], 47 * 3600)
        self.assertEqual(totals[Booking.Status.CONFIRMED], 0)
        self.assertTrue(intervals[-1]['is_current'])
        self.assertEqual(format_duration(totals[Booking.Status.IN_PROGRESS]), '1 дн. 23 ч. 0 мин.')

    def test_overview_uses_current_status_moscow_date_and_seven_day_boundary(self):
        now = self.start + timedelta(days=7)
        moscow_yesterday = now.date()
        ready = self.booking(status=Booking.Status.READY, estimated_ready_date=moscow_yesterday)
        self.booking(status=Booking.Status.COMPLETED, estimated_ready_date=moscow_yesterday)
        self.booking(status=Booking.Status.NEW, estimated_ready_date=moscow_yesterday + timedelta(days=1))
        self.booking(status=Booking.Status.NEW)
        Booking.objects.all().update(created_at=now - timedelta(days=8))
        Booking.objects.filter(pk=ready.pk).update(created_at=self.start)
        order = Order.objects.create(email='order@example.test', customer_name='Покупатель', phone='+79000000001')
        Order.objects.filter(pk=order.pk).update(created_at=self.start)
        self.sign_in(self.admin)
        with patch('garage.staff_views.timezone.now', return_value=now):
            response = self.client.get(reverse('staff:statistics'), {'status': Booking.Status.READY})

        self.assertEqual(response.status_code, 200)
        self.assertEqual([booking.pk for booking in response.context['bookings']], [ready.pk])
        self.assertEqual(response.context['overdue_bookings_count'], 1)
        self.assertEqual(response.context['new_bookings_7d'], 1)
        self.assertEqual(response.context['new_orders_7d'], 1)
        counts = {item['status']: item['count'] for item in response.context['status_counts']}
        self.assertEqual(counts[Booking.Status.NEW], 2)
        self.assertEqual(counts[Booking.Status.WAITING_PARTS], 0)

    def test_client_cannot_access_statistics_or_timing(self):
        booking = self.booking()
        self.sign_in(self.client_user)
        self.assertEqual(self.client.get(reverse('staff:statistics')).status_code, 403)
        self.assertEqual(self.client.get(reverse('staff:booking_timing', args=[booking.pk])).status_code, 403)
