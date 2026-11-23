from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from fitness.models import ClientProfile, TrainerProfile, Training, Subscription
from datetime import date, timedelta, datetime, timezone

class Command(BaseCommand):
    help = 'Заполняет базу тестовыми данными'

    def handle(self, *args, **kwargs):
        # Создаем тренера
        trainer_user, created = User.objects.get_or_create(
            username='trainer1',
            defaults={'first_name': 'Иван', 'last_name': 'Петров', 'email': 'trainer@bushido.ru'}
        )
        if created:
            trainer_user.set_password('12345')
            trainer_user.save()
            TrainerProfile.objects.create(user=trainer_user, specialization='Бокс', experience=5)

        # Создаем клиента
        client_user, created = User.objects.get_or_create(
            username='client1',
            defaults={'first_name': 'Алексей', 'last_name': 'Смирнов', 'email': 'client@bushido.ru'}
        )
        if created:
            client_user.set_password('12345')
            client_user.save()
            client = ClientProfile.objects.create(user=client_user, phone='+79991234567')
            # Даем ему абонемент
            Subscription.objects.create(
                client=client,
                start_date=date.today(),
                end_date=date.today() + timedelta(days=30),
                sessions_left=10,
                is_active=True
            )

        # Создаем тренировку
        trainer = TrainerProfile.objects.first()
        Training.objects.create(
            title='Утренний бокс',
            trainer=trainer,
            start_time=datetime.now(timezone.utc) + timedelta(days=1),
            duration=60,
            capacity=10,
            price=500
        )
        self.stdout.write(self.style.SUCCESS('База заполнена!'))