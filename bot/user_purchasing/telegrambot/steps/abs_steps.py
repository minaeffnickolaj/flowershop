from abc import ABC, abstractmethod
from typing import Any
from django_telegram_app.bot import bot
from django_telegram_app.bot.base import Step, TelegramUpdate

from purchasing.services import PlaceholderServiceLayer

class ItemSelectionStep(Step, ABC):
    """Абстрактный шаг для выбора одного элемента из списка."""
    
    @abstractmethod
    def get_items(self) -> list:
        """
        Возвращает список элементов.
        Каждый элемент — словарь с ключами:
            - 'id'  (идентификатор)
            - 'text' (текст кнопки)
        """
        pass
    
    @abstractmethod
    def get_header(self) -> str:
        """Возвращает заголовок сообщения."""
        pass
    
    def get_empty_message(self) -> str:
        """Сообщение, если список пуст."""
        return "Нет доступных элементов."
    
    def get_item_callback_data(self, item: dict, original_data: dict) -> str:
        """
        Формирует callback_data для кнопки конкретного элемента.
        По умолчанию передаёт item_id.
        """
        return self.next_step_callback(original_data=original_data, item_id=item['id'])
    
    def get_back_callback(self, original_data: dict) -> str:
        """Возвращает callback для кнопки 'Назад'."""
        return self.previous_step_callback(steps_back=1, original_data=original_data)
    
    def handle(self, update: TelegramUpdate):
        data = self.get_callback_data(update)
        items = self.get_items()
        header = self.get_header()
        keyboard = []
        
        if items:
            for item in items:
                callback_data = self.get_item_callback_data(item, data)
                button_text = item.get('text', str(item.get('id', '?')))
                keyboard.append([{"text": button_text, "callback_data": callback_data}])
            keyboard.append([{"text": "Назад", "callback_data": self.get_back_callback(data)}])
        else:
            header = self.get_empty_message()
            keyboard.append([{"text": "Назад", "callback_data": self.get_back_callback(data)}])
        
        bot.send_message(
            header,
            self.command.settings.chat_id,
            reply_markup={"inline_keyboard": keyboard},
            message_id=update.message_id,
        )

class TemplatesResolver:
    @staticmethod
    def get(placeholder : str, def_msg : str) -> str:
        template = PlaceholderServiceLayer.get(placeholder)
        if template:
            return template.template
        return def_msg