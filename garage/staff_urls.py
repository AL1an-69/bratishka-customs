from django.urls import path

from . import staff_views

app_name = 'staff'

urlpatterns = [
    path('statistics/', staff_views.statistics, name='statistics'),
    path('requests/<int:pk>/timing/', staff_views.booking_timing, name='booking_timing'),
]
