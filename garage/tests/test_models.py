from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase

from catalog.models import Car, Product, Service
from garage.models import Booking, BookingStatusEvent, Order, OrderItem


class GarageModelTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        contacts = {'email': 'demo@example.test', 'customer_name': 'Клиент', 'phone': '+79000000001'}
        cls.order = Order.objects.create(**contacts)
        cls.service = Service.objects.create(title='Осмотр', price=1500)
        cls.booking = Booking.objects.create(**contacts, service=cls.service, car_model='ВАЗ-2106')
        cls.car = Car.objects.create(title='ВАЗ-2106', year=2000, mileage=120000, price=140000)
        cls.product = Product.objects.create(title='Майка', price=600, category=Product.Category.MERCH)

    def test_current_status_and_protected_history(self):
        self.assertEqual(self.booking.status, Booking.Status.NEW)
        self.assertEqual(self.order.status, Order.Status.NEW)
        BookingStatusEvent.objects.create(booking=self.booking, status=self.booking.status)
        with self.assertRaises(ProtectedError):
            self.service.delete()
        with self.assertRaises(ProtectedError):
            self.booking.delete()

    def test_order_item_requires_one_source_and_valid_quantity(self):
        invalid = [
            {'quantity': 1},
            {'car': self.car, 'product': self.product, 'quantity': 1},
            {'car': self.car, 'quantity': 2},
            {'product': self.product, 'quantity': 0},
            {'product': self.product, 'quantity': 100},
        ]
        for fields in invalid:
            with self.subTest(fields=fields), self.assertRaises(IntegrityError), transaction.atomic():
                OrderItem.objects.create(order=self.order, title='Позиция', unit_price=1, **fields)

    def test_order_item_keeps_price_and_title_after_catalog_change(self):
        item = OrderItem.objects.create(
            order=self.order, product=self.product, title=self.product.title, unit_price=self.product.price, quantity=2,
        )
        self.product.title = 'Футболка'
        self.product.price = 900
        self.product.save()
        item.refresh_from_db()
        self.assertEqual(item.title, 'Майка')
        self.assertEqual(item.line_total, Decimal('1200.00'))
        with self.assertRaises(ProtectedError):
            self.product.delete()
