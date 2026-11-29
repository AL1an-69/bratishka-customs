import re

from django import forms
from django.core.exceptions import ValidationError

from accounts.utils import normalize_email
from catalog.models import Service

from .models import Booking, Order


class ContactForm(forms.ModelForm):
    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["email"].required = True
        if user is not None:
            self.fields.pop("email")
            self.initial.setdefault("customer_name", user.first_name)

    def clean_email(self):
        return normalize_email(self.cleaned_data["email"])

    def clean_phone(self):
        phone = self.cleaned_data["phone"].strip()
        if not re.fullmatch(r"\+?[0-9 ()-]+", phone):
            raise ValidationError("Используйте цифры, пробелы, скобки, дефисы и плюс в начале.")
        if not 10 <= sum(character.isdigit() for character in phone) <= 15:
            raise ValidationError("Введите от 10 до 15 цифр.")
        return phone


class BookingForm(ContactForm):
    class Meta:
        model = Booking
        fields = ["customer_name", "email", "phone", "car_model", "service", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 4})}
        labels = {
            "customer_name": "Имя",
            "email": "Email",
            "phone": "Телефон",
            "car_model": "Модель автомобиля",
            "service": "Услуга",
            "comment": "Комментарий",
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["service"].queryset = Service.objects.filter(is_active=True)


class CheckoutForm(ContactForm):
    checkout_token = forms.CharField(max_length=64, required=False, widget=forms.HiddenInput)

    class Meta:
        model = Order
        fields = ["customer_name", "email", "phone", "comment"]
        widgets = {"comment": forms.Textarea(attrs={"rows": 4})}
        labels = {
            "customer_name": "Имя",
            "email": "Email",
            "phone": "Телефон",
            "comment": "Комментарий",
        }


class CartPositionForm(forms.Form):
    kind = forms.ChoiceField(choices=[("car", "Автомобиль"), ("product", "Товар")])
    object_id = forms.IntegerField(min_value=1, max_value=2**63 - 1)


class CartQuantityForm(CartPositionForm):
    quantity = forms.IntegerField(min_value=1, max_value=99)

    def clean(self):
        data = super().clean()
        if data.get("kind") == "car" and data.get("quantity", 1) != 1:
            self.add_error("quantity", "Автомобиль можно заказать только в одном экземпляре.")
        return data
