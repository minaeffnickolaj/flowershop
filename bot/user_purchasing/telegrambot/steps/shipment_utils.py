from purchasing.services import DeliveryServiceLayer

from django_telegram_app.bot import bot
from django_telegram_app.bot.base import Step

from typing import List, Dict

class QuestionsBundleResolver:
    @staticmethod
    def get_flow(shipment_id : int) -> List[Dict]:
        method = DeliveryServiceLayer.get_method(shipment_id)
        if method.is_courier:
            return [
                {"name" : "Имя получателя"},
                {"date_to_shipment" : "⏰ Выберите дату получения"},
                {"time_to_shipment" : "⏰ Выберите время получения"},
                {"phone" : "📱 Номер телефона получателя"},
                {"comment" : "✏️ Пожелания к заказу"},
            ]
        return [
            {"name" : "Имя получателя"},
            {"address" : "📍 Укажите адрес доставки"},
            {"date_to_shipment" : "⏰ Выберите дату получения"},
            {"time_to_shipment" : "⏰ Выберите время получения"},
            {"phone" : "📱 Номер телефона получателя"},
            {"comment" : "✏️ Пожелания к заказу"},
        ]