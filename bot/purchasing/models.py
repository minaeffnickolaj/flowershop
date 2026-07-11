from django.db import models
from django.utils import timezone
from django.core.validators import MinValueValidator

from typing import Any, Self
from decimal import Decimal

from uuid import UUID, uuid4

class BotUserMenuManager(models.Manager):
    #т.к. клиент может оформлять заказы во время изменения содержимого бота, нужно предусмотреть
    #поведение которое позволит отдавать пользователям только актуальные данные, но при этом не 
    #не перезаписывать те, на которые они опирались (не меняем цены на ходу например, если пользователь положил за 5к, а потом мы убрали цену и подняли ее на 1к)
    #то фиксируем для корзины прайс именно 5к, но при этом не денормализуя таблицу
    def get_queryset(self):
        return super().get_queryset().filter(is_active = True) #пользователям бота нужно возвращать только незатененные данные
    
class AdminPanelManager(models.Manager):
    """
        Используется для обновления данных там, где 
        нужно хранить их историчность - существует одна активная версия строки
        и n затененных - вместо delete/update в моделях где нужно хранить
        различные в момент времени состояния (Товары, Цены, Методы доставки, Методы оплаты)
    """
    def soft_update(self, pk : int | UUID, **updated_fields : Any) -> Self:
        """
        Метод позволяет версионировать строки в БД вместо их прямого обновления. 
        Строка копируется, старая помечается неактивной, 
        в копии обновляются переданные поля и проставляется is_active = true
        """
        original_row = self.get(pk=pk)

        updated_row = {
            field.name: getattr(original_row, field.name)
            for field in self.model._meta.fields
            if field.name not in ['id', 'created_at', 'updated_at']
        } #копируем запись без ключа и таймстампов, они будут нужны уникальными

        updated_row.update(updated_fields) #передаем изменения в копию данных

        updated_row['is_active'] = True #включаем отображение пользователям и доступность к использованию в новых заказах 

        new_row = self.model(**updated_row)#создаем инстанс модели с обновленными данными

        new_row.save() #записались в БД

        original_row.is_active = False
        original_row.save(update_fields=['is_active'])

        return new_row

class CommonMetadataModel(models.Model): #общие для таблиц поля
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Создан')
    updated_at = models.DateTimeField(auto_now=True, verbose_name='Обновлен')

    class Meta:
        abstract = True

class ShadowedDataModel(CommonMetadataModel):
    """
    Модель данных, которая поддерживает затенение записей
    """

    objects = AdminPanelManager()
    active_objects = BotUserMenuManager()

    is_active = models.BooleanField(null=False, default=True, verbose_name='Доступен клиентам')

    class Meta:
        abstract = True

class Good(ShadowedDataModel):
    name = models.CharField(max_length=64, null=False, blank=False, verbose_name='Название букета в боте')

    def __str__(self) -> str:
        return self.name
    
    class Meta:
        verbose_name = 'Букет'
        verbose_name_plural = 'Букеты'

class Price(ShadowedDataModel):
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись к цене')
    value = models.DecimalField(null=False, blank=False, max_digits=10, decimal_places=2, default=1.0,  validators=[MinValueValidator(1.0)], verbose_name='Стоимость')

    def __str__(self) -> str:
        return f"{self.caption} за {self.value}"
    
    class Meta:
        verbose_name = 'Ценник'
        verbose_name_plural = 'Ценники'

class PaymentMethod(ShadowedDataModel):
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись для клиента')
    is_available_to_slpickup = models.BooleanField(null=False, default=True, validators=[], verbose_name='Доступно для самовывоза')
    is_available_to_courier = models.BooleanField(null=False, default=True, validators=[], verbose_name='Доступно для доставки')

    def __str__(self) -> str:
        return self.caption

    class Meta:
        verbose_name = 'Метод оплаты'
        verbose_name_plural = 'Методы оплаты'

