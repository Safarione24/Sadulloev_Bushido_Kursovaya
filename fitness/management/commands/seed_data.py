from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from fitness.models import ClientProfile, TrainerProfile, Subscription, Training, Booking


class Command(BaseCommand):
    help = 'Заполняет базу данными. Всегда актуальные даты!'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Удалить старые данные')

    def handle(self, *args, **options):
        if options['reset']:
            self.stdout.write(self.style.WARNING('Очистка старых данных...'))
            User.objects.filter(username__startswith='trainer').delete()
            User.objects.filter(username__startswith='client').delete()
            Training.objects.all().delete()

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

        self.stdout.write(self.style.SUCCESS('\n✅ База наполнена! Ошибок быть не должно.'))

    def _create_trainers(self):
        data = [
            ('trainer1', 'Алексей', 'Смирнов', 'Бокс', 8),
            ('trainer2', 'Мария', 'Иванова', 'Йога', 5),
            ('trainer3', 'Дмитрий', 'Козлов', 'Кроссфит', 6),
        ]
        trainers = []
        for u, f, l, spec, exp in data:
            user, created = User.objects.get_or_create(username=u)
            if created:
                user.first_name, user.last_name = f, l
                user.set_password('12345')
                user.save()
            profile, _ = TrainerProfile.objects.get_or_create(
                user=user, defaults={'specialization': spec, 'experience': exp}
            )
            trainers.append(profile)
        return trainers

    def _create_clients(self):
        data = [
            ('client1', 'Иван', 'Петров'),
            ('client2', 'Анна', 'Сидорова'),
            ('client3', 'Олег', 'Новиков'),
            ('client4', 'Екатерина', 'Морозова'),
        ]
        clients = []
        for u, f, l in data:
            user, created = User.objects.get_or_create(username=u)
            if created:
                user.first_name, user.last_name = f, l
                user.set_password('12345')
                user.save()
            profile, _ = ClientProfile.objects.get_or_create(user=user)
            clients.append(profile)
        return clients

    def _create_subscriptions(self, clients):
        today = timezone.now().date()
        
        # Разные типы абонементов (для красоты в дашборде)
        subs = [
            (clients[0], 30, 8, 3500.00),   # 8 занятий
            (clients[1], 45, 12, 5000.00),  # 12 занятий
            (clients[2], 30, 999, 7000.00), # Безлимит
            (clients[3], 30, 8, 3500.00),   # 8 занятий
        ]
        for c, days, sess, price in subs:
            Subscription.objects.create(
                client=c, start_date=today, end_date=today + timedelta(days=days),
                sessions_left=sess, is_active=True, price=price
            )

    def _create_trainings(self, trainers):
        now = timezone.now()
        # Создаем тренировки НАЧИНАЯ С ТЕКУЩЕГО МОМЕНТА (чтобы они не исчезли)
        trainings_data = [
            ('Утренний бокс', 'boxing', trainers[0], now + timedelta(hours=2)),
            ('Йога для начинающих', 'yoga', trainers[1], now + timedelta(days=1, hours=10)),
            ('Кроссфит: интенсив', 'crossfit', trainers[2], now + timedelta(days=2, hours=19)),
            ('Бокс: спарринги', 'boxing', trainers[0], now + timedelta(days=3, hours=18)),
            ('Йога: растяжка', 'yoga', trainers[1], now + timedelta(days=4, hours=20)),
        ]
        trainings = []
        for title, stype, trainer, start in trainings_data:
            tr, _ = Training.objects.get_or_create(
                title=title, trainer=trainer, start_time=start,
                defaults={'sport_type': stype, 'duration': 60, 'capacity': 15}
            )
            trainings.append(tr)
        return trainings

    def _create_bookings(self, clients, trainings):
        # Записываем только на будущие
        for i in range(3):
            if i < len(clients) and i < len(trainings):
                Booking.objects.get_or_create(
                    client=clients[i], training=trainings[i], defaults={'status': 'CONFIRMED'}
                )