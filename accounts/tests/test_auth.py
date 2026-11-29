import re
from datetime import timedelta
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth import SESSION_KEY
from django.contrib.auth.models import Group, Permission
from django.core import mail
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from accounts.models import EmailChallenge, User


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"],
)
class AccountTests(TestCase):
    email = "student@example.com"
    password = "local-demo-password-N23"

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.login_url = reverse("accounts:login")
        self.register_url = reverse("accounts:register")
        self.verify_url = reverse("accounts:verify")
        self.resend_url = reverse("accounts:resend_code")

    def register(self, **extra_fields):
        data = {"email": self.email, "password1": self.password, "password2": self.password}
        return self.client.post(self.register_url, {**data, **extra_fields})

    def enter_password(self, **extra_fields):
        data = {"email": self.email, "password": self.password}
        return self.client.post(self.login_url, {**data, **extra_fields})

    def latest_code(self):
        return re.search(r"\b[0-9]{6}\b", mail.outbox[-1].body).group()

    def test_registration_verifies_email_and_ignores_extra_permissions(self):
        response = self.register(email="Student@EXAMPLE.COM", is_staff="on", is_superuser="on", groups=[1])
        self.assertRedirects(response, self.verify_url, fetch_redirect_response=False)
        user = User.objects.get(email=self.email)
        challenge = EmailChallenge.objects.get()
        code = self.latest_code()
        self.assertFalse(user.email_verified)
        self.assertFalse(user.is_staff)
        self.assertFalse(user.is_superuser)
        self.assertFalse(user.groups.exists())
        self.assertTrue(user.check_password(self.password))
        self.assertNotEqual(challenge.code_hash, code)
        self.assertNotIn(SESSION_KEY, self.client.session)
        self.assertNotIn(self.password, str(dict(self.client.session)))

        first_session_key = self.client.session.session_key
        response = self.client.post(self.verify_url, {"code": code})
        self.assertRedirects(response, reverse("garage:dashboard"), fetch_redirect_response=False)
        user.refresh_from_db()
        challenge.refresh_from_db()
        self.assertTrue(user.email_verified)
        self.assertIsNotNone(challenge.consumed_at)
        self.assertEqual(self.client.session["email_otp_user_id"], user.pk)
        self.assertNotEqual(self.client.session.session_key, first_session_key)

    def test_existing_registration_keeps_password(self):
        user = User.objects.create_user(self.email, self.password)
        response = self.register(
            email="STUDENT@example.com", password1="Another-strong-password-23", password2="Another-strong-password-23"
        )
        self.assertRedirects(response, self.login_url, fetch_redirect_response=False)
        user.refresh_from_db()
        self.assertEqual(User.objects.count(), 1)
        self.assertTrue(user.check_password(self.password))
        self.assertEqual(len(mail.outbox), 0)

    def test_login_requires_password_and_code_for_the_current_session(self):
        user = User.objects.create_user(self.email, self.password, email_verified=True)
        self.enter_password(password="wrong")
        self.assertEqual(len(mail.outbox), 0)
        response = self.enter_password(next="https://example.net")
        self.assertRedirects(response, self.verify_url, fetch_redirect_response=False)
        dashboard = reverse("garage:dashboard")
        self.assertRedirects(
            self.client.get(dashboard), f"{self.login_url}?next={dashboard}", fetch_redirect_response=False
        )

        code = self.latest_code()
        another_browser = Client()
        self.assertRedirects(
            another_browser.post(self.verify_url, {"code": code}), self.login_url, fetch_redirect_response=False
        )
        response = self.client.post(self.verify_url, {"code": code})
        self.assertRedirects(response, dashboard, fetch_redirect_response=False)
        self.assertEqual(self.client.session["email_otp_user_id"], user.pk)

    def test_wrong_attempt_limit_and_expired_codes(self):
        self.register()
        code = self.latest_code()
        wrong_code = "000000" if code != "000000" else "000001"
        challenge = EmailChallenge.objects.get()
        for _ in range(5):
            response = self.client.post(self.verify_url, {"code": wrong_code})
            self.assertIn("Неверный код.", response.context["form"].errors["code"])
        blocked_response = self.client.post(self.verify_url, {"code": code})
        self.assertIn("Слишком много неверных попыток.", str(blocked_response.context["form"].errors["code"]))
        challenge.refresh_from_db()
        self.assertEqual(challenge.attempts, 5)
        self.assertIsNone(challenge.consumed_at)

        EmailChallenge.objects.filter(pk=challenge.pk).update(expires_at=timezone.now() - timedelta(seconds=1))
        expired_response = self.client.post(self.verify_url, {"code": code})
        self.assertIn("Срок действия кода истек.", str(expired_response.context["form"].errors["code"]))

    def test_resend_protects_cooldown_and_replaces_old_code(self):
        self.register()
        challenge = EmailChallenge.objects.get()
        self.assertEqual(self.client.get(self.resend_url).status_code, 405)
        self.client.post(self.resend_url)
        self.assertEqual(len(mail.outbox), 1)

        EmailChallenge.objects.filter(pk=challenge.pk).update(created_at=timezone.now() - timedelta(seconds=61))
        self.client.post(self.resend_url)
        challenge.refresh_from_db()
        self.assertIsNotNone(challenge.consumed_at)
        self.assertEqual(EmailChallenge.objects.count(), 2)
        self.assertEqual(len(mail.outbox), 2)
        response = self.client.post(self.verify_url, {"code": self.latest_code()})
        self.assertRedirects(response, reverse("garage:dashboard"), fetch_redirect_response=False)
        self.assertRedirects(
            self.client.post(self.verify_url, {"code": self.latest_code()}), self.login_url, fetch_redirect_response=False
        )

    def test_email_send_limit_includes_other_purposes(self):
        EmailChallenge.objects.bulk_create(
            [
                EmailChallenge(
                    email=self.email,
                    purpose=EmailChallenge.Purpose.ORDER,
                    target_id=target_id,
                    code_hash="unused",
                    expires_at=timezone.now() + timedelta(minutes=10),
                )
                for target_id in range(1, 11)
            ]
        )
        self.register(email="Student@EXAMPLE.COM")
        pending = self.client.session["email_challenge"]
        self.assertIsNone(pending["id"])
        self.assertEqual(len(mail.outbox), 0)
        self.assertEqual(EmailChallenge.objects.count(), 10)
        response = self.client.get(self.verify_url)
        self.assertFalse(response.context["can_resend"])

    def test_password_attempt_limit_persists_in_a_new_browser(self):
        User.objects.create_user(self.email, self.password)
        for _ in range(10):
            self.enter_password(password="wrong")
        another_browser = Client()
        data = {"email": "Student@Example.com", "password": self.password}
        response = another_browser.post(self.login_url, data)
        self.assertIn("Слишком много попыток входа.", str(response.context["form"].non_field_errors()))
        self.assertEqual(len(mail.outbox), 0)

    @patch("accounts.codes.logger")
    @patch("accounts.codes.send_mail", side_effect=SMTPException("SMTP unavailable"))
    def test_failed_email_has_pending_confirmation(self, send_mail, logger):
        self.assertRedirects(self.register(), self.verify_url, fetch_redirect_response=False)
        self.assertEqual(send_mail.call_count, 1)
        self.assertIsNotNone(self.client.session["email_challenge"]["id"])
        self.assertFalse(User.objects.get().email_verified)
        logger.exception.assert_called_once()

    def test_admin_accepts_only_a_complete_email_login(self):
        user = User.objects.create_superuser(self.email, self.password)
        admin_url = reverse("admin:index")
        admin_login = reverse("admin:login")
        response = self.client.post(admin_login, {"email": self.email, "password": self.password})
        self.assertRedirects(response, f"{self.login_url}?next=%2Fadmin%2F", fetch_redirect_response=False)
        self.assertEqual(len(mail.outbox), 0)
        self.assertNotIn(SESSION_KEY, self.client.session)

        self.enter_password(next=admin_url)
        self.assertEqual(self.client.get(admin_url).status_code, 302)
        self.assertRedirects(
            self.client.post(self.verify_url, {"code": self.latest_code()}), admin_url, fetch_redirect_response=False
        )
        self.assertEqual(self.client.get(admin_url).status_code, 200)

        user.is_active = False
        user.save(update_fields=["is_active"])
        self.assertEqual(self.client.get(admin_url).status_code, 302)

    def test_existing_django_session_without_email_marker_cannot_open_admin(self):
        user = User.objects.create_superuser(self.email, self.password, email_verified=True)
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse("admin:index")).status_code, 302)
        self.assertEqual(self.client.get(reverse("garage:dashboard")).status_code, 302)

    def test_only_superuser_can_manage_users_and_groups(self):
        manager = User.objects.create_user(self.email, self.password, is_staff=True, email_verified=True)
        group = Group.objects.create(name="Менеджеры")
        manager.groups.add(group)
        manager.user_permissions.add(
            *Permission.objects.filter(content_type__app_label="accounts", content_type__model="user"),
            *Permission.objects.filter(content_type__app_label="auth", content_type__model="group"),
        )
        self.enter_password()
        self.client.post(self.verify_url, {"code": self.latest_code()})
        for model_name, item in (("accounts_user", manager), ("auth_group", group)):
            with self.subTest(model=model_name):
                self.assertEqual(self.client.get(reverse(f"admin:{model_name}_changelist")).status_code, 403)
                self.assertEqual(self.client.post(reverse(f"admin:{model_name}_add"), {}).status_code, 403)
                self.assertEqual(
                    self.client.post(reverse(f"admin:{model_name}_change", args=[item.pk]), {}).status_code, 403
                )
