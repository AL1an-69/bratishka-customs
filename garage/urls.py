from django.urls import path

from . import views

app_name = "garage"

urlpatterns = [
    path("requests/new/", views.booking_create, name="booking_create"),
    path("submitted/", views.submitted, name="submitted"),
    path("cart/", views.cart_view, name="cart"),
    path("cart/add/", views.cart_add, name="cart_add"),
    path("cart/update/", views.cart_update, name="cart_update"),
    path("cart/remove/", views.cart_remove, name="cart_remove"),
    path("checkout/", views.checkout, name="checkout"),
    path("account/", views.dashboard, name="dashboard"),
    path("account/requests/", views.booking_list, name="booking_list"),
    path("account/requests/<int:pk>/", views.booking_detail, name="booking_detail"),
    path("account/requests/<int:booking_pk>/updates/<int:pk>/photo/", views.update_photo, name="update_photo"),
    path("account/orders/", views.order_list, name="order_list"),
    path("account/orders/<int:pk>/", views.order_detail, name="order_detail"),
]
