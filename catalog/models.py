from django.core.validators import MinValueValidator
from django.db import models
from django.utils import timezone

from .validators import validate_image


class Service(models.Model):
    title = models.CharField('название', max_length=150)
    description = models.TextField('описание')
    price = models.DecimalField('цена от', max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    image = models.ImageField('фотография', upload_to='services/', blank=True, validators=[validate_image])
    is_active = models.BooleanField('показывать в каталоге', default=True)

    class Meta:
        verbose_name = 'услуга'
        verbose_name_plural = 'услуги'
        ordering = ['title', 'pk']
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=0), name='service_price_nonnegative')]

    def __str__(self):
        return self.title


class Car(models.Model):
    title = models.CharField('название', max_length=150)
    description = models.TextField('описание')
    price = models.DecimalField('цена', max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    year = models.PositiveSmallIntegerField('год выпуска')
    mileage = models.PositiveIntegerField('пробег, км')
    image = models.ImageField('фотография', upload_to='cars/', blank=True, validators=[validate_image])
    is_available = models.BooleanField('доступен для заказа', default=True)

    class Meta:
        verbose_name = 'автомобиль'
        verbose_name_plural = 'автомобили'
        ordering = ['title', 'pk']
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=0), name='car_price_nonnegative')]

    def __str__(self):
        return self.title


class Article(models.Model):
    title = models.CharField('заголовок', max_length=150)
    text = models.TextField('текст')
    image = models.ImageField('фотография', upload_to='articles/', blank=True, validators=[validate_image])
    published_at = models.DateTimeField('дата публикации', default=timezone.now)
    is_published = models.BooleanField('опубликована', default=False)

    class Meta:
        verbose_name = 'статья'
        verbose_name_plural = 'статьи'
        ordering = ['-published_at', '-pk']

    def __str__(self):
        return self.title


class Product(models.Model):
    class Category(models.TextChoices):
        ACCESSORY = 'accessory', 'Аксессуары'
        MERCH = 'merch', 'Мерч'

    title = models.CharField('название', max_length=150)
    description = models.TextField('описание')
    price = models.DecimalField('цена', max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])
    category = models.CharField('категория', max_length=10, choices=Category.choices)
    image = models.ImageField('фотография', upload_to='products/', blank=True, validators=[validate_image])
    is_active = models.BooleanField('показывать в каталоге', default=True)

    class Meta:
        verbose_name = 'товар'
        verbose_name_plural = 'товары'
        ordering = ['title', 'pk']
        constraints = [models.CheckConstraint(condition=models.Q(price__gte=0), name='product_price_nonnegative')]

    def __str__(self):
        return self.title


class WorkExample(models.Model):
    class Showcase(models.TextChoices):
        RED_HOT = 'red_hot', 'Red Hot Chili Жига'
        GLAM = 'glam', 'Гламурная копейка'
        SEVEN = 'seven', 'Гончая семёрка'

    title = models.CharField('название', max_length=150)
    car_model = models.CharField('модель автомобиля', max_length=100)
    description = models.TextField('описание')
    image = models.ImageField('фотография', upload_to='works/', blank=True, validators=[validate_image])
    showcase = models.CharField('медиа из демокаталога', max_length=10, choices=Showcase.choices, blank=True)
    is_published = models.BooleanField('опубликован', default=True)

    class Meta:
        verbose_name = 'пример работ'
        verbose_name_plural = 'примеры работ'
        ordering = ['-pk']

    def __str__(self):
        return self.title
