from urllib.parse import urlencode

from django.contrib.admin import AdminSite
from django.contrib.admin.apps import AdminConfig
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters

from accounts.utils import has_verified_session, safe_next


class OTPAdminSite(AdminSite):
    site_header = "Bratishka Customs"
    site_title = "Bratishka Customs"
    index_title = "Управление сайтом"

    def has_permission(self, request):
        return super().has_permission(request) and has_verified_session(request)

    @method_decorator(sensitive_post_parameters())
    @method_decorator(never_cache)
    def login(self, request, extra_context=None):
        if self.has_permission(request):
            return redirect("admin:index")
        next_url = safe_next(request.GET.get("next")) or reverse("admin:index")
        return redirect(f"{reverse('accounts:login')}?{urlencode({'next': next_url})}")


class OTPAdminConfig(AdminConfig):
    default_site = "config.admin.OTPAdminSite"
