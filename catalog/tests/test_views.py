from datetime import timedelta

from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from catalog.models import Article, Car, Product, Service, WorkExample


class PublicCatalogTests(TestCase):
    def test_hidden_positions_are_missing_from_lists_and_details(self):
        car = Car.objects.create(title="Машина", price=100, year=1985, mileage=80000, is_available=False)
        service = Service.objects.create(title="Услуга", price=100, is_active=False)
        product = Product.objects.create(
            title="Товар", price=100, category=Product.Category.ACCESSORY, is_active=False,
        )
        for name, key, obj in [("car", "cars", car), ("service", "services", service), ("product", "products", product)]:
            with self.subTest(section=name):
                page = self.client.get(reverse(f"catalog:{name}_list"))
                self.assertFalse(page.context[key].exists())
                self.assertEqual(self.client.get(reverse(f"catalog:{name}_detail", args=[obj.pk])).status_code, 404)

    def test_news_only_shows_published_articles_up_to_now(self):
        published = Article.objects.create(title="Сегодня", text="Новость", is_published=True)
        future = Article.objects.create(
            title="Завтра", text="Будущий выпуск", is_published=True,
            published_at=timezone.now() + timedelta(days=1),
        )
        draft = Article.objects.create(title="Черновик", text="Работа в процессе")

        page = self.client.get(reverse("catalog:article_list"))
        self.assertEqual(list(page.context["articles"]), [published])
        for article in (future, draft):
            self.assertEqual(self.client.get(reverse("catalog:article_detail", args=[article.pk])).status_code, 404)

    def test_home_uses_published_works_and_shop_filters_known_categories(self):
        work = WorkExample.objects.create(title="Демонстрационная работа", car_model="ВАЗ 2101")
        WorkExample.objects.create(title="Черновик", car_model="ВАЗ 2105", is_published=False)
        page = self.client.get(reverse("catalog:home"))
        self.assertEqual(list(page.context["works"]), [work])

        accessory = Product.objects.create(title="Значок", category=Product.Category.ACCESSORY, price=50)
        merch = Product.objects.create(title="Футболка", category=Product.Category.MERCH, price=80)
        filtered = self.client.get(reverse("catalog:product_list"), {"category": Product.Category.MERCH})
        unfiltered = self.client.get(reverse("catalog:product_list"), {"category": "unknown"})
        self.assertEqual(list(filtered.context["products"]), [merch])
        self.assertCountEqual(unfiltered.context["products"], [accessory, merch])
