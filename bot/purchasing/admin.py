from typing import Any

from django.contrib import admin
from django.contrib.admin import SimpleListFilter

from django.db.models.query import QuerySet
from django.http import HttpRequest

import nested_admin
from rangefilter.filters import DateRangeFilter, NumericRangeFilter

from .models import (
    Good, Price, PaymentMethod, ShippingMethod, Cart, CartItem, Order, Placeholders
)

class VersioningModelAdmin(admin.ModelAdmin):

    @admin.action(description="Снова показывать клиентам")
    def restore_selected(self, request, queryset):
        updated = queryset.update(is_active=True)
        self.message_user(request, f"Восстановлено {updated} записей.")


    class IsActiveFilter(SimpleListFilter):
        title = 'Доступно клиенту в боте?'
        parameter_name = 'active'

        def lookups(self, request, model_admin):
            return (
                ('active', 'Доступно'),
                ('inactive', 'Недоступно'),
                ('all', 'Все вместе')
            )

        def queryset(self, request, queryset):
            if self.value() == 'active':
                return queryset.filter(is_active=True)
            if self.value() == 'inactive':
                return queryset.filter(is_active=False)
            return queryset

    list_filter = (IsActiveFilter,)
    actions = [restore_selected]

    def save_model(self, request, obj, form, change):
        if change:
            # Поля, которые были изменены в форме админа
            changed_data = form.changed_data

            ignored_fields = ['created_at', 'updated_at']
            content_fields = [f for f in changed_data if f not in ignored_fields]

            # Проверяем, есть ли изменения в полях кроме is_active
            content_changed = any(f != 'is_active' for f in content_fields)

            if content_changed:
                # Есть изменения содержимого → создаём новую версию
                updated_fields = {}
                for field_name in content_fields:
                    if field_name != 'is_active':
                        updated_fields[field_name] = form.cleaned_data.get(field_name)
                # Вызываем soft_update (новая версия станет активной, старая деактивируется)
                self.model.objects.soft_update(pk=obj.pk, **updated_fields)
            else:
                # Изменился только is_active, просто обновляем текущую запись
                obj.save()
        else:
            # Создание новой записи — просто сохраняем
            obj.save()

    def delete_model(self, request: HttpRequest, obj: Any) -> None:
        obj.is_active = False
        obj.save(update_fields=['is_active'])

    def delete_queryset(self, request: HttpRequest, queryset: QuerySet) -> None:
        queryset.update(is_active = False)

    def changelist_view(self, request, extra_context=None):
        if 'active' not in request.GET:
            get = request.GET.copy()
            get['active'] = 'active'
            request.GET = get  # type: ignore
        return super().changelist_view(request, extra_context=extra_context)

class HiddenAdmin(admin.ModelAdmin):
    def has_module_permission(self, request):
        return False   # не показываем модель в меню

admin.site.register(Cart, HiddenAdmin)
admin.site.register(CartItem, HiddenAdmin)

class CartItemInline(nested_admin.NestedTabularInline):
    model = CartItem
    extra = 1
    fields = ('good', 'price', 'qty')

class CartInline(nested_admin.NestedTabularInline):
    model = Cart
    inlines = [CartItemInline]   # вложенный inline
    extra = 0
    can_delete = False

@admin.register(Good)
class GoodAdmin(VersioningModelAdmin):
    list_display = ('id', 'name', 'is_active', 'created_at', 'updated_at')
    search_fields = ('name',)
    readonly_fields = ('created_at', 'updated_at')

@admin.register(Price)
class PriceAdmin(VersioningModelAdmin):
    list_display = ('id', 'is_active', 'caption', 'value', 'created_at', 'updated_at')
    search_fields = ('caption', 'value')
    readonly_fields = ('created_at', 'updated_at')

@admin.register(PaymentMethod)
class PaymentMethodAdmin(VersioningModelAdmin):
    list_display = ('id', 'is_active', 'caption', 'is_available_to_slpickup', 'is_available_to_courier', 'created_at', 'updated_at')
    search_fields = ('caption', 'value')
    readonly_fields = ('created_at', 'updated_at')

@admin.register(ShippingMethod)
class ShippingMethodAdmin(VersioningModelAdmin):
    list_display = ('id', 'is_active', 'caption', 'value', 'is_slpickup', 'is_courier', 'created_at', 'updated_at')
    search_fields = ('caption',)
    readonly_fields = ('created_at', 'updated_at')

@admin.register(Order)
class OrderAdmin(nested_admin.NestedModelAdmin):
    inlines = [CartInline]

    fields = (
        'shipping', 'payment_method', 'prepare_to_dt',
        'shipping_address', 'customer_name', 'customer_phone',
        'comment', 'order_state'
    )
    readonly_fields = ('id', 'user_id', 'created_at', 'updated_at', 'total_sum')

    list_display = (
        'id', 'customer_name', 'customer_phone',
        'prepare_to_dt', 'order_state', 'total_sum'
    )
    search_fields = ('customer_name', 'customer_phone')

    list_filter = (
        'order_state',
        ('created_at', DateRangeFilter),
        ('prepare_to_dt', DateRangeFilter),
        ('total_sum', NumericRangeFilter),
    )

@admin.register(Placeholders)
class PlaceholdersAdmin(admin.ModelAdmin):
    fields = (
        'id' , 'place', 'template'
    )

    readonly_fields = ('id',)

    list_display = ('id', 'place', 'template')
