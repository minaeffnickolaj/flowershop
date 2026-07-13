from django_telegram_app.bot import bot
from django_telegram_app.bot.base import BaseBotCommand, Step, TelegramUpdate

from purchasing.services import GoodServiceLayer, PriceServiceLayer, CartServiceLayer, DeliveryServiceLayer

from user_purchasing.telegrambot.steps.abs_steps import ItemSelectionStep
from user_purchasing.telegrambot.steps.shipment_utils import QuestionsBundleResolver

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
                CollectShipmentInfoFlow(self) #запросили инфо в зависимости от типа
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
            "Привет, чем могу помочь?",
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

class CollectShipmentInfoFlow(Step):

    def _generate_date_keyboard(self) -> List[List[Dict[str, Any]]]:
        
        current_date = datetime.today()
        week_after_today = current_date + timedelta(days=7)

        days = []

        while current_date < week_after_today:
            days.append(current_date)
            current_date += timedelta(days=1)

        keyboard = []

        for date in days:
            callback_to = self.current_step_callback(date=f"{date.strftime("%d.%m.%Y")}")
            keyboard.append([{'text' : f"{date.strftime("%a %d.%m.%Y")}", "callback_data" : callback_to}])

        return keyboard

    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)

        shipment = data.get('ship_id')

        flow = QuestionsBundleResolver.get_flow(shipment_id=shipment) #получили набор вопросов пользователю

        for step in flow:
            for question in step:
                if not data.get(f"{question}"):
                    if question.startswith('date_to'): 
                        bot.send_message(
                            f"{step[f"{question}"]}",
                            self.command.settings.chat_id,
                            reply_markup={"inline_keyboard" : self._generate_date_keyboard()}
                        )
                    elif question.startswith('time_to'):
                        bot.send_message(
                            f"{step[f"{question}"]}",
                            self.command.settings.chat_id,
                            reply_markup={"inline_keyboard" : self._generate_date_keyboard()}
                        )
                    else:
                        bot.send_message(
                            f"{step[f"{question}"]}",
                            self.command.settings.chat_id,
                        )
                        self.add_waiting_for(f"{question}")
            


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
            "По вопросам оформления мероприятий:\nКсения ❤️ : +7 (999) 123-45-67", #TODO контакты из БД
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard": keyboard},
            message_id=update.message_id,
        )

