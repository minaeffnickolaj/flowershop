# purchasing/models.py

from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator
from django.core.exceptions import ValidationError

from decimal import Decimal
from typing import Any, Self

class BotUserMenuManager(models.Manager):
    def get_queryset(self):
        return super().get_queryset().filter(is_active=True)

class AdminPanelManager(models.Manager):
    def soft_update(self, pk: int, **updated_fields: Any) -> Self:
        original_row = self.get(pk=pk)
        updated_row = {
            field.name: getattr(original_row, field.name)
            for field in self.model._meta.fields
            if field.name not in ['id', 'created_at', 'updated_at']
        }
        updated_row.update(updated_fields)
        updated_row['is_active'] = True
        new_row = self.model(**updated_row)
        new_row.save()
        original_row.is_active = False
        original_row.save(update_fields=['is_active'])
        return new_row

class CommonMetadataModel(models.Model):
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создан')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Обновлен')
    class Meta:
        abstract = True

class ShadowedDataModel(CommonMetadataModel):
    objects = AdminPanelManager()
    active_objects = BotUserMenuManager()
    is_active = models.BooleanField(null=False, default=True, verbose_name='Доступен клиентам')
    class Meta:
        abstract = True

class Good(ShadowedDataModel):
    id = models.AutoField(primary_key=True)
    name = models.CharField(max_length=64, null=False, blank=False, verbose_name='Название букета в боте')
    def __str__(self):
        return self.name
    class Meta:
        verbose_name = 'Букет'
        verbose_name_plural = 'Букеты'

class Price(ShadowedDataModel):
    id = models.AutoField(primary_key=True)
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись к цене')
    value = models.DecimalField(
        null=False, blank=False, max_digits=10, decimal_places=2,
        default=1.0, validators=[MinValueValidator(1.0)], verbose_name='Стоимость'
    )
    def __str__(self):
        return f"{self.caption} за {self.value}"
    class Meta:
        verbose_name = 'Ценник'
        verbose_name_plural = 'Ценники'

class PaymentMethod(ShadowedDataModel):
    id = models.AutoField(primary_key=True)
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись для клиента')
    is_available_to_slpickup = models.BooleanField(null=False, default=True, verbose_name='Доступно для самовывоза')
    is_available_to_courier = models.BooleanField(null=False, default=True, verbose_name='Доступно для доставки')
    def __str__(self):
        return self.caption
    class Meta:
        verbose_name = 'Метод оплаты'
        verbose_name_plural = 'Методы оплаты'

class ShippingMethod(ShadowedDataModel):
    id = models.AutoField(primary_key=True)
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись для клиента')
    value = models.DecimalField(
        null=False, blank=False, max_digits=10, decimal_places=2,
        default=0.0, validators=[MinValueValidator(0.0)], verbose_name='Стоимость доставки'
    )
    is_slpickup = models.BooleanField(null=False, default=True, verbose_name='Самовывоз')
    is_courier = models.BooleanField(null=False, default=True, verbose_name='Доставить курьером')
    def __str__(self):
        return self.caption
    def clean(self):
        if self.is_slpickup == self.is_courier:
            raise ValidationError(
                "Метод доставки должен быть либо самовывозом, либо доставкой курьером. "
                "Нельзя выбрать оба варианта или ни одного!"
            )
    class Meta:
        verbose_name = 'Метод доставки'
        verbose_name_plural = 'Методы доставки'

