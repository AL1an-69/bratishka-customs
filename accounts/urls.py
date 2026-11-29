from django.urls import path

from . import views


app_name = "accounts"
urlpatterns = [
    path("register/", views.register, name="register"),
    path("login/", views.login, name="login"),
    path("verify/", views.verify, name="verify"),
    path("resend/", views.resend_code, name="resend_code"),
    path("logout/", views.logout, name="logout"),
]
