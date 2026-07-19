from django_telegram_app.bot import bot
from django_telegram_app.bot.base import BaseBotCommand, Step, TelegramUpdate

from purchasing.services import GoodServiceLayer, PriceServiceLayer, CartServiceLayer, DeliveryServiceLayer, PaymentMethodsServiceLayer, OrderServiceLayer

from user_purchasing.telegrambot.steps.abs_steps import ItemSelectionStep, TemplatesResolver
from django.utils import timezone

from typing import List, Dict, Any
from datetime import datetime, timedelta

import locale
locale.setlocale(locale.LC_TIME, 'ru_RU.UTF-8') #для дней недели

class Command(BaseBotCommand):

    @property
    def steps(self):
        return [MainMenu(self), #1 экран
                Party(self), #2 экран оформить мероприятие
                FlowersMenu(self), #выбор букета
                PriceMenu(self), #прайс лист
                ApproveAddToCartMenu(self), #подтверждение добавления в корзину
                # готовимся к чекауту
                DeliveryMethodMenu(self), #запросили метод доставки
                RecipientName(self), #имя получателя
                AddressToDelivery(self),
                DateToShipment(self),
                TimeToShipment(self),
                TelephoneNumber(self),
                AdditionalDataStep(self),
                ConfirmDetails(self),
                PaymentMethodSelection(self),
                GoToPayment(self)
        ]

class MainMenu(Step):

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        flowers = self.callback_to(FlowersMenu, original_data=data)

        keyboard = [
            [
                {"text": "💐 Заказать букет", "callback_data": flowers},
                {"text": "🎆 Оформить мероприятие", "callback_data": self.next_step_callback(data)},
            ]
        ]

        bot.send_message(
            TemplatesResolver.get("welcome", "Привет, чем могу помочь?"),
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard": keyboard},
            message_id=update.message_id,
        )

class FlowersMenu(ItemSelectionStep):

    def get_items(self):
        goods = GoodServiceLayer.goods()
        return [{"id": g["id"], "text": g["name"]} for g in goods]
    
    def get_header(self):
        return "🎨 Выберите стиль:"
    
    def get_empty_message(self):
        return "Нет доступных букетов"
    
    def get_item_callback_data(self, item, original_data):
        # При выборе букета передаём bouquet_id
        return self.next_step_callback(original_data=original_data, bouquet_id=item['id'])
    
    def get_back_callback(self, original_data: dict) -> str:
        return self.callback_to(MainMenu)

class PriceMenu(ItemSelectionStep):

    def get_items(self):
        prices = PriceServiceLayer.prices()
        return [{"id": p["id"], "text": f"{p['caption']} ({p['value']})"} for p in prices]
    
    def get_header(self):
        return "Выберите желаемую стоимость букета:"
    
    def get_empty_message(self):
        return "Нет доступных цен"
    
    def get_item_callback_data(self, item, original_data):
        return self.next_step_callback(original_data=original_data, price_id=item['id'])

class DeliveryMethodMenu(ItemSelectionStep):
    def get_items(self):
        methods = DeliveryServiceLayer.methods()
        return [{"id": m["id"], "text": f"{m['caption']} ({m['value']})"} for m in methods]
    
    def get_header(self):
        return "🚚 Выберите способ получения:"
    
    def get_empty_message(self):
        return "Нет доступных способов получения"
    
    def get_item_callback_data(self, item, original_data):
        return self.next_step_callback(original_data=original_data, ship_id=item['id'])

class RecipientName(Step):

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        self.add_waiting_for('name', data=data)
        
        bot.send_message(
            "Имя получателя",
            self.command.settings.chat_id,
        )

class TelephoneNumber(Step):
    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        self.add_waiting_for('phone', data=data)

        bot.send_message(
            "📱 Телефон получателя: ",
            self.command.settings.chat_id,
        )

class AdditionalDataStep(Step):
    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        self.add_waiting_for('comment', data=data)

        bot.send_message(
            "✏️ Комментарий к заказу:",
            self.command.settings.chat_id,
        )

