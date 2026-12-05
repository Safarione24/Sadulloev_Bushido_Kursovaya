from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date
from fitness.models import (
    ClientProfile, TrainerProfile, Subscription,
    Training, Booking
)


class Command(BaseCommand):
    help = 'Заполняет базу тестовыми данными'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Удалить старые данные')

    def handle(self, *args, **options):
        if options['reset']:
            self.stdout.write(self.style.WARNING('Удаляем старые тестовые данные...'))
            User.objects.filter(username__in=[
                'trainer1', 'trainer2', 'trainer3',
                'client1', 'client2', 'client3', 'client4', 'client5'
            ]).delete()

        self.stdout.write(self.style.MIGRATE_HEADING('Создание тренеров...'))
        trainers = self._create_trainers()

        self.stdout.write(self.style.MIGRATE_HEADING('Создание клиентов...'))
        clients = self._create_clients()

        self.stdout.write(self.style.MIGRATE_HEADING('Создание абонементов...'))
        self._create_subscriptions(clients)

        self.stdout.write(self.style.MIGRATE_HEADING('Создание тренировок...'))
        trainings = self._create_trainings(trainers)

        self.stdout.write(self.style.MIGRATE_HEADING('Создание записей...'))
        self._create_bookings(clients, trainings)

        self.stdout.write(self.style.SUCCESS(
            '\n✅ База успешно заполнена!\n'
            '\n🔑 Данные для входа:\n'
            '   Тренер:  trainer1 / 12345\n'
            '   Клиент:  client1 / 12345\n'
            '   Клиент:  client2 / 12345\n'
        ))

    def _create_trainers(self):
        trainers_data = [
            {'username': 'trainer1', 'first_name': 'Алексей', 'last_name': 'Смирнов', 'specialization': 'Бокс', 'experience': 8},
            {'username': 'trainer2', 'first_name': 'Мария', 'last_name': 'Иванова', 'specialization': 'Йога', 'experience': 5},
            {'username': 'trainer3', 'first_name': 'Дмитрий', 'last_name': 'Козлов', 'specialization': 'Кроссфит', 'experience': 6},
        ]
        trainers = []
        for data in trainers_data:
            user, created = User.objects.get_or_create(username=data['username'])
            if created:
                user.first_name = data['first_name']
                user.last_name = data['last_name']
                user.email = f"{data['username']}@bushido.ru"
                user.set_password('12345')
                user.save()

            profile, _ = TrainerProfile.objects.get_or_create(
                user=user,
                defaults={
                    'specialization': data['specialization'],
                    'experience': data['experience'],
                }
            )
            trainers.append(profile)
        return trainers

    def _create_clients(self):
        clients_data = [
            {'username': 'client1', 'first_name': 'Иван', 'last_name': 'Петров', 'phone': '+7 (900) 111-22-33'},
            {'username': 'client2', 'first_name': 'Анна', 'last_name': 'Сидорова', 'phone': '+7 (900) 222-33-44'},
            {'username': 'client3', 'first_name': 'Олег', 'last_name': 'Новиков', 'phone': '+7 (900) 333-44-55'},
            {'username': 'client4', 'first_name': 'Екатерина', 'last_name': 'Морозова', 'phone': '+7 (900) 444-55-66'},
            {'username': 'client5', 'first_name': 'Сергей', 'last_name': 'Волков', 'phone': '+7 (900) 555-66-77'},
        ]
        clients = []
        for data in clients_data:
            user, created = User.objects.get_or_create(username=data['username'])
            if created:
                user.first_name = data['first_name']
                user.last_name = data['last_name']
                user.email = f"{data['username']}@mail.ru"
                user.set_password('12345')
                user.save()

            profile, _ = ClientProfile.objects.get_or_create(
                user=user,
                defaults={'phone': data['phone']}
            )
            clients.append(profile)
        return clients

    def _create_subscriptions(self, clients):
        today = timezone.now().date()
        subs_data = [
            {'client': clients[0], 'days': 30, 'sessions': 8},
            {'client': clients[1], 'days': 45, 'sessions': 12},
            {'client': clients[2], 'days': 30, 'sessions': 999},
        ]
        for data in subs_data:
            if not data['client'].has_active_subscription():
                Subscription.objects.create(
                    client=data['client'],
                    start_date=today,
                    end_date=today + timedelta(days=data['days']),
                    sessions_left=data['sessions'],
                    is_active=True,
                )

    def _create_trainings(self, trainers):
        now = timezone.now()
        base = now.replace(hour=0, minute=0, second=0, microsecond=0)
        trainings_data = [
            {'title': 'Утренний бокс', 'trainer': trainers[0], 'days_ahead': 1, 'hour': 8},
            {'title': 'Йога для начинающих', 'trainer': trainers[1], 'days_ahead': 1, 'hour': 10},
            {'title': 'Кроссфит: интенсив', 'trainer': trainers[2], 'days_ahead': 2, 'hour': 19},
            {'title': 'Бокс: спарринги', 'trainer': trainers[0], 'days_ahead': 3, 'hour': 18},
        ]
        trainings = []
        for data in trainings_data:
            start_time = base + timedelta(days=data['days_ahead']) + timedelta(hours=data['hour'])
            training, _ = Training.objects.get_or_create(
                title=data['title'],
                trainer=data['trainer'],
                start_time=start_time,
                defaults={'duration': 60, 'capacity': 15}
            )
            trainings.append(training)
        return trainings

    def _create_bookings(self, clients, trainings):
        bookings_data = [
            {'client': clients[0], 'training': trainings[0]},
            {'client': clients[1], 'training': trainings[0]},
            {'client': clients[2], 'training': trainings[1]},
        ]
        for data in bookings_data:
            Booking.objects.get_or_create(
                client=data['client'],
                training=data['training'],
                defaults={'status': 'CONFIRMED'}
            )