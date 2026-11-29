from io import BytesIO

from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from django.test import TestCase
from PIL import Image

from catalog.models import Service
from catalog.validators import validate_image


class CatalogModelTests(TestCase):
    def test_service_price_cannot_be_negative(self):
        service = Service(title='Осмотр', description='Проверка', price=-1)
        with self.assertRaises(ValidationError):
            service.full_clean()
        with self.assertRaises(IntegrityError), transaction.atomic():
            service.save()

    def test_image_uses_content_and_size(self):
        buffer = BytesIO()
        Image.new('RGB', (2, 2)).save(buffer, 'PNG')
        validate_image(SimpleUploadedFile('demo.png', buffer.getvalue()))
        for contents in [b'<svg/>', b'0' * (5 * 1024 * 1024 + 1)]:
            with self.assertRaises(ValidationError):
                validate_image(SimpleUploadedFile('demo.png', contents))
