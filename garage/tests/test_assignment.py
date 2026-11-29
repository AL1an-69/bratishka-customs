import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.db import connection, connections, transaction
from django.test import TestCase, TransactionTestCase

from accounts.models import User
from accounts.utils import MANAGERS_GROUP
from catalog.models import Service
from garage.assignment import assign_next_manager, distribute_unassigned
from garage.models import AssignmentCursor, Booking, Order


CONTACTS = {'email': 'client@example.test', 'customer_name': 'Клиент', 'phone': '+79000000001'}


def create_managers():
    call_command('setup_roles', stdout=StringIO())
    group = Group.objects.get(name=MANAGERS_GROUP)
    users = []
    for index in range(1, 4):
        user = User.objects.create_user(f'manager{index}@example.test', is_staff=True, email_verified=True)
        user.groups.add(group)
        users.append(user)
    return users


class AssignmentTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.managers = create_managers()
        cls.service = Service.objects.create(title='Осмотр', price=1000)

    def create_booking(self):
        return Booking.objects.create(**CONTACTS, service=self.service, car_model='ВАЗ-2106')

    def test_shared_queue_skips_disabled_manager_and_does_not_move_for_existing_assignment(self):
        first, disabled, third = self.managers
        booking = self.create_booking()
        assign_next_manager(booking)
        self.assertEqual(booking.assigned_manager, first)

        disabled.is_active = False
        disabled.save(update_fields=['is_active'])
        order = Order.objects.create(**CONTACTS)
        assign_next_manager(order)
        assign_next_manager(booking)
        self.assertEqual(order.assigned_manager, third)
        self.assertEqual(AssignmentCursor.objects.get(pk=1).last_manager_id, third.pk)

        next_booking = self.create_booking()
        assign_next_manager(next_booking)
        self.assertEqual(next_booking.assigned_manager, first)

    def test_rollback_keeps_the_next_turn(self):
        with self.assertRaises(RuntimeError), transaction.atomic():
            order = Order.objects.create(**CONTACTS)
            assign_next_manager(order)
            raise RuntimeError()
        self.assertFalse(Order.objects.exists())
        self.assertEqual(AssignmentCursor.objects.get(pk=1).last_manager_id, 0)

    def test_distribution_uses_one_queue_for_old_unassigned_records(self):
        User.objects.filter(pk__in=[manager.pk for manager in self.managers]).update(is_active=False)
        first = Order.objects.create(**CONTACTS)
        second = self.create_booking()
        assign_next_manager(first)
        assign_next_manager(second)
        self.assertIsNone(first.assigned_manager_id)
        self.assertIsNone(second.assigned_manager_id)
        self.assertEqual(AssignmentCursor.objects.get(pk=1).last_manager_id, 0)

        User.objects.filter(pk__in=[manager.pk for manager in self.managers]).update(is_active=True)
        distributed = distribute_unassigned()
        self.assertEqual(distributed, [first, second])
        self.assertEqual([record.assigned_manager_id for record in distributed], [user.pk for user in self.managers[:2]])
        self.assertEqual(distribute_unassigned(), [])


class ConcurrentAssignmentTests(TransactionTestCase):
    def test_concurrent_connections_take_distinct_turns_on_file_sqlite(self):
        manager_ids = [user.pk for user in create_managers()]
        service = Service.objects.create(title='Осмотр', price=1000)
        AssignmentCursor.objects.get_or_create(pk=1)
        order_kinds = ['booking', 'order', 'booking', 'order']
        ready = Barrier(len(order_kinds))

        with TemporaryDirectory() as directory:
            path = Path(directory) / 'assignment.sqlite3'
            connection.ensure_connection()
            with closing(sqlite3.connect(path)) as copy:
                connection.connection.backup(copy)

            def submit(kind):
                # Each thread uses its own connection to a copy of the committed test data.
                worker_connection = connections['default']
                worker_connection.settings_dict = {**worker_connection.settings_dict, 'NAME': str(path)}
                try:
                    ready.wait(timeout=10)
                    with transaction.atomic():
                        if kind == 'booking':
                            record = Booking.objects.create(**CONTACTS, service_id=service.pk, car_model='ВАЗ-2106')
                        else:
                            record = Order.objects.create(**CONTACTS)
                        assign_next_manager(record)
                    return record.created_at, kind, record.pk, record.assigned_manager_id
                finally:
                    worker_connection.close()

            with ThreadPoolExecutor(max_workers=len(order_kinds)) as executor:
                records = sorted(executor.map(submit, order_kinds))

        self.assertEqual([record[-1] for record in records], [*manager_ids, manager_ids[0]])
