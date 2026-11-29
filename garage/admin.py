from uuid import uuid4

from django import forms
from django.contrib import admin, messages
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils.html import format_html

from catalog.validators import validate_image

from .assignment import distribute_unassigned
from .models import Booking, BookingNotification, BookingStatusEvent, BookingUpdate, Order, OrderItem
from .notifications import queue_booking_notification, send_booking_notification
from .permissions import eligible_managers, is_main_admin, is_manager


class AssignedManagerForm(forms.ModelForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields.get('assigned_manager')
        if field is not None:
            manager_ids = [manager.pk for manager in eligible_managers()]
            if self.instance.assigned_manager_id:
                manager_ids.append(self.instance.assigned_manager_id)
            field.queryset = get_user_model().objects.filter(pk__in=manager_ids).order_by('pk')


class BookingAdminForm(AssignedManagerForm):
    new_note = forms.CharField(label='Новый комментарий мастера', max_length=3000, required=False, widget=forms.Textarea)
    new_image = forms.ImageField(
        label='Новая фотография', required=False, validators=[validate_image], widget=forms.FileInput,
    )


class UnassignedFilter(admin.SimpleListFilter):
    title = 'распределение'
    parameter_name = 'assignment'

    def lookups(self, request, model_admin):
        return [('unassigned', 'Без менеджера'), ('assigned', 'С менеджером')]

    def queryset(self, request, queryset):
        if self.value() == 'unassigned':
            return queryset.filter(assigned_manager__isnull=True)
        if self.value() == 'assigned':
            return queryset.filter(assigned_manager__isnull=False)
        return queryset


class AssignedRecordsAdmin(admin.ModelAdmin):
    form = AssignedManagerForm
    actions = ['distribute_records']
    list_display = ('id', 'customer_name', 'status', 'assigned_manager', 'email_verified', 'created_at')
    list_filter = ('status', 'email_verified', 'created_at')
    list_select_related = ('assigned_manager',)
    search_fields = ('customer_name', 'email', 'phone')
    readonly_fields = ('owner', 'email', 'email_verified', 'customer_name', 'phone', 'comment', 'created_at', 'updated_at')

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if is_main_admin(request.user):
            return queryset
        if is_manager(request.user):
            return queryset.filter(assigned_manager=request.user)
        return queryset.none()

    def can_access(self, request, obj=None):
        return is_main_admin(request.user) or (
            is_manager(request.user) and (obj is None or obj.assigned_manager_id == request.user.pk)
        )

    def has_module_permission(self, request):
        return self.can_access(request) and super().has_module_permission(request)

    def has_view_permission(self, request, obj=None):
        return self.can_access(request, obj) and super().has_view_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self.can_access(request, obj) and super().has_change_permission(request, obj)

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_list_filter(self, request):
        filters = super().get_list_filter(request)
        if is_main_admin(request.user):
            return (*filters, UnassignedFilter, 'assigned_manager')
        return filters

    def get_readonly_fields(self, request, obj=None):
        fields = super().get_readonly_fields(request, obj)
        if not is_main_admin(request.user):
            return (*fields, 'assigned_manager')
        return fields

    def has_distribute_permission(self, request):
        return is_main_admin(request.user)

    @admin.action(permissions=['distribute'], description='Распределить все заявки и заказы без менеджера')
    def distribute_records(self, request, queryset):
        assigned = distribute_unassigned()
        self.message_user(request, f'Назначено обращений: {len(assigned)}.', messages.INFO)


class AssignedReadOnlyInline(admin.TabularInline):
    extra = 0
    show_change_link = False

    def has_view_permission(self, request, obj=None):
        if is_main_admin(request.user):
            return True
        return (
            is_manager(request.user) and obj is not None and obj.assigned_manager_id == request.user.pk
            and super().has_view_permission(request, obj)
        )

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        queryset = super().get_queryset(request)
        if is_main_admin(request.user):
            return queryset
        if is_manager(request.user):
            return queryset.filter(**{f'{self.fk_name}__assigned_manager': request.user})
        return queryset.none()


class BookingUpdateInline(AssignedReadOnlyInline):
    model = BookingUpdate
    fk_name = 'booking'
    fields = readonly_fields = ('created_at', 'author', 'status', 'note', 'photo_link')

    @admin.display(description='Фото')
    def photo_link(self, update):
        if not update.image:
            return '—'
        url = reverse('garage:update_photo', args=[update.booking_id, update.pk])
        return format_html('<a href="{}">Открыть фото</a>', url)


@admin.register(Booking)
class BookingAdmin(AssignedRecordsAdmin):
    form = BookingAdminForm
    inlines = [BookingUpdateInline]
    readonly_fields = (*AssignedRecordsAdmin.readonly_fields, 'car_model', 'service')
    fields = (
        'status', 'assigned_manager', 'agreed_price', 'estimated_ready_date', 'new_note', 'new_image',
        'customer_name', 'phone', 'email', 'email_verified', 'owner', 'car_model', 'service', 'comment',
        'created_at', 'updated_at',
    )

    def get_fields(self, request, obj=None):
        fields = super().get_fields(request, obj)
        if not request.user.has_perm('garage.add_bookingupdate'):
            return [field for field in fields if field not in ('new_note', 'new_image')]
        return fields

    def save_model(self, request, obj, form, change):
        if not form.has_changed():
            return
        previous = Booking.objects.get(pk=obj.pk)
        super().save_model(request, obj, form, change)

        changes = {}
        status_changed = previous.status != obj.status
        if status_changed:
            BookingStatusEvent.objects.create(
                booking=obj, status=obj.status, changed_at=obj.updated_at, author=request.user,
            )
            changes.update(old_status=previous.status, new_status=obj.status)
        if previous.agreed_price != obj.agreed_price:
            changes['agreed_price'] = str(obj.agreed_price) if obj.agreed_price is not None else None
        if previous.estimated_ready_date != obj.estimated_ready_date:
            changes['estimated_ready_date'] = obj.estimated_ready_date.isoformat() if obj.estimated_ready_date else None

        note, image = '', None
        if request.user.has_perm('garage.add_bookingupdate'):
            note = form.cleaned_data.get('new_note', '')
            image = form.cleaned_data.get('new_image')
        if status_changed or note or image:
            update = BookingUpdate(booking=obj, author=request.user, status=obj.status, note=note)
            if image:
                update.image = image
            update.save()
        if note:
            changes['notes'] = [note]
        if image:
            changes['has_new_photos'] = True
        if changes:
            queue_booking_notification(obj, event_key=uuid4().hex, changes=changes)


class OrderItemInline(AssignedReadOnlyInline):
    model = OrderItem
    fk_name = 'order'
    fields = readonly_fields = ('title', 'unit_price', 'quantity', 'position_total')

    @admin.display(description='Сумма позиции')
    def position_total(self, item):
        return item.line_total


@admin.register(Order)
class OrderAdmin(AssignedRecordsAdmin):
    inlines = [OrderItemInline]
    fields = (
        'status', 'assigned_manager', 'customer_name', 'phone', 'email', 'email_verified', 'owner', 'comment',
        'created_at', 'updated_at',
    )


@admin.register(BookingNotification)
class BookingNotificationAdmin(admin.ModelAdmin):
    list_display = ('subject', 'recipient', 'status', 'attempts', 'created_at', 'sent_at')
    list_filter = ('status', 'created_at')
    search_fields = ('subject', 'recipient')
    readonly_fields = ('booking', 'event_key', 'recipient', 'subject', 'body', 'status', 'attempts', 'last_error', 'created_at', 'sent_at')
    actions = ['retry_notifications']

    def has_module_permission(self, request):
        return is_main_admin(request.user)

    def has_view_permission(self, request, obj=None):
        return is_main_admin(request.user)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def has_retry_permission(self, request):
        return is_main_admin(request.user)

    @admin.action(permissions=['retry'], description='Отправить ожидающие и повторить неудачные письма')
    def retry_notifications(self, request, queryset):
        available = queryset.filter(status__in=[BookingNotification.Status.PENDING, BookingNotification.Status.FAILED])
        sent = sum(send_booking_notification(pk) for pk in list(available.values_list('pk', flat=True)))
        self.message_user(request, f'Отправлено писем: {sent}.', messages.INFO)
