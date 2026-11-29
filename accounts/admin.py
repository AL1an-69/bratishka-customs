from django.contrib import admin
from django.contrib.auth.admin import GroupAdmin, UserAdmin
from django.contrib.auth.forms import AdminUserCreationForm, UserChangeForm
from django.contrib.auth.models import Group
from django.core.exceptions import ValidationError
from django.utils.translation import gettext_lazy as _

from .models import User
from .utils import normalize_email


class SuperuserOnlyAdmin:
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


class StaffCreationForm(AdminUserCreationForm):
    class Meta:
        model = User
        fields = ("email",)

    def clean_email(self):
        email = normalize_email(self.cleaned_data["email"])
        if User.objects.filter(email=email).exists():
            raise ValidationError("Аккаунт с таким email уже существует.")
        return email


class StaffChangeForm(UserChangeForm):
    class Meta:
        model = User
        fields = "__all__"

    def clean_email(self):
        return normalize_email(self.cleaned_data["email"])

    def save(self, commit=True):
        if "email" in self.changed_data and self.instance.email != self.initial["email"]:
            self.instance.email_verified = False
        return super().save(commit=commit)


@admin.register(User)
class StaffAdmin(SuperuserOnlyAdmin, UserAdmin):
    add_form = StaffCreationForm
    form = StaffChangeForm
    list_display = ("email", "first_name", "is_staff", "is_active", "email_verified")
    list_filter = ("is_staff", "is_superuser", "is_active", "email_verified", "groups")
    search_fields = ("email", "first_name", "last_name")
    ordering = ("email",)
    readonly_fields = ("email_verified", "last_login", "date_joined")
    fieldsets = (
        (None, {"fields": ("email", "password", "email_verified")}),
        (_("Personal info"), {"fields": ("first_name", "last_name")}),
        (_("Permissions"), {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        (_("Important dates"), {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "password1", "password2", "usable_password")}),
    )


admin.site.unregister(Group)


@admin.register(Group)
class StaffGroupAdmin(SuperuserOnlyAdmin, GroupAdmin):
    pass
