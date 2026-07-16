from purchasing.services import DeliveryServiceLayer

from typing import List, Dict, Optional
from datetime import timedelta, datetime

class QuestionsBundleResolver:
    SELFPICKUP = [
                {"name" : "Имя получателя"},
                {"date_to_shipment" : "⏰ Выберите дату получения"},
                {"time_to_shipment" : "⏰ Выберите время получения"},
                {"phone" : "📱 Номер телефона получателя"},
                {"comment" : "✏️ Пожелания к заказу"},
    ]
    COURIER = [
            {"name" : "Имя получателя"},
            {"address" : "📍 Укажите адрес доставки"},
            {"date_to_shipment" : "⏰ Выберите дату получения"},
            {"time_to_shipment" : "⏰ Выберите время получения"},
            {"phone" : "📱 Номер телефона получателя"},
            {"comment" : "✏️ Пожелания к заказу"},
    ]

