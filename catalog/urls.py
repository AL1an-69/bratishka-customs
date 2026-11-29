from django.urls import path

from . import views

app_name = "catalog"

urlpatterns = [
    path("", views.home, name="home"),
    path("cars/", views.car_list, name="car_list"),
    path("cars/<int:pk>/", views.car_detail, name="car_detail"),
    path("services/", views.service_list, name="service_list"),
    path("services/<int:pk>/", views.service_detail, name="service_detail"),
    path("news/", views.article_list, name="article_list"),
    path("news/<int:pk>/", views.article_detail, name="article_detail"),
    path("shop/", views.product_list, name="product_list"),
    path("shop/<int:pk>/", views.product_detail, name="product_detail"),
]
