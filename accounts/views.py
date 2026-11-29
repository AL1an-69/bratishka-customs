from django.contrib import messages
from django.contrib.auth import authenticate, login as auth_login, logout as auth_logout
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import transaction
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.crypto import salted_hmac
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .codes import ChallengeError, clear_pending, consume_challenge, issue_challenge, pending_challenge, resend_available_at
from .forms import LoginForm, RegisterForm, VerifyForm
from .models import EmailChallenge, User
from .utils import has_verified_session, safe_next


PASSWORD_ATTEMPT_LIMIT = 10
PASSWORD_WINDOW_SECONDS = 15 * 60


def _issue_account_code(request, user, purpose, next_url=""):
    request.session["email_login_next"] = next_url
    try:
        issue_challenge(request, email=user.email, purpose=purpose, user=user)
    except ChallengeError as error:
        messages.error(request, error.messages[0])
    return redirect("accounts:verify")


@sensitive_post_parameters("password1", "password2")
@never_cache
@require_http_methods(["GET", "POST"])
def register(request):
    if has_verified_session(request):
        return redirect("garage:dashboard")
    form = RegisterForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        password = form.cleaned_data["password1"]
        with transaction.atomic():
            if User.objects.filter(email=email).exists():
                messages.info(request, "Для продолжения войдите по email и паролю.")
                return redirect("accounts:login")
            user = User.objects.create_user(email=email, password=password)
        return _issue_account_code(request, user, EmailChallenge.Purpose.REGISTER)
    return render(request, "accounts/register.html", {"form": form})


def _password_attempt_key(email, request):
    identifier = f"{email}|{request.META.get('REMOTE_ADDR', '')}"
    return "password-attempts:" + salted_hmac("bratishka-password-attempt", identifier).hexdigest()


def _reserve_password_attempt(key):
    while True:
        if cache.add(key, 1, PASSWORD_WINDOW_SECONDS):
            return True
        try:
            return cache.incr(key) <= PASSWORD_ATTEMPT_LIMIT
        except ValueError:
            # Ключ мог истечь между add и incr.
            continue


@sensitive_post_parameters("password")
@never_cache
@require_http_methods(["GET", "POST"])
def login(request):
    next_url = safe_next(request.POST.get("next") or request.GET.get("next"))
    if has_verified_session(request):
        return redirect(next_url or "garage:dashboard")
    form = LoginForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        email = form.cleaned_data["email"]
        attempt_key = _password_attempt_key(email, request)
        if not _reserve_password_attempt(attempt_key):
            form.add_error(None, "Слишком много попыток входа. Попробуйте позже.")
        else:
            user = authenticate(request, email=email, password=form.cleaned_data["password"])
            if user:
                cache.delete(attempt_key)
                return _issue_account_code(request, user, EmailChallenge.Purpose.LOGIN, next_url)
            form.add_error(None, "Неверный email или пароль.")
    return render(request, "accounts/login.html", {"form": form, "next": next_url})


def _verify_action(pending, code):
    from garage.ownership import attach_verified_records, confirm_guest_record

    with transaction.atomic():
        challenge, error = consume_challenge(pending, code)
        if error:
            return None, error
        if challenge.purpose in (EmailChallenge.Purpose.BOOKING, EmailChallenge.Purpose.ORDER):
            confirm_guest_record(purpose=challenge.purpose, target_id=challenge.target_id, email=challenge.email)
        else:
            user = challenge.user
            if not user or not user.is_active or user.email != challenge.email:
                raise ValidationError("Не удалось подтвердить аккаунт. Повторите вход.")
            if not user.email_verified:
                user.email_verified = True
                user.save(update_fields=["email_verified"])
            attach_verified_records(user)
    return challenge, ""


@sensitive_post_parameters("code")
@never_cache
@require_http_methods(["GET", "POST"])
def verify(request):
    pending = pending_challenge(request)
    if not pending:
        return redirect("accounts:login")
    form = VerifyForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid():
        try:
            challenge, error = _verify_action(pending, form.cleaned_data["code"])
        except ValidationError as exc:
            challenge, error = None, exc.messages[0]
        if error:
            form.add_error("code", error)
        else:
            clear_pending(request)
            next_url = request.session.pop("email_login_next", "")
            if challenge.purpose in (EmailChallenge.Purpose.BOOKING, EmailChallenge.Purpose.ORDER):
                return redirect("garage:submitted")
            auth_login(request, challenge.user)
            request.session["email_otp_user_id"] = challenge.user_id
            return redirect(next_url or "garage:dashboard")

    local, domain = pending["email"].rsplit("@", 1)
    now = timezone.now()
    available_at = resend_available_at(pending, now)
    return render(
        request,
        "accounts/verify.html",
        {
            "form": form,
            "masked_email": f"{local[:1]}***@{domain}",
            "resend_available_at": available_at,
            "can_resend": available_at <= now,
        },
    )


@never_cache
@require_POST
def resend_code(request):
    pending = pending_challenge(request)
    if not pending:
        return redirect("accounts:login")
    user = None
    if pending["user_id"] is not None:
        user = User.objects.filter(pk=pending["user_id"], email=pending["email"], is_active=True).first()
        if user is None:
            clear_pending(request)
            messages.error(request, "Не удалось подтвердить аккаунт. Повторите вход.")
            return redirect("accounts:login")
    try:
        issue_challenge(
            request, email=pending["email"], purpose=pending["purpose"], user=user, target_id=pending["target_id"]
        )
    except ChallengeError as error:
        messages.error(request, error.messages[0])
    else:
        messages.success(request, "Отправили новый код.")
    return redirect("accounts:verify")


@require_POST
def logout(request):
    auth_logout(request)
    return redirect("catalog:home")
