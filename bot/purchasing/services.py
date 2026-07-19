from django.db import transaction
from decimal import Decimal

from datetime import datetime
from django.utils import timezone

import datetime
from zoneinfo import ZoneInfo

from typing import List, Dict, Optional
from .models import Good, Price, Cart, CartItem, ShippingMethod, PaymentMethod, Placeholders, Order, OrderItem

class GoodServiceLayer:
    @staticmethod
    def goods() -> List[Dict]:
        goods = Good.active_objects.all().values('id','name')
        return list(goods)
    
    @staticmethod
    def good_name(id : int):
        good = Good.objects.filter(id=id).values_list('name', flat=True).get()
        return good
    
class PriceServiceLayer:
    @staticmethod
    def prices() -> List[Dict]:
        prices = Price.active_objects.all().values('id', 'caption', 'value')
        return list(prices)
    
    @staticmethod
    def price_value(id : int) -> Decimal:
        price = Price.objects.filter(id=id).values_list('value', flat=True).get()
        return price

class CartServiceLayer:

    @staticmethod
    def get_or_create_cart(user_id: str) -> Cart:
        """
        Возвращает активную корзину для пользователя (без привязанного заказа).
        Если такой нет — создаёт новую.
        """
        cart, created = Cart.objects.get_or_create(
            user_id=user_id,
            defaults={'user_id': user_id}
        )
        return cart

    @staticmethod
    def add_item(user_id: str, good_id: int, price_id: int, qty: int = 1) -> CartItem:
        if qty <= 0:
            raise ValueError("Количество должно быть положительным.")

        cart = CartServiceLayer.get_or_create_cart(user_id)
        # Проверяем активность товара и цены
        try:
            good = Good.active_objects.get(id=good_id)
        except Good.DoesNotExist:
            raise ValueError("Товар недоступен.")
        try:
            price = Price.active_objects.get(id=price_id)
        except Price.DoesNotExist:
            raise ValueError("Цена недоступна.")

        with transaction.atomic():
            item, created = CartItem.objects.get_or_create(
                cart=cart,
                good=good,
                price=price,
                defaults={'qty': qty}
            )
            if not created:
                item.qty += qty
                item.save(update_fields=['qty'])
        return item

    @staticmethod
    def remove_item(user_id: str, good_id: int, price_id: Optional[int] = None, *, clear_all: bool = False) -> int:
        cart = CartServiceLayer.get_or_create_cart(user_id)
        queryset = CartItem.objects.filter(cart=cart, good_id=good_id)
        if price_id:
            queryset = queryset.filter(price_id=price_id)
        elif not clear_all:
            queryset = queryset[:1]
        deleted, _ = queryset.delete()
        return deleted

    @staticmethod
    def drop_cart(user_id: str) -> int:
        cart = CartServiceLayer.get_or_create_cart(user_id)
        deleted, _ = cart.delete()
        return deleted

    @staticmethod
    def get_cart_items(user_id: str) -> List[Dict]:
        cart = CartServiceLayer.get_or_create_cart(user_id)
        items = cart.items.select_related('good', 'price').all()
        return [
            {
                'id': item.id,
                'good_id': item.good.id,
                'good_name': item.good.name,
                'price_id': item.price.id,
                'price_caption': item.price.caption,
                'price_value': Decimal(item.price.value),
                'qty': item.qty,
                'subtotal': Decimal(item.price.value * item.qty),
            }
            for item in items
        ]

    @staticmethod
    def get_cart_total(user_id: str) -> Decimal:
        return Decimal(sum(item['subtotal'] for item in CartServiceLayer.get_cart_items(user_id)))

    @staticmethod
    def cart_is_empty(user_id: str) -> bool:
        cart = CartServiceLayer.get_or_create_cart(user_id)
        return not cart.items.exists()

class DeliveryServiceLayer:
    @staticmethod
    def methods() -> List[Dict]:
        '''
        Запрос методов доставки, без параметра возвращаем только доступные клиентам методы
        иначе - по id любой, в том числе скрытый
        '''
        methods = ShippingMethod.active_objects.all().values('id', 'caption', 'value', 'is_slpickup', 'is_courier')
        return list(methods)
    
    @staticmethod
    def get_method(shipment_id : int):
        return ShippingMethod.objects.get(id=shipment_id)
    
class PaymentMethodsServiceLayer:

    @staticmethod
    def methods() -> List[Dict]:
        '''
        Запрос всех методов оплаты
        '''
        methods = PaymentMethod.objects.all().values('id', 'caption', 'is_available_to_slpickup', 'is_available_to_courier')
        return list(methods)
    
    @staticmethod
    def get_method(method_id : int):
        return PaymentMethod.objects.get(id=method_id)
    
    @staticmethod
    def get_available_methods(shipment_id : int) -> List[Dict]:
        delivery_method = DeliveryServiceLayer.get_method(shipment_id)

        if delivery_method.is_slpickup:
            return list(PaymentMethod.active_objects.filter(is_available_to_slpickup = True).values('id', 'caption', 'is_available_to_slpickup', 'is_available_to_courier')) if not None else 'Для вашего метода доставки нет доступных методов оплаты'
        elif delivery_method.is_courier:
            return list(PaymentMethod.active_objects.filter(is_available_to_courier = True).values('id', 'caption', 'is_available_to_slpickup', 'is_available_to_courier')) if not None else 'Для вашего метода доставки нет доступных методов оплаты'
        
        return list()
    
class PlaceholderServiceLayer:

    @staticmethod
    def get(place : str):
        template = Placeholders.objects.get(place=place)
        if template:
            return template
        else:
            pass
        
class OrderServiceLayer:
    @staticmethod
    def placeorder(user_id : str, 
                   shipment_id : int, 
                   payment_method : int,
                   comment : str | None, 
                   name : str | None, 
                   phone : str | None,
                   addr : str | None,
                   date : str | None,
                   time : str | None) -> Order:
        try:
            cart = CartServiceLayer.get_or_create_cart(user_id)
            cart_items = CartItem.objects.select_for_update().filter(cart=cart)
            
            if not cart_items.exists():
                raise ValueError('Корзина пуста!')
            
            with transaction.atomic():
                items_total = sum(item.qty * item.price.value for item in cart_items)

                shipping_cost = DeliveryServiceLayer.get_method(shipment_id=shipment_id)
                shipping_cost = shipping_cost.value
                totals_with_shipping = items_total + shipping_cost

                #ts
                prepare_to_dt =  f"{date} {time}"
                naive_dt = datetime.datetime.strptime(prepare_to_dt, "%d.%m.%Y %H:%M")
                moscow_tz = ZoneInfo("Europe/Moscow")
                moscow = naive_dt.replace(tzinfo=moscow_tz)


                order = Order.objects.create(
                    user_id=user_id,
                    shipping=DeliveryServiceLayer.get_method(shipment_id=shipment_id),
                    payment_method=PaymentMethodsServiceLayer.get_method(method_id=payment_method),
                    total_sum=totals_with_shipping,
                    prepare_to_dt=moscow,
                    shipping_address=addr,
                    customer_name=name,
                    customer_phone=phone,
                    comment=comment,
                    order_state=Order.Status.PENDING,
                )

                order_items = [
                    OrderItem(
                        order=order,
                        good=item.good,
                        price=item.price,
                        qty=item.qty,
                    )
                    for item in cart_items
                ]
                OrderItem.objects.bulk_create(order_items)
            
                CartServiceLayer.drop_cart(user_id)

                return order
            
        except Exception as e:
            print(f"{e}")