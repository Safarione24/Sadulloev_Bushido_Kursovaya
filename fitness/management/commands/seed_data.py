from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date, datetime
import random
from fitness.models import (
    ClientProfile, TrainerProfile, Subscription, Tariff, Gym, GroupProgram,
    Training, Booking, Payment, Review, News
)


class Command(BaseCommand):
    help = 'Генерация реалистичных данных (100 клиентов, график по месяцам)'

    def add_arguments(self, parser):
        parser.add_argument('--reset', action='store_true', help='Удалить старые данные')

    def handle(self, *args, **options):
        if options['reset']:
            self.stdout.write(self.style.WARNING('Очистка...'))
            User.objects.exclude(username='admin').delete()
            Training.objects.all().delete()
            Tariff.objects.all().delete()
            Gym.objects.all().delete()
            GroupProgram.objects.all().delete()
            News.objects.all().delete()
            Review.objects.all().delete()
            Payment.objects.all().delete()
            Subscription.objects.all().delete()

        self._create_dictionaries()
        trainers = self._create_trainers()
        self._create_clients_and_sales()
        trainings = self._create_schedule(trainers)
        self._create_bookings(trainings)
        self._create_news_and_reviews()

        self.stdout.write(self.style.SUCCESS('✅ База наполнена! Доход распределен по месяцам!'))

    def _create_dictionaries(self):
        self.tariffs = [
            Tariff.objects.create(name='Разовое посещение', period_days=1, price=700, visits_limit=1),
            Tariff.objects.create(name='Дневной (до 16:00)', period_days=30, price=2900, visits_limit=10, time_restriction='до 16:00'),
            Tariff.objects.create(name='Студенческий (безлимит)', period_days=30, price=3200, visits_limit=999),
            Tariff.objects.create(name='Безлимит на 1 месяц', period_days=30, price=5500, visits_limit=999),
            Tariff.objects.create(name='Безлимит на 6 месяцев', period_days=180, price=28000, visits_limit=999),
            Tariff.objects.create(name='Годовой VIP', period_days=365, price=45000, visits_limit=999),
        ]

        self.gyms = [
            Gym.objects.create(name='Зал единоборств', capacity=20),
            Gym.objects.create(name='Студия йоги', capacity=15),
            Gym.objects.create(name='Кроссфит-зона', capacity=25),
            Gym.objects.create(name='Танцевальная студия', capacity=20),
        ]

        self.programs = [
            GroupProgram.objects.create(name='Бокс PRO', category='Единоборства'),
            GroupProgram.objects.create(name='Йога: Баланс', category='Растяжка'),
            GroupProgram.objects.create(name='Кроссфит', category='Функциональный'),
            GroupProgram.objects.create(name='Zumba', category='Танцы'),
            GroupProgram.objects.create(name='Стретчинг', category='Растяжка'),
        ]

    def _create_trainers(self):
        data = [
            ('trainer1', 'Алексей', 'Смирнов', [self.programs[0]]),
            ('trainer2', 'Мария', 'Иванова', [self.programs[1], self.programs[4]]),
            ('trainer3', 'Дмитрий', 'Козлов', [self.programs[2]]),
            ('trainer4', 'Анна', 'Смирнова', [self.programs[3]]),
            ('trainer5', 'Екатерина', 'Волкова', [self.programs[4]]),
        ]
        trainers = []
        for u, f, l, progs in data:
            user, _ = User.objects.get_or_create(username=u)
            user.first_name, user.last_name = f, l
            user.set_password('12345')
            user.save()
            profile, _ = TrainerProfile.objects.get_or_create(user=user, defaults={'specialization': 'Тренер', 'experience': 5})
            profile.programs = progs
            trainers.append(profile)
        return trainers

    def _create_clients_and_sales(self):
        clients = []
        for i in range(1, 101): # 100 клиентов
            u = f'client{i}'
            user, _ = User.objects.get_or_create(username=u)
            user.first_name, user.last_name = f'Имя{i}', f'Фамилия{i}'
            user.set_password('12345')
            user.save()
            profile, _ = ClientProfile.objects.get_or_create(user=user, defaults={'phone': f'+7999000{i:03d}'})
            clients.append(profile)

        # Цикл по месяцам 2026 года
        for month in range(1, 13):
            sales_count = random.randint(30, 40) # Кол-во покупок в месяц
            
            for _ in range(sales_count):
                client = random.choice(clients)
                tariff = random.choices(
                    self.tariffs, 
                    weights=[10, 20, 30, 25, 10, 5], 
                    k=1
                )[0]
                
                day = random.randint(1, 28)
                start_date = date(2026, month, day)
                
                sub = Subscription.objects.create(
                    client=client, tariff=tariff, start_date=start_date,
                    end_date=start_date + timedelta(days=tariff.period_days),
                    sessions_left=tariff.visits_limit if tariff.visits_limit else 999,
                    is_active=True, price=tariff.price
                )
                
                # Создаем платеж с той же датой, что и покупка!
                Payment.objects.create(
                    client=client, subscription=sub, amount=tariff.price, 
                    status='SUCCESS', 
                    payment_date=timezone.make_aware(datetime(2026, month, day, 12, 0))
                )

    def _create_schedule(self, trainers):
        start_date = date(2026, 12, 1)
        end_date = date(2027, 12, 31)
        trainings = []
        current_date = start_date

        while current_date <= end_date:
            slots_count = random.randint(2, 4) if current_date.weekday() == 6 else random.randint(4, 7)
            available_hours = [8, 10, 12, 15, 18, 19, 20]
            chosen_hours = random.sample(available_hours, k=slots_count)
            
            for hour in chosen_hours:
                trainer = random.choice(trainers)
                program = random.choice(trainer.programs)
                
                if 'Йога' in program.name or 'Стретчинг' in program.name:
                    gym = self.gyms[1]
                elif 'Бокс' in program.name:
                    gym = self.gyms[0]
                elif 'Zumba' in program.name:
                    gym = self.gyms[3]
                else:
                    gym = self.gyms[2]

                start_time = timezone.make_aware(datetime(current_date.year, current_date.month, current_date.day, hour, 0))
                end_time = start_time + timedelta(minutes=60)

                tr = Training.objects.create(
                    title=program.name, program=program, gym=gym, trainer=trainer,
                    start_time=start_time, end_time=end_time, capacity=gym.capacity, price=700
                )
                trainings.append(tr)
            current_date += timedelta(days=1)
        return trainings

    def _create_bookings(self, trainings):
        clients = list(ClientProfile.objects.all())
        now = timezone.now()
        future_trainings = [t for t in trainings if t.start_time > now]
        
        for t in future_trainings[:200]:
            booked_count = random.randint(1, t.capacity)
            lucky_clients = random.sample(clients, k=min(booked_count, len(clients)))
            for client in lucky_clients:
                sub = client.get_active_subscription()
                if sub and sub.sessions_left > 0:
                    _, created = Booking.objects.get_or_create(
                        client=client, training=t, defaults={'status': 'CONFIRMED'}
                    )
                    if created:
                        sub.sessions_left -= 1
                        sub.save()

    def _create_news_and_reviews(self):
        News.objects.create(title='Открытие нового зала!', text='Теперь у нас еще больше места.')
        clients = list(ClientProfile.objects.all())
        for i in range(min(5, len(clients))):
            Review.objects.create(client=clients[i], rating=5, text='Отличный клуб, рекомендую!', is_published=True)