class Order(CommonMetadataModel):
    class Status(models.TextChoices):
        PENDING = 'pending_payment', 'Ожидает оплаты'
        PROCESSING = 'processing', 'В обработке'
        SHIPPED = 'shipped', 'Отправлен'
        CANCELLED = 'cancelled', 'Отменён'

    id = models.AutoField(primary_key=True) 
    user_id = models.CharField(max_length=255, null=False, blank=False, editable=False, verbose_name='Telegram ID заказчика')
    shipping = models.ForeignKey(ShippingMethod, on_delete=models.CASCADE, verbose_name='Метод доставки')
    payment_method = models.ForeignKey(PaymentMethod, on_delete=models.CASCADE, verbose_name='Метод оплаты')
    total_sum = models.DecimalField(max_digits=10, decimal_places=2, default=0.0, verbose_name='Сумма заказа')
    prepare_to_dt = models.DateTimeField(null=False, blank=False, default=timezone.now, verbose_name='Собрать/доставить к:')
    shipping_address = models.CharField(max_length=255, null=False, blank=False, default='n/a', verbose_name='Адрес доставки')
    customer_name = models.CharField(max_length=32, null=False, blank=False, verbose_name='Имя получателя')
    customer_phone = models.CharField(max_length=32, null=False, blank=False, verbose_name='Телефон получателя')
    comment = models.TextField(null=True, blank=True, verbose_name='Пожелания к заказу')
    order_state = models.CharField(max_length=32, choices=Status.choices, default=Status.PENDING, verbose_name='Статус заказа')

    def total(self) -> Decimal:
        # Суммируем позиции заказа
        items_total = sum(item.qty * item.price.value for item in self.items.all())
        return items_total + self.shipping.value

    def update_total(self) -> None:
        self.total_sum = self.total()
        self.save(update_fields=['total_sum'])

    def cheque_listing(self) -> str:
        result = ''
        for item in self.items.all():
            result += f"{item.good.name} за {item.price.value}\n"
        return result

    def __str__(self):
        local_time = timezone.localtime(self.prepare_to_dt)
        formatted_time = local_time.strftime("%Y-%m-%d %H:%M:%S")
        return f"Заказ для {self.customer_name} на сумму {self.total()} собрать к {formatted_time}"

    class Meta:
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы'

class Cart(CommonMetadataModel):
    id = models.AutoField(primary_key=True)
    user_id = models.CharField(max_length=255, null=True, blank=False, db_index=True, verbose_name='Telegram ID')

    def __str__(self):
        return f"Корзина #{self.id} (пользователь {self.user_id})"

    class Meta:
        verbose_name = 'Корзина'
        verbose_name_plural = 'Корзины'

class CartItem(CommonMetadataModel):
    id = models.AutoField(primary_key=True)
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items', db_index=True)
    good = models.ForeignKey(Good, on_delete=models.CASCADE)
    price = models.ForeignKey(Price, on_delete=models.CASCADE)
    qty = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    def __str__(self):
        return f"{self.good.name} × {self.qty}"

    class Meta:
        verbose_name = 'Позиция корзины'
        verbose_name_plural = 'Позиции корзины'
        unique_together = ('good', 'price')

class OrderItem(CommonMetadataModel):
    """Фиксированный состав заказа (копия из корзины на момент оформления)."""
    id = models.AutoField(primary_key=True)
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', db_index=True)
    good = models.ForeignKey(Good, on_delete=models.PROTECT)  # защищаем от удаления
    price = models.ForeignKey(Price, on_delete=models.PROTECT)
    qty = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    def __str__(self):
        return f"{self.good.name} × {self.qty} (заказ #{self.order.id})"

    class Meta:
        verbose_name = 'Позиция заказа'
        verbose_name_plural = 'Позиции заказов'

class Placeholders(CommonMetadataModel):
    class Place(models.TextChoices):
        NONE = 'none', 'Черновой шаблон'
        WELCOME = 'welcome', 'Приветствие'
        ABOUT = 'about', 'Контакт флориста'
        BYE = 'bye', 'Благодарность за покупку'

    id = models.AutoField(primary_key=True)
    place = models.CharField(max_length=64, choices=Place.choices, default=Place.NONE, verbose_name='Место шаблона')
    template = models.TextField(null=False, blank=False, default='n/a')

    def __str__(self):
        return f"Шаблон {self.place}"

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=['place'], name='uniq_template')
        ]
        verbose_name = 'Шаблоны'