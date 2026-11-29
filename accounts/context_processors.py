from .utils import has_verified_session


def verified_session(request):
    return {"email_session_verified": has_verified_session(request)}