class AddressToDelivery(Step):

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        shipment_method = DeliveryServiceLayer.get_method(data.get('ship_id'))

        if shipment_method.is_courier:
            self.add_waiting_for('address', data=data)
            bot.send_message(
                "📍 Укажите адрес доставки",
                self.command.settings.chat_id,
            )
        else:
            next_step = self.next_step_callback(original_data=data)
            keyboard = [
                [
                {"text": "Понял, спасибо!", "callback_data" : next_step}
                ]
            ]
            bot.send_message(
                ("Забрать букет будет необходимо по адресу:"
                 "\n"
                 "📍ул. Казанская, 33/5"
                 "\n"
                 "⏰ Работаем 08:00 - 22:00 ежедневно"
                 "\n"
                 "📞 Телефон: +7 (999) 123-45-67" #TODO номер из конфига
                ),
                self.command.settings.chat_id,
                reply_markup={"inline_keyboard" : keyboard}
            )
       
class TimeToShipment(Step):

    def _generate_time_keyboard(self, data) -> List[List[Dict[str, Any]]]:
        keyboard = []
        row = []
        for time in range(8, 22, 2):
            callback_to = self.next_step_callback(original_data=data, time=f"{time}:00")
            button = {'text': f"{time}:00 - {time + 2}:00", "callback_data": callback_to}
            row.append(button)
            if len(row) == 2:
                keyboard.append(row)
                row = []
        if row:
            keyboard.append(row)
        return keyboard

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        bot.send_message(
            "⏰ Выберите время получения:",
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard" : self._generate_time_keyboard(data)},
            message_id=update.message_id
        )

class DateToShipment(Step):

    def _generate_date_keyboard(self, data) -> List[List[Dict[str, Any]]]:      
        current_date = datetime.today()
        week_after_today = current_date + timedelta(days=7)

        days = []

        while current_date < week_after_today:
            days.append(current_date)
            current_date += timedelta(days=1)

        keyboard = []

        for date in days:
            callback_to = self.next_step_callback(original_data=data, date=f"{date.strftime("%d.%m.%Y")}")
            keyboard.append([{'text' : f"{date.strftime("%a %d.%m.%Y")}", "callback_data" : callback_to}])

        return keyboard

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        bot.send_message(
            "⏰ Выберите дату получения:",
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard" : self._generate_date_keyboard(data)},
            message_id=update.message_id
        ) 

class ConfirmDetails(Step):
    
    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        shipment = DeliveryServiceLayer.get_method(data.get('ship_id'))

        place = ""
        if shipment.is_slpickup:
            place = "Место получения: самовывоз из магазина Казанская, 33/5"
        elif shipment.is_courier:
            place = f"Адрес доставки: {data.get('address')}" 
        
        text = (
            "Проверим, все ли корректно:\n\n"
            f"Имя получателя: {data.get('name')}\n"
            f"Номер телефона: {data.get('phone')}\n"
            f"Способ доставки: {shipment.caption}\n"
            f"Дата и время получения : {data.get('date')} {data.get('time')}\n"
            f"{place}\n"
            f"Комментарий к заказу: {data.get('comment')}"
        )

        to_start_of_details = self.previous_step_callback(steps_back=6, original_data=data)

        keyboard = [
            [{"text": "❌ Заполнить заново", "callback_data": to_start_of_details}],
            [{"text": "💰 К выбору метода оплаты", "callback_data": self.next_step_callback(original_data=data)}]
        ]

        bot.send_message(
            text,
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard" : keyboard},
            message_id=update.message_id
        )

class PaymentMethodSelection(Step):

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        available_methods = PaymentMethodsServiceLayer.get_available_methods(data.get('ship_id'))

        if available_methods:
            keyboard = []
            for method in available_methods:
                if method.get('is_available_to_slpickup') is True:
                    callback_to = self.next_step_callback(original_data=data, pass_payment='yes', payment_method = f"{method.get('id')}")
                    keyboard.append([{"text" : f"{method.get('caption')}", "callback_data": callback_to}])
                elif method.get('is_available_to_courier') is True:
                    callback_to = self.next_step_callback(original_data=data, payment_method = f"{method.get('id')}")
                    keyboard.append([{"text" : f"{method.get('caption')}", "callback_data": callback_to}])
                

        bot.send_message(
            "💰 Выберите метод оплаты:",
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard" : keyboard},
            message_id=update.message_id
        )

