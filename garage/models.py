from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from catalog.validators import validate_image

from .storage import PrivateMediaStorage


class Booking(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Новая'
        CONFIRMED = 'confirmed', 'Согласована'
        IN_PROGRESS = 'in_progress', 'В работе'
        WAITING_PARTS = 'waiting_parts', 'Ждём запчасти'
        READY = 'ready', 'Готова к выдаче'
        COMPLETED = 'completed', 'Завершена'
        CANCELLED = 'cancelled', 'Отменена'

    assigned_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='assigned_bookings', verbose_name='менеджер',
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, verbose_name='владелец',
    )
    email = models.EmailField('email')
    email_verified = models.BooleanField('email подтверждён', default=False)
    customer_name = models.CharField('имя', max_length=100)
    phone = models.CharField('телефон', max_length=30)
    car_model = models.CharField('модель автомобиля', max_length=100)
    service = models.ForeignKey('catalog.Service', on_delete=models.PROTECT, verbose_name='услуга')
    comment = models.TextField('комментарий клиента', blank=True, max_length=2000)
    status = models.CharField('статус', max_length=20, choices=Status.choices, default=Status.NEW)
    agreed_price = models.DecimalField(
        'согласованная стоимость', max_digits=10, decimal_places=2, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    estimated_ready_date = models.DateField('плановая дата выдачи', null=True, blank=True)
    created_at = models.DateTimeField('создана', auto_now_add=True)
    updated_at = models.DateTimeField('обновлена', auto_now=True)

    class Meta:
        verbose_name = 'заявка'
        verbose_name_plural = 'заявки'
        ordering = ['-created_at', '-pk']
        constraints = [
            models.CheckConstraint(condition=models.Q(agreed_price__gte=0), name='booking_price_nonnegative'),
        ]

    def __str__(self):
        return f'Заявка №{self.pk}'


class BookingUpdate(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.CASCADE, related_name='updates', verbose_name='заявка')
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, verbose_name='автор',
    )
    status = models.CharField('статус', max_length=20, choices=Booking.Status.choices)
    note = models.TextField('комментарий', blank=True, max_length=3000)
    image = models.ImageField(
        'фотография', upload_to='updates/', storage=PrivateMediaStorage(), blank=True, validators=[validate_image],
    )
    created_at = models.DateTimeField('создано', auto_now_add=True)

    class Meta:
        verbose_name = 'обновление заявки'
        verbose_name_plural = 'обновления заявки'
        ordering = ['created_at', 'pk']

    def __str__(self):
        return f'{self.booking} · {self.get_status_display()}'


class BookingStatusEvent(models.Model):
    booking = models.ForeignKey(
        Booking, on_delete=models.PROTECT, related_name='status_events', verbose_name='заявка',
    )
    status = models.CharField('статус', max_length=20, choices=Booking.Status.choices)
    changed_at = models.DateTimeField('начало статуса', default=timezone.now)
    author = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, verbose_name='автор',
    )

    class Meta:
        verbose_name = 'смена статуса заявки'
        verbose_name_plural = 'история статусов заявок'
        ordering = ['changed_at', 'pk']

    def __str__(self):
        return f'{self.booking} · {self.get_status_display()}'


class BookingNotification(models.Model):
    class Status(models.TextChoices):
        PENDING = 'pending', 'Ожидает отправки'
        SENDING = 'sending', 'Отправляется'
        SENT = 'sent', 'Отправлено'
        FAILED = 'failed', 'Ошибка отправки'

    booking = models.ForeignKey(
        Booking, on_delete=models.PROTECT, related_name='notifications', verbose_name='заявка',
    )
    event_key = models.CharField('событие', max_length=64)
    recipient = models.EmailField('адресат')
    subject = models.CharField('тема', max_length=255)
    body = models.TextField('содержание')
    status = models.CharField('статус', choices=Status.choices, max_length=10, default=Status.PENDING)
    attempts = models.PositiveIntegerField('попытки', default=0)
    last_error = models.TextField('последняя ошибка', blank=True)
    created_at = models.DateTimeField('создано', auto_now_add=True)
    sent_at = models.DateTimeField('отправлено', null=True, blank=True)

    class Meta:
        verbose_name = 'уведомление'
        verbose_name_plural = 'почтовый журнал'
        ordering = ['-created_at', '-pk']
        constraints = [
            models.UniqueConstraint(fields=['booking', 'event_key'], name='unique_booking_notification'),
        ]

    def __str__(self):
        return self.subject


class AssignmentCursor(models.Model):
    last_manager_id = models.PositiveBigIntegerField(default=0)


class Order(models.Model):
    class Status(models.TextChoices):
        NEW = 'new', 'Новый'
        CONFIRMED = 'confirmed', 'Подтверждён'
        PREPARING = 'preparing', 'Собирается'
        READY = 'ready', 'Готов'
        COMPLETED = 'completed', 'Завершён'
        CANCELLED = 'cancelled', 'Отменён'

    assigned_manager = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True,
        related_name='assigned_orders', verbose_name='менеджер',
    )
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, verbose_name='владелец',
    )
    email = models.EmailField('email')
    email_verified = models.BooleanField('email подтверждён', default=False)
    customer_name = models.CharField('имя', max_length=100)
    phone = models.CharField('телефон', max_length=30)
    comment = models.TextField('комментарий клиента', blank=True, max_length=2000)
    status = models.CharField('статус', max_length=20, choices=Status.choices, default=Status.NEW)
    checkout_token = models.CharField(max_length=64, unique=True, null=True, blank=True, editable=False)
    created_at = models.DateTimeField('создан', auto_now_add=True)
    updated_at = models.DateTimeField('обновлён', auto_now=True)

    class Meta:
        verbose_name = 'заказ'
        verbose_name_plural = 'заказы'
        ordering = ['-created_at', '-pk']

    def __str__(self):
        return f'Заказ №{self.pk}'


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name='заказ')
    car = models.ForeignKey('catalog.Car', on_delete=models.PROTECT, null=True, blank=True, verbose_name='автомобиль')
    product = models.ForeignKey('catalog.Product', on_delete=models.PROTECT, null=True, blank=True, verbose_name='товар')
    title = models.CharField('название', max_length=150)
    unit_price = models.DecimalField('цена за штуку', max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    quantity = models.PositiveIntegerField('количество')

    class Meta:
        verbose_name = 'позиция заказа'
        verbose_name_plural = 'позиции заказа'
        ordering = ['pk']
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(car__isnull=False, product__isnull=True, quantity=1)
                    | models.Q(car__isnull=True, product__isnull=False, quantity__gte=1, quantity__lte=99)
                ),
                name='order_item_valid_position',
            ),
            models.CheckConstraint(condition=models.Q(unit_price__gte=0), name='order_item_price_nonnegative'),
        ]

    @property
    def line_total(self):
        return self.unit_price * self.quantity

    def __str__(self):
        return self.title
