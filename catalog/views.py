from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.http import require_safe

from garage.cart import position_key, read_quantities

from .models import Article, Car, Product, Service, WorkExample


@require_safe
def home(request):
    return render(request, "catalog/home.html", {
        "works": WorkExample.objects.filter(is_published=True),
        "services": Service.objects.filter(is_active=True),
    })


@require_safe
def car_list(request):
    cars = Car.objects.filter(is_available=True).order_by("pk")
    quantities = read_quantities(request.session)
    listings = []
    positions = ("50% 75%", "50% 60%", "50% 63%", "50% 63%", "50% 55%", "50% 57%")
    for car in cars:
        photo_index = car.pk - 2001
        preview = 0 <= photo_index < len(positions)
        lines = car.description.splitlines()
        listings.append({
            "car": car,
            "selected": position_key("car", car.pk) in quantities,
            "photo": f"media/showroom-car-{photo_index + 1}.png" if preview else "",
            "photo_position": positions[photo_index] if preview else "center",
            "color": lines[0] if preview and lines else "",
            "specs": lines[1:] if preview else [],
        })
    return render(request, "catalog/car_list.html", {
        "cars": cars,
        "listings": listings,
        "has_preview_cars": any(listing["photo"] for listing in listings),
    })


@require_safe
def car_detail(request, pk):
    car = get_object_or_404(Car, pk=pk, is_available=True)
    return render(request, "catalog/car_detail.html", {"car": car})


@require_safe
def service_list(request):
    return render(request, "catalog/service_list.html", {
        "services": Service.objects.filter(is_active=True),
        "accessory_products": Product.objects.filter(is_active=True, category=Product.Category.ACCESSORY),
    })


@require_safe
def service_detail(request, pk):
    service = get_object_or_404(Service, pk=pk, is_active=True)
    return render(request, "catalog/service_detail.html", {"service": service})


def published_articles():
    return Article.objects.filter(is_published=True, published_at__lte=timezone.now())


@require_safe
def article_list(request):
    return render(request, "catalog/article_list.html", {"articles": published_articles()})


@require_safe
def article_detail(request, pk):
    article = get_object_or_404(published_articles(), pk=pk)
    return render(request, "catalog/article_detail.html", {"article": article})


@require_safe
def product_list(request):
    products = Product.objects.filter(is_active=True)
    category = request.GET.get("category", "")
    if category in Product.Category.values:
        products = products.filter(category=category)
    else:
        category = ""
    return render(request, "catalog/product_list.html", {
        "products": products,
        "selected_category": category,
        "categories": Product.Category.choices,
    })


@require_safe
def product_detail(request, pk):
    product = get_object_or_404(Product, pk=pk, is_active=True)
    return render(request, "catalog/product_detail.html", {"product": product})
