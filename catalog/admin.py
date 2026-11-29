from django.contrib import admin

from .models import Article, Car, Product, Service, WorkExample


class CatalogAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(Service)
class ServiceAdmin(CatalogAdmin):
    list_display = ('title', 'price', 'is_active')
    list_filter = ('is_active',)
    search_fields = ('title', 'description')


@admin.register(Car)
class CarAdmin(CatalogAdmin):
    list_display = ('title', 'year', 'mileage', 'price', 'is_available')
    list_filter = ('is_available', 'year')
    search_fields = ('title', 'description')


@admin.register(Product)
class ProductAdmin(CatalogAdmin):
    list_display = ('title', 'category', 'price', 'is_active')
    list_filter = ('category', 'is_active')
    search_fields = ('title', 'description')


@admin.register(Article)
class ArticleAdmin(CatalogAdmin):
    list_display = ('title', 'published_at', 'is_published')
    list_filter = ('is_published', 'published_at')
    search_fields = ('title', 'text')


@admin.register(WorkExample)
class WorkExampleAdmin(CatalogAdmin):
    list_display = ('title', 'car_model', 'is_published')
    list_filter = ('is_published',)
    search_fields = ('title', 'car_model', 'description')
