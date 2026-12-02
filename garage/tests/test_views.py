import re
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse

from catalog.models import Car, Product, Service
from garage.models import Booking, Order


class BookingFormTests(TestCase):
    def test_service_prefill_ignores_invalid_input(self):
        service = Service.objects.create(title="Диагностика", price=800)
        url = reverse("garage:booking_create")
        response = self.client.get(url, {"service": service.pk})
        self.assertEqual(response.context["form"]["service"].value(), str(service.pk))
        response = self.client.get(url, {"service": "abc"})
        self.assertEqual(response.context["form"]["service"].value(), "")

    def test_invalid_phone_and_archived_service_keep_the_entered_name(self):
        service = Service.objects.create(title="Архивная услуга", price=800, is_active=False)
        response = self.client.post(reverse("garage:booking_create"), {
            "customer_name": "Иван", "email": "ivan@example.com", "phone": "8+91234567890",
            "car_model": "ВАЗ 2105", "service": service.pk,
        })

        form = response.context["form"]
        self.assertEqual(form["customer_name"].value(), "Иван")
        self.assertIn("phone", form.errors)
        self.assertIn("service", form.errors)
        self.assertFalse(Booking.objects.exists())

    def test_signed_in_customer_cannot_override_owner_or_email(self):
        customer = get_user_model().objects.create_user(email="owner@example.com", email_verified=True)
        different_user = get_user_model().objects.create_user(email="other@example.com", email_verified=True)
        service = Service.objects.create(title="Диагностика", price=800)
        self.client.force_login(customer)
        session = self.client.session
        session["email_otp_user_id"] = customer.pk
        session.save()

        response = self.client.post(reverse("garage:booking_create"), {
            "customer_name": "Иван", "email": different_user.email, "phone": " +7 (912) 345-67-89 ",
            "car_model": "ВАЗ 2105", "service": service.pk, "owner": different_user.pk,
            "status": Booking.Status.COMPLETED,
        })

        self.assertRedirects(response, reverse("garage:submitted"))
        booking = Booking.objects.get()
        self.assertEqual(booking.owner, customer)
        self.assertEqual(booking.email, customer.email)
        self.assertEqual(booking.status, Booking.Status.NEW)
        self.assertEqual(booking.phone, "+7 (912) 345-67-89")
        self.assertEqual(booking.status_events.get().changed_at, booking.created_at)

    def test_guest_confirmation_claims_only_its_own_booking_for_an_existing_account(self):
        customer = get_user_model().objects.create_user(email="owner@example.com", email_verified=True)
        service = Service.objects.create(title="Диагностика", price=800)
        details = {"phone": "+79123456789", "car_model": "ВАЗ 2105"}
        different_booking = Booking.objects.create(
            **details, email=customer.email, customer_name="Другая заявка", service=service,
        )
        self.client.post(reverse("garage:booking_create"), {
            **details, "email": "OWNER@example.com", "customer_name": "Иван", "service": service.pk,
        })

        booking = Booking.objects.get(customer_name="Иван")
        self.assertIsNone(booking.owner)
        code = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
        response = self.client.post(reverse("accounts:verify"), {"code": code})

        self.assertRedirects(response, reverse("garage:submitted"))
        booking.refresh_from_db()
        different_booking.refresh_from_db()
        self.assertEqual(booking.owner, customer)
        self.assertTrue(booking.email_verified)
        self.assertIsNone(different_booking.owner)
        self.assertFalse(different_booking.email_verified)
        self.assertNotIn("email_otp_user_id", self.client.session)


class CartViewTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.product = Product.objects.create(title="Перчатки", price=100, category=Product.Category.ACCESSORY)
        cls.car = Car.objects.create(title="ВАЗ 2105", price=10000, year=1985, mileage=50000)

    def cart_post(self, action, **kwargs):
        data = {"kind": "product", "object_id": self.product.pk, **kwargs}
        return self.client.post(reverse(f"garage:cart_{action}"), data)

    def test_quantity_limits_and_removal(self):
        self.assertEqual(self.client.get(reverse("garage:cart_add")).status_code, 405)
        self.cart_post("add", quantity=98)
        self.cart_post("add", quantity=2)
        self.cart_post("add", kind="car", object_id=self.car.pk, quantity=2)
        self.cart_post("update", quantity=0)
        page = self.client.get(reverse("garage:cart"))
        self.assertEqual([item["quantity"] for item in page.context["cart_items"]], [98])

        self.cart_post("update", quantity=2)
        self.cart_post("add", kind="car", object_id=self.car.pk)
        self.cart_post("add", kind="car", object_id=self.car.pk)
        self.cart_post("remove")
        page = self.client.get(reverse("garage:cart"))
        self.assertEqual([item["kind"] for item in page.context["cart_items"]], ["car"])
        self.assertEqual(page.context["cart_total"], Decimal("10000.00"))

    def test_unavailable_cart_item_blocks_checkout_even_if_other_items_are_available(self):
        self.cart_post("add")
        self.cart_post("add", kind="car", object_id=self.car.pk)
        checkout_url = reverse("garage:checkout")
        start = self.client.get(checkout_url)
        token = start.context["form"]["checkout_token"].value()
        Product.objects.filter(pk=self.product.pk).update(is_active=False)

        response = self.client.post(checkout_url, {
            "customer_name": "Иван", "email": "ivan@example.com", "phone": "+79123456789",
            "checkout_token": token,
        })

        self.assertContains(response, "Некоторые позиции недоступны")
        self.assertNotContains(response, 'name="checkout_token"')
        self.assertTrue(response.context["cart_has_unavailable"])
        self.assertFalse(Order.objects.exists())
        self.assertEqual(len(response.context["cart_items"]), 2)
        self.assertEqual(response.context["cart_total"], Decimal("10000.00"))

    def test_removed_product_can_be_cleared_without_showing_an_invalid_price(self):
        self.cart_post("add")
        self.cart_post("add", kind="car", object_id=self.car.pk)
        Product.objects.filter(pk=self.product.pk).delete()

        for name in ("cart", "checkout"):
            with self.subTest(page=name):
                response = self.client.get(reverse(f"garage:{name}"))
                self.assertContains(response, "Позиция недоступна")
                self.assertNotContains(response, "None ₽")
                self.assertEqual(response.context["cart_total"], Decimal("10000.00"))
                self.assertFalse(response.context["cart_can_checkout"])
        self.assertNotContains(response, 'name="checkout_token"')

        self.assertRedirects(self.cart_post("remove"), reverse("garage:cart"))
        response = self.client.get(reverse("garage:checkout"))
        self.assertContains(response, 'name="checkout_token"')

    def test_empty_checkout_explains_why_the_form_is_unavailable(self):
        url = reverse("garage:checkout")
        response = self.client.get(url)
        self.assertContains(response, "Корзина пуста")
        self.assertNotContains(response, 'name="checkout_token"')
        self.assertNotIn("checkout", self.client.session)

        response = self.client.post(url, {
            "customer_name": "Иван", "email": "ivan@example.com", "phone": "+79123456789",
            "checkout_token": "expired",
        })
        self.assertContains(response, "Корзина пуста")
        self.assertNotContains(response, 'name="checkout_token"')
        self.assertFalse(Order.objects.exists())

    def test_price_change_rotates_rendered_token_and_ignores_posted_price(self):
        self.cart_post("add", quantity=2)
        url = reverse("garage:checkout")
        start = self.client.get(url)
        token = start.context["form"]["checkout_token"].value()
        data = {
            "customer_name": "Иван", "email": "ivan@example.com", "phone": "+79123456789",
            "checkout_token": token, "unit_price": "1.00", "cart_total": "1.00",
        }
        Product.objects.filter(pk=self.product.pk).update(price=150)

        response = self.client.post(url, data)
        self.assertContains(response, "Подтвердите оформление еще раз")
        self.assertEqual(response.context["cart_total"], Decimal("300.00"))
        self.assertFalse(Order.objects.exists())
        new_token = response.context["form"]["checkout_token"].value()
        self.assertNotEqual(new_token, token)
        self.assertContains(response, f'value="{new_token}"')

        response = self.client.post(url, {**data, "checkout_token": new_token})
        self.assertRedirects(response, reverse("accounts:verify"), fetch_redirect_response=False)
        self.assertEqual(Order.objects.get().items.get().line_total, Decimal("300.00"))

    def test_guest_can_retry_confirmation_after_checkout_is_interrupted(self):
        self.cart_post("add")
        url = reverse("garage:checkout")
        page = self.client.get(url)
        data = {
            "customer_name": "Иван", "email": "ivan@example.com", "phone": "+79123456789",
            "checkout_token": page.context["form"]["checkout_token"].value(),
        }
        with patch("garage.views._start_guest_confirmation", side_effect=RuntimeError("Прерван запрос")):
            with self.assertRaises(RuntimeError):
                self.client.post(url, data)
        order = Order.objects.get()
        self.assertFalse(mail.outbox)

        response = self.client.post(url, {**data, "email": "different@example.com"})
        self.assertRedirects(response, reverse("accounts:verify"))
        self.assertEqual(Order.objects.get(), order)
        self.assertEqual([message.to for message in mail.outbox], [["ivan@example.com"]])
        self.assertNotIn("cart", self.client.session)

        code = re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()
        response = self.client.post(reverse("accounts:verify"), {"code": code})
        self.assertRedirects(response, reverse("garage:submitted"))
        order.refresh_from_db()
        self.assertTrue(order.email_verified)
