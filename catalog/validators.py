from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def validate_image(upload):
    if upload.size > 5 * 1024 * 1024:
        raise ValidationError('Размер фотографии должен быть не больше 5 МБ.')

    try:
        upload.seek(0)
        with Image.open(upload) as image:
            if image.format not in {'JPEG', 'PNG', 'WEBP'}:
                raise ValidationError('Выберите фотографию JPEG, PNG или WebP.')
            image.verify()
    except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError):
        raise ValidationError('Файл не содержит корректную фотографию.') from None
    finally:
        upload.seek(0)