class ShippingMethod(ShadowedDataModel):
    caption = models.CharField(max_length=32, null=False, blank=False, verbose_name='Подпись для клиента')
    value = models.DecimalField(null=False, blank=False, max_digits=10, decimal_places=2, default=0.0, validators=[MinValueValidator(0.0)], verbose_name='Стоимость доставки')
    is_slpickup = models.BooleanField(null=False, default=True, validators=[], verbose_name='Самовывоз')
    is_courier = models.BooleanField(null=False, default=True, validators=[], verbose_name='Доставить курьером')

    def __str__(self) -> str:
        return self.caption

    class Meta:
        verbose_name = 'Метод доставки'
        verbose_name_plural = 'Методы доставки'

class Order(CommonMetadataModel):
    class Status(models.TextChoices):
        PENDING = 'pending_payment', 'Ожидает оплаты'
        PROCESSING = 'processing', 'В обработке'
        SHIPPED = 'shipped', 'Отправлен'
        CANCELLED = 'cancelled', 'Отменён'

    class Meta:
        verbose_name = 'Заказ'
        verbose_name_plural = 'Заказы' 

    id = models.UUIDField(primary_key=True, default=uuid4(), editable=False)
    user_id = models.CharField(max_length=255, null=False, blank=False, editable=False, verbose_name='Telegram ID заказчика')
    shipping = models.ForeignKey(ShippingMethod, on_delete=models.CASCADE, verbose_name='Метод доставки')
    payment_method = models.ForeignKey(PaymentMethod, on_delete=models.CASCADE, verbose_name='Метод оплаты')
    total_sum = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=0.0,
        verbose_name='Сумма заказа'
    )
    prepare_to_dt = models.DateTimeField(null=False, blank=False, default=timezone.now, verbose_name='Собрать/доставить к:')
    shipping_address = models.CharField(max_length=255, null=False, blank=False, verbose_name='Адрес доставки')
    customer_name = models.CharField(max_length=32, null=False, blank=False, verbose_name='Имя получателя')
    customer_phone = models.CharField(max_length=32, null=False, blank=False, verbose_name='Телефон получателя')
    comment = models.TextField(null=True, blank=True, verbose_name='Пожелания к заказу')
    order_state = models.CharField(max_length=32, choices=Status.choices, default=Status.PENDING, verbose_name='Статус заказа')

    def total(self) -> Decimal:
        return Decimal(sum(item.qty * item.price.value for item in self.order_items.items.all()) + self.shipping.value)

    def update_total(self) -> None:
        """Пересчёт суммы заказа c проверкой корзины на None"""
        try:
            total = self.total()
        except (AttributeError, TypeError):
            total = 0.0
        self.total_sum = total
        self.save(update_fields=['total_sum'])

    def __str__(self) -> str:
            local_time = timezone.localtime(self.prepare_to_dt)
            formatted_time = local_time.strftime("%Y-%m-%d %H:%M:%S")
            return f"Заказ для {self.customer_name} на сумму {self.total()} собрать к {formatted_time}"

class Cart(CommonMetadataModel):

    id = models.UUIDField(primary_key=True, default=uuid4(), editable=False)
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name='order_items', null=True, blank=True)

    def __str__(self) -> str:
        return f"Корзина {self.id}"
    
    def add_to_cart(self, good : Good, price : Price, qty : int = 1) -> None:
        item, created = self.items.update_or_create(
            good=good,
            price=price,
            defaults={'qty':qty}
        )
        if not created:
            item.qty += qty
            item.save(update_fields=['qty'])
    
    class Meta:
        verbose_name = 'Корзина'
        verbose_name_plural = 'Корзины'

class CartItem(CommonMetadataModel):
    cart = models.ForeignKey(Cart, on_delete=models.CASCADE, related_name='items', db_index=True)
    good  = models.ForeignKey(Good, on_delete=models.CASCADE)
    price = models.ForeignKey(Price, on_delete=models.CASCADE)
    qty = models.PositiveIntegerField(default=1, validators=[MinValueValidator(1)])

    def __str__(self) -> str:
        return f"{self.good.name}"

    class Meta:
        verbose_name = 'Позиция корзины'
        verbose_name_plural = 'Позиции корзины' 
        unique_together = ('good', 'price')