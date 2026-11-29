import logging
import secrets
from datetime import timedelta
from smtplib import SMTPException

from django.conf import settings
from django.contrib.auth.hashers import check_password, make_password
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone

from .models import EmailChallenge
from .utils import normalize_email


logger = logging.getLogger(__name__)
SESSION_KEY = "email_challenge"
CODE_LIFETIME = timedelta(minutes=10)
RESEND_PAUSE = timedelta(seconds=60)
EMAIL_LIMIT_WINDOW = timedelta(hours=1)
EMAIL_SEND_LIMIT = 10
ATTEMPT_LIMIT = 5


class ChallengeError(ValidationError):
    pass


def pending_challenge(request):
    return request.session.get(SESSION_KEY)


def clear_pending(request):
    request.session.pop(SESSION_KEY, None)


def _target_rows(pending):
    return EmailChallenge.objects.filter(
        email=pending["email"],
        purpose=pending["purpose"],
        user_id=pending["user_id"],
        target_id=pending["target_id"],
    )


def resend_available_at(pending, now=None):
    now = now or timezone.now()
    recent_target = _target_rows(pending).filter(consumed_at__isnull=True).order_by("-created_at").first()
    recent_email = list(
        EmailChallenge.objects.filter(email=pending["email"], created_at__gt=now - EMAIL_LIMIT_WINDOW)
        .order_by("-created_at", "-pk")
        .values_list("created_at", flat=True)[:EMAIL_SEND_LIMIT]
    )
    available_at = now
    if recent_target:
        available_at = max(available_at, recent_target.created_at + RESEND_PAUSE)
    if len(recent_email) == EMAIL_SEND_LIMIT:
        available_at = max(available_at, recent_email[-1] + EMAIL_LIMIT_WINDOW)
    return available_at


def issue_challenge(request, *, email, purpose, user=None, target_id=None, reuse_existing=False):
    email = normalize_email(email)
    user_id = user.pk if user is not None else None
    account_code = purpose in (EmailChallenge.Purpose.REGISTER, EmailChallenge.Purpose.LOGIN)
    guest_code = purpose in (EmailChallenge.Purpose.BOOKING, EmailChallenge.Purpose.ORDER)
    if account_code and (user_id is None or target_id is not None or email != user.email):
        raise ChallengeError("Не удалось определить аккаунт.")
    if guest_code and (user_id is not None or not target_id):
        raise ChallengeError("Не удалось определить обращение.")
    if not (account_code or guest_code):
        raise ChallengeError("Неизвестное действие.")

    pending = {"email": email, "purpose": purpose, "user_id": user_id, "target_id": target_id, "id": None}
    previous = pending_challenge(request)
    if previous and all(previous[key] == pending[key] for key in ("email", "purpose", "user_id", "target_id")):
        pending["id"] = previous["id"]
    request.session[SESSION_KEY] = pending

    code = f"{secrets.randbelow(1_000_000):06d}"
    code_hash = make_password(code)
    with transaction.atomic():
        now = timezone.now()
        if reuse_existing and purpose == EmailChallenge.Purpose.ORDER:
            existing = (
                _target_rows(pending)
                .filter(consumed_at__isnull=True, expires_at__gt=now)
                .order_by("-created_at", "-pk")
                .first()
            )
            if existing:
                request.session[SESSION_KEY] = {**pending, "id": existing.pk}
                return existing
        if resend_available_at(pending, now) > now:
            raise ChallengeError("Пока рано отправлять новый код. Время следующей отправки указано ниже.")
        _target_rows(pending).filter(consumed_at__isnull=True).update(consumed_at=now)
        challenge = EmailChallenge.objects.create(
            email=email,
            purpose=purpose,
            user_id=user_id,
            target_id=target_id,
            code_hash=code_hash,
            expires_at=now + CODE_LIFETIME,
        )
    request.session[SESSION_KEY] = {**pending, "id": challenge.pk}

    try:
        sent = send_mail(
            "Код подтверждения Bratishka Customs",
            f"Код подтверждения: {code}\nКод действует 10 минут.",
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
    except (SMTPException, OSError, ValueError):
        logger.exception("Ошибка отправки кода подтверждения.")
        sent = 0
    if sent != 1:
        raise ChallengeError("Не удалось отправить письмо с кодом. Попробуйте отправить код повторно.")
    return challenge


def consume_challenge(pending, code):
    """Вызывается внутри transaction.atomic вместе с подтверждаемым действием."""
    challenge = _target_rows(pending).select_related("user").filter(pk=pending["id"]).first()
    if not challenge or challenge.consumed_at:
        return None, "Запросите новый код."
    now = timezone.now()
    if challenge.expires_at <= now:
        return None, "Срок действия кода истек. Запросите новый код."
    if challenge.attempts >= ATTEMPT_LIMIT:
        return None, "Слишком много неверных попыток. Запросите новый код."
    if len(code) != 6 or not code.isascii() or not code.isdecimal() or not check_password(code, challenge.code_hash):
        challenge.attempts += 1
        challenge.save(update_fields=["attempts"])
        return None, "Неверный код."
    challenge.consumed_at = now
    challenge.save(update_fields=["consumed_at"])
    return challenge, ""
