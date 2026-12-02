SHOWROOM_PHOTO_IDS = range(2001, 2007)


def showroom_photo(car_id):
    """Статичные фотографии автомобилей из фикстуры showroom_design."""
    if car_id in SHOWROOM_PHOTO_IDS:
        return f"media/showroom-car-{car_id - 2000}.png"
    return ""
