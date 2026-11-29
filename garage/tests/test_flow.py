import io
import re
from decimal import Decimal
from tempfile import TemporaryDirectory

from django.contrib.admin.models import LogEntry
from django.contrib.auth.models import Group
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from accounts.models import User
from catalog.models import Car, Product, Service
from garage.models import AssignmentCursor, Booking, BookingNotification, Order


@override_settings(PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class CustomerFlowTests(TestCase):
    password = "Garage-track-42-password"
    contacts = {"customer_name": "Клиент", "phone": "+7 (900) 000-00-01"}

    @classmethod
    def setUpTestData(cls):
        call_command("setup_roles", verbosity=0, stdout=io.StringIO())
        group = Group.objects.get(name="Менеджеры")
        cls.manager = User.objects.create_user("manager@example.test", cls.password, is_staff=True)
        cls.manager.groups.add(group)
        cls.other_manager = User.objects.create_user("other-manager@example.test", cls.password, is_staff=True)
        cls.other_manager.groups.add(group)
        cls.service = Service.objects.create(title="Диагностика", description="Осмотр", price=1200)
        cls.car = Car.objects.create(title="ВАЗ-2105", description="Демо", price=90000, year=2005, mileage=95000)
        cls.product = Product.objects.create(title="Кепка", description="Демо", price=500, category="merch")

    def last_code(self, email):
        message = mail.outbox[-1]
        self.assertEqual(message.to, [email])
        return re.search(r"\b[0-9]{6}\b", message.body).group()

    def sign_in(self, client, user):
        response = client.post(reverse("accounts:login"), {"email": user.email, "password": self.password})
        self.assertRedirects(response, reverse("accounts:verify"), fetch_redirect_response=False)
        self.assertNotIn("email_otp_user_id", client.session)
        response = client.post(reverse("accounts:verify"), {"code": self.last_code(user.email)})
        self.assertRedirects(response, reverse("garage:dashboard"))

    def register(self, client, email):
        response = client.post(reverse("accounts:register"), {
            "email": email,
            "password1": self.password,
            "password2": self.password,
        })
        self.assertRedirects(response, reverse("accounts:verify"))
        response = client.post(reverse("accounts:verify"), {"code": self.last_code(email.lower())})
        self.assertRedirects(response, reverse("garage:dashboard"))
        return User.objects.get(email=email.lower())

    def admin_inline_fields(self, client, url):
        page = client.get(url)
        self.assertEqual(page.status_code, 200)
        return {
            field.html_name: field.value()
            for inline in page.context["inline_admin_formsets"]
            for field in inline.formset.management_form
        }

    def test_guest_booking_becomes_owned_and_manager_updates_it(self):
        staff = Client()
        self.sign_in(staff, self.manager)
        email = "client@example.test"
        before = len(mail.outbox)
        response = self.client.post(reverse("garage:booking_create"), {
            **self.contacts, "email": email, "car_model": "ВАЗ-2107", "service": self.service.pk,
        })
        self.assertRedirects(response, reverse("accounts:verify"))
        booking = Booking.objects.get()
        self.assertEqual(booking.assigned_manager, self.manager)
        self.assertIsNone(booking.owner)
        self.assertFalse(booking.email_verified)
        self.assertEqual(booking.status_events.get().changed_at, booking.created_at)
        self.assertEqual(len(mail.outbox), before + 1)
        self.assertFalse(BookingNotification.objects.exists())

        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("accounts:verify"), {"code": self.last_code(email)})
        self.assertRedirects(response, reverse("garage:submitted"))
        self.assertNotIn("email_otp_user_id", self.client.session)
        booking.refresh_from_db()
        self.assertTrue(booking.email_verified)
        self.assertIsNone(booking.owner)
        self.assertEqual(BookingNotification.objects.get().status, BookingNotification.Status.SENT)
        self.assertEqual(len(mail.outbox), before + 2)

        owner = self.register(self.client, "CLIENT@example.test")
        booking.refresh_from_db()
        self.assertEqual(booking.owner, owner)

        files = TemporaryDirectory()
        self.addCleanup(files.cleanup)
        self.enterContext(override_settings(PRIVATE_MEDIA_ROOT=files.name))
        image = io.BytesIO()
        Image.new("RGB", (2, 2), "gray").save(image, format="PNG")
        change_url = reverse("admin:garage_booking_change", args=[booking.pk])
        formset_fields = self.admin_inline_fields(staff, change_url)
        with self.captureOnCommitCallbacks(execute=True):
            response = staff.post(change_url, {
                **formset_fields,
                "status": Booking.Status.IN_PROGRESS,
                "assigned_manager": self.other_manager.pk,
                "agreed_price": "3400.00",
                "estimated_ready_date": "2026-12-09",
                "new_note": "Начали диагностику.",
                "new_image": SimpleUploadedFile("work.png", image.getvalue(), content_type="image/png"),
                "_save": "Сохранить",
            })
        self.assertEqual(response.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.status, Booking.Status.IN_PROGRESS)
        self.assertEqual(booking.assigned_manager, self.manager)
        self.assertEqual(booking.agreed_price, Decimal("3400.00"))
        self.assertEqual(booking.status_events.count(), 2)
        self.assertEqual(booking.notifications.count(), 2)
        self.assertEqual(mail.outbox[-1].to, [email])
        self.assertIn("Начали диагностику.", mail.outbox[-1].body)

        update = booking.updates.get(note="Начали диагностику.")
        self.assertEqual(update.author, self.manager)
        booking_url = reverse("garage:booking_detail", args=[booking.pk])
        photo_url = reverse("garage:update_photo", args=[booking.pk, update.pk])
        self.assertContains(self.client.get(booking_url), "Начали диагностику.")
        photo = self.client.get(photo_url)
        self.assertEqual(photo.status_code, 200)
        self.assertEqual(photo["Cache-Control"], "private, no-store")
        self.assertEqual(b"".join(photo.streaming_content), image.getvalue())

        outsider = Client()
        self.register(outsider, "outsider@example.test")
        self.assertEqual(outsider.get(booking_url).status_code, 404)
        self.assertEqual(outsider.get(photo_url).status_code, 404)
        colleague = Client()
        self.sign_in(colleague, self.other_manager)
        self.assertEqual(colleague.get(photo_url).status_code, 404)
        self.assertNotEqual(colleague.get(change_url).status_code, 200)

        admin = Client()
        head = User.objects.create_superuser("head@example.test", self.password)
        self.sign_in(admin, head)
        status_changed_at = booking.status_events.last().changed_at
        formset_fields = self.admin_inline_fields(admin, change_url)
        with self.captureOnCommitCallbacks(execute=True):
            response = admin.post(change_url, {
                **formset_fields,
                "status": booking.status,
                "agreed_price": "3400.00",
                "estimated_ready_date": "2026-12-09",
                "assigned_manager": self.other_manager.pk,
                "_save": "Сохранить",
            })
        self.assertEqual(response.status_code, 302)
        booking.refresh_from_db()
        self.assertEqual(booking.assigned_manager, self.other_manager)
        self.assertEqual(booking.status_events.count(), 2)
        self.assertEqual(booking.status_events.last().changed_at, status_changed_at)
        self.assertEqual(booking.notifications.count(), 2)
        self.assertEqual(AssignmentCursor.objects.get(pk=1).last_manager_id, self.manager.pk)
        self.assertTrue(LogEntry.objects.get(user=head, object_id=str(booking.pk)).is_change())
        self.assertNotEqual(staff.get(change_url).status_code, 200)
        self.assertEqual(staff.get(photo_url).status_code, 404)
        self.assertEqual(colleague.get(change_url).status_code, 200)
        self.assertEqual(colleague.head(photo_url).status_code, 200)

    def test_guest_checkout_is_idempotent_and_preserves_prices(self):
        for user in (self.manager, self.other_manager):
            self.sign_in(Client(), user)
        self.client.post(reverse("garage:booking_create"), {
            **self.contacts, "email": "unconfirmed@example.test", "car_model": "ВАЗ-2105", "service": self.service.pk,
        })
        self.assertEqual(Booking.objects.get().assigned_manager, self.manager)

        for kind, position in (("car", self.car), ("product", self.product)):
            response = self.client.post(reverse("garage:cart_add"), {"kind": kind, "object_id": position.pk})
            self.assertRedirects(response, reverse("garage:cart"))
        self.client.post(reverse("garage:cart_update"), {"kind": "product", "object_id": self.product.pk, "quantity": 3})

        checkout_url = reverse("garage:checkout")
        checkout = self.client.get(checkout_url)
        self.assertEqual(checkout.context["cart_total"], Decimal("91500.00"))
        email = "buyer@example.test"
        payload = {
            **self.contacts, "email": email, "checkout_token": checkout.context["form"]["checkout_token"].value(),
        }
        response = self.client.post(checkout_url, payload)
        self.assertRedirects(response, reverse("accounts:verify"))
        order = Order.objects.get()
        self.assertEqual(order.assigned_manager, self.other_manager)
        self.assertEqual(order.items.get(car=self.car).quantity, 1)
        self.assertEqual(order.items.get(product=self.product).quantity, 3)

        self.client.post(checkout_url, payload)
        self.assertEqual(Order.objects.count(), 1)
        self.assertEqual(AssignmentCursor.objects.get(pk=1).last_manager_id, self.other_manager.pk)
        self.client.post(reverse("accounts:verify"), {"code": self.last_code(email)})
        owner = self.register(self.client, email)
        order.refresh_from_db()
        self.assertEqual(order.owner, owner)
        self.product.price = 650
        self.product.save(update_fields=["price"])
        self.assertEqual(order.items.get(product=self.product).unit_price, Decimal("500.00"))
        detail_url = reverse("garage:order_detail", args=[order.pk])
        response = self.client.get(detail_url)
        self.assertEqual(response.context["order_total"], Decimal("91500.00"))

        outsider = Client()
        self.register(outsider, "unconfirmed@example.test")
        self.assertEqual(outsider.get(detail_url).status_code, 404)
        self.assertIsNone(Booking.objects.get().owner)

    def test_cart_post_requires_csrf(self):
        browser = Client(enforce_csrf_checks=True)
        url = reverse("garage:cart_add")
        data = {"kind": "product", "object_id": self.product.pk}
        self.assertEqual(browser.post(url, data).status_code, 403)
        browser.get(reverse("catalog:product_detail", args=[self.product.pk]))
        token = browser.cookies["csrftoken"].value
        self.assertRedirects(browser.post(url, data, HTTP_X_CSRFTOKEN=token), reverse("garage:cart"))
