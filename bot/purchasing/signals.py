from django.db.models.signals import post_save, post_delete
from django.dispatch import receiver
from .models import CartItem

@receiver(post_save, sender=CartItem)
@receiver(post_delete, sender=CartItem)
def update_order_total(sender, instance, **kwargs):
    """
    При сохранении или удалении позиции корзины пересчитываем сумму заказа,
    если корзина привязана к заказу.
    """
    cart = instance.cart
    if cart.order:
        cart.order.update_total()