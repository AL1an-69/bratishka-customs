from smtplib import SMTPAuthenticationError, SMTPResponseException

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import get_connection, send_mail
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email


class Command(BaseCommand):
    help = "Проверяет подключение к SMTP и по запросу отправляет одно пробное письмо."

    def add_arguments(self, parser):
        parser.add_argument("--to", help="Адрес получателя пробного письма.")

    def handle(self, *args, **options):
        if settings.EMAIL_BACKEND != settings.SMTP_BACKEND:
            raise CommandError("Включите EMAIL_BACKEND=smtp перед проверкой.")

        recipient = options["to"]
        if recipient is not None:
            try:
                validate_email(recipient)
            except ValidationError:
                raise CommandError("После --to укажите один корректный адрес email.") from None

        try:
            with get_connection() as connection:
                if recipient is not None:
                    sent = send_mail(
                        "Проверка почты Bratishka Customs",
                        "Почта проекта отправляет письма через SMTP.",
                        settings.DEFAULT_FROM_EMAIL,
                        [recipient],
                        connection=connection,
                    )
                    if sent != 1:
                        raise CommandError("SMTP-сервер не принял пробное письмо.")
        except SMTPAuthenticationError as error:
            raise CommandError(
                f"SMTP отклонил авторизацию ({error.smtp_code}). Проверьте логин и пароль приложения."
            ) from None
        except SMTPResponseException as error:
            raise CommandError(f"SMTP-сервер вернул ошибку {error.smtp_code}.") from None
        except OSError:
            raise CommandError("Не удалось соединиться с SMTP. Проверьте сервер, порт и шифрование.") from None

        if recipient is not None:
            self.stdout.write(self.style.SUCCESS("SMTP-сервер принял пробное письмо. Проверьте ящик получателя."))
        else:
            self.stdout.write(self.style.SUCCESS("SMTP-подключение и авторизация прошли успешно."))
