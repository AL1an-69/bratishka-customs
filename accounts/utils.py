from functools import wraps

from django.utils.http import url_has_allowed_host_and_scheme


MANAGERS_GROUP = "Менеджеры"


def normalize_email(value):
    return (value or "").strip().lower()


def has_verified_session(request):
    user = request.user
    return (
        user.is_authenticated
        and user.is_active
        and user.email_verified
        and request.session.get("email_otp_user_id") == user.pk
    )


def verified_login_required(view):
    @wraps(view)
    def wrapped_view(request, *args, **kwargs):
        if not has_verified_session(request):
            from django.contrib.auth.views import redirect_to_login

            return redirect_to_login(request.get_full_path())
        return view(request, *args, **kwargs)

    return wrapped_view


def safe_next(value):
    if value and value.startswith("/") and url_has_allowed_host_and_scheme(value, allowed_hosts=set()):
        return value
    return ""
