from django.core.management.base import BaseCommand
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta, date, datetime
import random
from fitness.models import (
    ClientProfile, TrainerProfile, Subscription, Tariff, Gym, GroupProgram,
    Training, Booking, Payment, Review, News
)


def _sport_type(program_name):
    """Вид спорта по названию программы (поле sport_type у Training)."""
    if 'Йога' in program_name:
        return 'yoga'
    if 'Стретчинг' in program_name:
        return 'stretching'
    if 'Бокс' in program_name:
        return 'boxing'
    if 'Каратэ' in program_name or 'Айкидо' in program_name:
        return 'functional'
    return 'crossfit'


class Command(BaseCommand):
    help = 'Генерация данных под реальный прайс-лист клуба'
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

        self.stdout.write('1. Создание справочников...')
        self._create_dictionaries()

        self.stdout.write('2. Создание тренеров...')
        trainers = self._create_trainers()

        self.stdout.write('3. Создание клиентов и продаж...')
        self._create_clients_and_sales()

        self.stdout.write('4. Генерация расписания...')
        trainings = self._create_schedule(trainers)

        self.stdout.write('5. Заполнение записей...')
        self._create_bookings(trainings)

        self.stdout.write('6. Новости и отзывы...')
        self._create_news_and_reviews()

        self.stdout.write(self.style.SUCCESS('✅ Готово! Данные под прайс созданы.'))

    def _create_dictionaries(self):
        # --- ТАРИФЫ (КЛУБНЫЕ КАРТЫ) ---
        self.tariffs = [
            # Дневное
            Tariff.objects.create(name='Дневное: Безлимит (7:00-15:00)', period_days=30, price=2500, visits_limit=999),
            Tariff.objects.create(name='Дневное: 12 посещений (7:00-15:00)', period_days=30, price=2200, visits_limit=12),
            
            # Школьники/Студенты
            Tariff.objects.create(name='Школьники/Студенты (до 16:00)', period_days=30, price=1400, visits_limit=12),
            
            # Полное
            Tariff.objects.create(name='Полное: Безлимит (1 месяц)', period_days=30, price=2800, visits_limit=999),
            Tariff.objects.create(name='Полное: Безлимит (6 месяцев)', period_days=180, price=15500, visits_limit=999),
            
            # Пенсионеры
            Tariff.objects.create(name='Пенсионеры: 12 посещений', period_days=30, price=1200, visits_limit=12),
            Tariff.objects.create(name='Пенсионеры: Безлимит + СПА', period_days=30, price=1800, visits_limit=999),
            
            # Разовое
            Tariff.objects.create(name='Разовое посещение (ФИТНЕС + ТР. ЗАЛ)', period_days=1, price=400, visits_limit=1),
        ]

        # --- ЗАЛЫ ---
        self.gyms = [
            Gym.objects.create(name='Фитнес-зал', capacity=25),
            Gym.objects.create(name='Тренажерный зал', capacity=15),
            Gym.objects.create(name='Зал единоборств (Татами)', capacity=20),
        ]

        # --- ПРОГРАММЫ (СЕКЦИИ) ---
        self.programs = [
            GroupProgram.objects.create(name='Фитнес', category='Общая физподготовка'),
            GroupProgram.objects.create(name='Тренажерный зал', category='Силовая'),
            GroupProgram.objects.create(name='Айкидо', category='Единоборства'),
            GroupProgram.objects.create(name='Бокс с 14 лет', category='Единоборства'),
            GroupProgram.objects.create(name='Бокс с 18 лет', category='Единоборства'),
            GroupProgram.objects.create(name='Каратэ Маугли (5-7 лет)', category='Детское'),
            GroupProgram.objects.create(name='Каратэ', category='Единоборства'),
        ]

    def _create_trainers(self):
        # Тренеры под новые секции
        data = [
            ('trainer1', 'Алексей', 'Смирнов', [self.programs[3], self.programs[4]]), # Бокс
            ('trainer2', 'Мария', 'Иванова', [self.programs[0]]),                     # Фитнес
            ('trainer3', 'Дмитрий', 'Козлов', [self.programs[2]]),                    # Айкидо
            ('trainer4', 'Иван', 'Петров', [self.programs[5], self.programs[6]]),     # Каратэ
            ('trainer5', 'Екатерина', 'Волкова', [self.programs[1]]),                 # Тренажерка
        ]
        trainers = []
        for u, f, l, progs in data:
            user, _ = User.objects.get_or_create(username=u)
            user.first_name, user.last_name = f, l
            user.set_password('12345')
            user.save()
            profile, _ = TrainerProfile.objects.get_or_create(
                user=user, 
                defaults={'specialization': progs[0].category, 'experience': 5}
            )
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

        # Продажи за 3 месяца: прошлый, текущий и следующий
        today = timezone.now().date()
        for offset in (-1, 0, 1):
            month_index = today.year * 12 + today.month - 1 + offset
            year, month_num = divmod(month_index, 12)
            month_num += 1
            sales_count = random.randint(30, 40) 
            
            for _ in range(sales_count):
                client = random.choice(clients)
                # Веса: чаще берут месячные, реже годовые
                tariff = random.choices(
                    self.tariffs, 
                    weights=[20, 15, 10, 30, 5, 5, 5, 10], # Подгоняем под кол-во тарифов (8 шт)
                    k=1
                )[0]
                
                day = random.randint(1, 28)
                start_date = date(year, month_num, day)
                
                sub = Subscription.objects.create(
                    client=client, tariff=tariff, start_date=start_date,
                    end_date=start_date + timedelta(days=tariff.period_days),
                    sessions_left=tariff.visits_limit if tariff.visits_limit else 999,
                    is_active=True, price=tariff.price
                )
                
                Payment.objects.create(
                    client=client, subscription=sub, amount=tariff.price, 
                    status='SUCCESS', 
                    payment_date=timezone.make_aware(datetime(year, month_num, day, 12, 0))
                )

    def _create_schedule(self, trainers):
        start_date = timezone.now().date()
        end_date = start_date + timedelta(days=90)
        
        trainings = []
        current_date = start_date

        while current_date <= end_date:
            # В воскресенье мало тренировок, в будни больше
            slots_count = random.randint(2, 4) if current_date.weekday() == 6 else random.randint(4, 6)
            available_hours = [8, 10, 12, 15, 18, 19]
            chosen_hours = random.sample(available_hours, k=slots_count)
            
            for hour in chosen_hours:
                trainer = random.choice(trainers)
                program = random.choice(trainer.programs)
                
                if 'Йога' in program.name or 'Стретчинг' in program.name:
                    gym = self.gyms[0]
                elif 'Бокс' in program.name or 'Айкидо' in program.name or 'Каратэ' in program.name:
                    gym = self.gyms[2]
                else:
                    gym = self.gyms[1]

                start_time = timezone.make_aware(datetime(current_date.year, current_date.month, current_date.day, hour, 0))
                end_time = start_time + timedelta(minutes=60)

                tr = Training.objects.create(
                    title=program.name, program=program, gym=gym, trainer=trainer,
                    sport_type=_sport_type(program.name),
                    start_time=start_time, end_time=end_time, capacity=gym.capacity, price=400
                )
                trainings.append(tr)
            current_date += timedelta(days=1)
        return trainings

    def _create_bookings(self, trainings):
        clients = list(ClientProfile.objects.all())
        now = timezone.now()
        future_trainings = [t for t in trainings if t.start_time > now]
        
        # Берем только 50 тренировок, чтобы скрипт работал мгновенно
        for t in future_trainings[:50]:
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
        reviews = [
            (5, 'Отличный клуб: тренеры внимательные, залы чистые, расписание удобное.'),
            (4, 'Хорошая база и адекватные цены, но вечером в тренажерном зале бывает тесно.'),
            (3, 'В целом нормально, хотелось бы больше групповых программ по утрам.'),
        ]
        clients = list(ClientProfile.objects.all())
        for client, (rating, text) in zip(clients, reviews):
            Review.objects.create(client=client, rating=rating, text=text, is_published=True)