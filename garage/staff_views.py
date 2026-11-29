from datetime import timedelta
from functools import wraps
from zoneinfo import ZoneInfo

from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from accounts.utils import has_verified_session

from .models import Booking, Order
from .permissions import is_main_admin, managers
from .statistics import format_duration, get_booking_status_times


def main_admin_required(view):
    @wraps(view)
    def checked(request, *args, **kwargs):
        if not has_verified_session(request) or not is_main_admin(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return checked


@main_admin_required
def statistics(request):
    now = timezone.now()
    since = now - timedelta(days=7)
    today = timezone.localdate(now, ZoneInfo('Europe/Moscow'))
    all_bookings = Booking.objects.all()
    all_orders = Order.objects.all()
    active_bookings = all_bookings.exclude(status__in=[Booking.Status.COMPLETED, Booking.Status.CANCELLED])
    active_orders = all_orders.exclude(status__in=[Order.Status.COMPLETED, Order.Status.CANCELLED])
    counts = dict(all_bookings.values_list('status').annotate(count=Count('pk')))
    booking_loads = dict(active_bookings.values_list('assigned_manager_id').annotate(count=Count('pk')))
    order_loads = dict(active_orders.values_list('assigned_manager_id').annotate(count=Count('pk')))

    selected_status = request.GET.get('status', '')
    table = all_bookings.select_related('assigned_manager')
    if selected_status in Booking.Status.values:
        table = table.filter(status=selected_status)
    else:
        selected_status = ''

    return render(request, 'staff/statistics.html', {
        'status_counts': [
            {'status': status, 'label': label, 'count': counts.get(status, 0)}
            for status, label in Booking.Status.choices
        ],
        'new_bookings_7d': all_bookings.filter(created_at__range=(since, now)).count(),
        'new_orders_7d': all_orders.filter(created_at__range=(since, now)).count(),
        'overdue_bookings_count': active_bookings.filter(estimated_ready_date__lt=today).count(),
        'manager_loads': [
            {'manager': manager, 'active_bookings': booking_loads.get(manager.pk, 0),
             'active_orders': order_loads.get(manager.pk, 0)}
            for manager in managers()
        ],
        'unassigned_bookings_count': booking_loads.get(None, 0),
        'unassigned_orders_count': order_loads.get(None, 0),
        'bookings': Paginator(table, 20).get_page(request.GET.get('page')),
        'selected_status': selected_status,
    })


@main_admin_required
def booking_timing(request, pk):
    booking = get_object_or_404(Booking, pk=pk)
    as_of = timezone.now()
    intervals, totals = get_booking_status_times(booking, as_of=as_of)
    for interval in intervals:
        interval['label'] = Booking.Status(interval['status']).label
        interval['duration_display'] = format_duration(interval['duration_seconds'])

    return render(request, 'staff/booking_timing.html', {
        'booking': booking,
        'intervals': intervals,
        'status_totals': [
            {'status': status, 'label': label, 'duration_seconds': totals[status],
             'duration_display': format_duration(totals[status])}
            for status, label in Booking.Status.choices
        ],
        'as_of': as_of,
    })