class GoToPayment(Step):
    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)
        #   1. Плейсордеримся в любом случае
        #   2. Для заказов которые требуют оплаты генерируем счет на оплату
        #   3. Возвращаем ссылку на оплату
        #   5. Ждем 30 минут?
        #   6. Если оплата не поступила, отменяем заказ

        user_id = update.callback_query.get('from').get('id')
        shipment_id = data.get('ship_id')
        payment_method = data.get('payment_method')
    
        order = OrderServiceLayer.placeorder(
            user_id=user_id,
            shipment_id=shipment_id,
            payment_method=payment_method,
            comment=data.get('comment'),
            name=data.get('name'),
            phone=data.get('phone'),
            addr=data.get('address', 'Самовывоз'),
            date=data.get('date'),
            time=data.get('time')
        )

        template = TemplatesResolver.get('bye', 'Спасибо за заказ!')
        context = {
            'order_id' : order.id,
            'order_customer_name' : order.customer_name,
            'order_customer_phone' : order.customer_phone,
            'shipment' : order.shipping.caption,
            'payment' : order.payment_method.caption,
            'order_prepare_to_dt' : timezone.localtime(order.prepare_to_dt),
            'items' : order.cheque_listing(),
            'order_total_sum' : order.total()
        }
        text = template.format(**context)

        if data.get('pass_payment'): #ранний выход
            bot.send_message(
                text,
                self.command.settings.chat_id,
                message_id=update.message_id
            )
        elif not data.get('pass_payment'):
            bot.send_message(
                'Ксю, нужны креды для робокассы - /start',
                self.command.settings.chat_id,
                message_id=update.message_id
            )

class ApproveAddToCartMenu(Step):

    def _cart_details(self, user_id : str):
        totals = []
        for item in CartServiceLayer.get_cart_items(user_id):
            totals.append(f"• {item['good_name']} × {item['qty']} = {item['subtotal']} руб.\n")
        total = CartServiceLayer.get_cart_total(user_id)

        result = "".join(totals) + "\n\n" + f"Итого: {total} руб."

        return result

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        good = data.get('bouquet_id')
        price = data.get('price_id')
        action = data.get('action_type')

        not_agree = self.previous_step_callback(steps_back=2, original_data=data) #нет, возращаемся к выбору букета и цены
        agree = self.current_step_callback(original_data=data, action_type="add", bouquet_id=good, price_id=price) #согласны и пишемся
        increase_count = self.current_step_callback(original_data=data, action_type="inc", bouquet_id=good, price_id=price)#увеличиваем кол-во товара
        drop_cart = self.current_step_callback(original_data=data, action_type="drop") #очистка корзины

        user_id = update.callback_query.get('from').get('id')

        if not action:
            CartServiceLayer.get_or_create_cart(user_id) #завели корзину
            message = (
                "💐 Хотите добавить букет в корзину?"
                f"\n{GoodServiceLayer.good_name(good)} за {PriceServiceLayer.price_value(price)}"
            )
            keyboard = [
                [{"text": "💐 Да, добавить в корзину", "callback_data": agree}],
                [{"text": "❌ Нет, хочу заменить", "callback_data": not_agree}],
            ]
        elif action == 'add' or action == "inc":
            CartServiceLayer.add_item(user_id, good, price)
            message = (
                "💐 В корзину добавлен следующий букет:\n"
                f"{GoodServiceLayer.good_name(good)} за {PriceServiceLayer.price_value(price)}"
                "\nСейчас в корзине:\n"
                f"{self._cart_details(user_id)}"
            )
            keyboard = [
            [{"text": "💐 Перейти к оформлению заказа", "callback_data": self.next_step_callback(original_data=data)}],
            [{"text": "💐 Добавить ещё один такой же", "callback_data": increase_count}],
            [{"text": "💐 Добавить другой букет", "callback_data": self.previous_step_callback(steps_back=2, original_data=data)}],
            [{"text": "❌ Передумал заказывать", "callback_data": drop_cart}],
            ]
        elif action == 'none':
            pass
        elif action == 'drop':
            CartServiceLayer.drop_cart(user_id)
            message = (
                "🙏🏻 Очень жаль, приходите к нам еще:\n"
            )
            keyboard = [
                [{"text": "💐 Заказать цветы", "callback_data": self.previous_step_callback(steps_back=2, original_data=data, action_type = None)}],
            ]

        bot.send_message(
            message,
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard" : keyboard},
            message_id=update.message_id,
        )

class Party(Step):

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        previous_step_callback = self.previous_step_callback(steps_back=1, original_data=data)

        keyboard = [
            [
                {"text": "Назад", "callback_data": previous_step_callback}
            ]
        ]

        bot.send_message(
            f"{TemplatesResolver.get('about', 'Упс! Нет контактов для связи...')}",
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard": keyboard},
            message_id=update.message_id,
        )