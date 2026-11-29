from django.contrib.auth import get_user_model

from accounts.utils import MANAGERS_GROUP


def is_main_admin(user):
    return user.is_active and user.is_staff and user.is_superuser and user.email_verified


def is_manager(user):
    return (
        user.is_active and user.is_staff and not user.is_superuser and user.email_verified
        and user.groups.filter(name=MANAGERS_GROUP).exists()
    )


def managers():
    return get_user_model().objects.filter(
        is_staff=True, is_superuser=False, groups__name=MANAGERS_GROUP,
    ).order_by('pk')


def eligible_managers():
    permissions = ('garage.view_booking', 'garage.change_booking', 'garage.view_order', 'garage.change_order')
    return [
        user for user in managers().filter(is_active=True, email_verified=True)
        if user.has_perms(permissions)
    ]


def can_view_booking_work(user, booking):
    return is_main_admin(user) or (
        is_manager(user) and booking.assigned_manager_id == user.pk
        and user.has_perms(('garage.view_booking', 'garage.view_bookingupdate'))
    )
