from django.apps import AppConfig

class PurchasingConfig(AppConfig):
    name = 'purchasing'

    def ready(self) -> None:
        import purchasing.signals