from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand, CommandError

from accounts.utils import MANAGERS_GROUP


MANAGER_PERMISSIONS = (
    "view_booking",
    "change_booking",
    "view_bookingupdate",
    "add_bookingupdate",
    "view_order",
    "change_order",
    "view_orderitem",
)


class Command(BaseCommand):
    help = "Создает группу менеджеров с рабочими правами."

    def handle(self, *args, **options):
        permissions = list(
            Permission.objects.filter(content_type__app_label="garage", codename__in=MANAGER_PERMISSIONS)
        )
        if len(permissions) != len(MANAGER_PERMISSIONS):
            raise CommandError("Сначала выполните python manage.py migrate.")
        group, _created = Group.objects.get_or_create(name=MANAGERS_GROUP)
        group.permissions.set(permissions)
        self.stdout.write(self.style.SUCCESS(f"Права группы «{group.name}» настроены."))
