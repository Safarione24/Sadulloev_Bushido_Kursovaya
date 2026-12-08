from django.test import TestCase, Client
from django.contrib.auth.models import User
from django.utils import timezone
from datetime import timedelta
from django.urls import reverse
from .models import (
    ClientProfile, TrainerProfile, Training, Subscription, 
    Booking, Tariff, Gym, GroupProgram, Payment, LeadRequest, Review, News
)

class BaseTestCase(TestCase):
    """Базовый класс для создания общих тестовых данных"""
    def setUp(self):
        # --- ПОЛЬЗОВАТЕЛИ ---
        # Клиент 1
        self.client_user = User.objects.create_user(username='client1', password='pwd12345')
        self.client_profile = ClientProfile.objects.create(user=self.client_user, phone='+79991112233')
        
        # Клиент 2 (для проверки безопасности)
        self.client_user2 = User.objects.create_user(username='client2', password='pwd12345')
        self.client_profile2 = ClientProfile.objects.create(user=self.client_user2)

        # Тренер
        self.trainer_user = User.objects.create_user(username='trainer1', password='pwd12345')
        self.trainer_profile = TrainerProfile.objects.create(user=self.trainer_user, specialization='Бокс')

        # Админ
        self.admin_user = User.objects.create_superuser(username='admin', password='pwd12345', email='admin@test.com')

        # --- СПРАВОЧНИКИ ---
        self.gym = Gym.objects.create(name='Зал 1', capacity=20)
        self.program = GroupProgram.objects.create(name='Бокс PRO', category='Единоборства')
        self.tariff = Tariff.objects.create(
            name='Безлимит 1 мес', period_days=30, price=5000.00, visits_limit=999, time_restriction=''
        )
        self.day_tariff = Tariff.objects.create(
            name='Дневной', period_days=30, price=3000.00, visits_limit=8, time_restriction='до 15:00'
        )

        # --- ТРЕНИРОВКА ---
        self.training = Training.objects.create(
            title='Утренний бокс',
            trainer=self.trainer_profile,
            gym=self.gym,
            program=self.program,
            start_time=timezone.now() + timedelta(days=2),
            end_time=timezone.now() + timedelta(days=2, hours=1, minutes=30),
            capacity=10,
            price=500
        )

        # --- АБОНЕМЕНТ ---
        self.subscription = Subscription.objects.create(
            client=self.client_profile,
            tariff=self.tariff,
            start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=30),
            sessions_left=8,
            is_active=True
        )

        # HTTP-клиенты
        self.client = Client()
        self.trainer_client = Client()
        self.admin_client = Client()

    def login_client(self):
        self.client.login(username='client1', password='pwd12345')

    def login_trainer(self):
        self.trainer_client.login(username='trainer1', password='pwd12345')

    def login_admin(self):
        self.admin_client.login(username='admin', password='pwd12345')


class ClientLogicTests(BaseTestCase):
    """Тесты для клиента (запись, отмена, оплата, заморозка)"""

    def test_successful_booking(self):
        """Успешная запись: списание занятия и создание Booking"""
        self.login_client()
        response = self.client.get(reverse('book_training', args=[self.training.id]))
        
        self.assertEqual(response.status_code, 302) # Редирект на главную
        self.assertTrue(Booking.objects.filter(client=self.client_profile, training=self.training).exists())
        
        self.subscription.refresh_from_db()
        self.assertEqual(self.subscription.sessions_left, 7) # Списано 1 занятие

    def test_booking_without_subscription(self):
        """Запрет записи без абонемента"""
        self.login_client()
        self.subscription.is_active = False
        self.subscription.save()

        self.client.get(reverse('book_training', args=[self.training.id]))
        self.assertFalse(Booking.objects.filter(client=self.client_profile, training=self.training).exists())

    def test_time_overlap_restriction(self):
        """Запрет на запись на две тренировки в одно время"""
        self.login_client()
        # Первая запись
        Booking.objects.create(client=self.client_profile, training=self.training, status='CONFIRMED')
        
        # Создаем вторую тренировку в то же время
        overlapping = Training.objects.create(
            title='Параллельная тренировка',
            trainer=self.trainer_profile,
            start_time=self.training.start_time,
            end_time=self.training.end_time,
            capacity=10
        )
        
        self.client.get(reverse('book_training', args=[overlapping.id]))
        self.assertFalse(Booking.objects.filter(client=self.client_profile, training=overlapping).exists())

    def test_day_tariff_time_restriction(self):
        """Запрет записи на вечернюю тренировку с дневным тарифом"""
        self.login_client()
        self.subscription.tariff = self.day_tariff
        self.subscription.save()

        # Создаем тренировку на 18:00
        evening_start = timezone.now().replace(hour=18, minute=0, second=0, microsecond=0) + timedelta(days=2)
        evening_training = Training.objects.create(
            title='Вечерняя йога',
            trainer=self.trainer_profile,
            start_time=evening_start,
            end_time=evening_start + timedelta(hours=1),
            capacity=10
        )

        self.client.get(reverse('book_training', args=[evening_training.id]))
        self.assertFalse(Booking.objects.filter(client=self.client_profile, training=evening_training).exists())

    def test_cancel_booking_return_session(self):
        """Отмена записи (более чем за 2 часа) возвращает занятие"""
        self.login_client()
        booking = Booking.objects.create(client=self.client_profile, training=self.training, status='CONFIRMED')
        self.subscription.sessions_left = 7
        self.subscription.save()

        self.client.get(reverse('cancel_booking', args=[booking.id]))
        
        booking.refresh_from_db()
        self.subscription.refresh_from_db()
        self.assertEqual(booking.status, 'CANCELLED')
        self.assertEqual(self.subscription.sessions_left, 8) # Занятие вернулось

    def test_cancel_booking_too_late(self):
        """Отмена менее чем за 2 часа не возвращает занятие и не отменяет запись"""
        self.login_client()
        # Тренировка через 1 час
        self.training.start_time = timezone.now() + timedelta(hours=1)
        self.training.save()

        booking = Booking.objects.create(client=self.client_profile, training=self.training, status='CONFIRMED')
        self.subscription.sessions_left = 7
        self.subscription.save()

        self.client.get(reverse('cancel_booking', args=[booking.id]))
        
        booking.refresh_from_db()
        self.subscription.refresh_from_db()
        self.assertEqual(booking.status, 'CONFIRMED') # Не отменилась
        self.assertEqual(self.subscription.sessions_left, 7) # Занятие сгорело

    def test_buy_subscription_creates_payment(self):
        """Покупка абонемента создает запись в Payment и Subscription"""
        self.login_client()
        # Отключаем старый абонемент, чтобы купить новый
        self.subscription.is_active = False
        self.subscription.save()

        response = self.client.post(reverse('buy_subscription'), {'tariff_id': self.tariff.id})
        
        self.assertEqual(response.status_code, 302)
        self.assertTrue(Subscription.objects.filter(client=self.client_profile, tariff=self.tariff, is_active=True).exists())
        self.assertTrue(Payment.objects.filter(client=self.client_profile, amount=self.tariff.price).exists())

    def test_freeze_subscription(self):
        """Заморозка абонемента скрывает его из активных"""
        self.login_client()
        response = self.client.post(reverse('freeze_subscription'), {'days': 7})
        
        self.assertEqual(response.status_code, 302)
        self.subscription.refresh_from_db()
        self.assertIsNotNone(self.subscription.frozen_until)
        # Проверяем, что теперь он не считается активным
        self.assertFalse(self.client_profile.has_active_subscription())


class SecurityTests(BaseTestCase):
    """Тесты безопасности (защита от чужих действий)"""

    def test_cannot_cancel_foreign_booking(self):
        """Клиент 1 не может отменить запись Клиента 2"""
        self.login_client()
        # Создаем запись для ВТОРОГО клиента
        booking = Booking.objects.create(client=self.client_profile2, training=self.training, status='CONFIRMED')
        
        response = self.client.get(reverse('cancel_booking', args=[booking.id]))
        
        booking.refresh_from_db()
        self.assertEqual(booking.status, 'CONFIRMED') # Статус не изменился

    def test_anonymous_cannot_book(self):
        """Неавторизованный пользователь не может записаться"""
        response = self.client.get(reverse('book_training', args=[self.training.id]))
        # Должен быть редирект на страницу логина
        self.assertEqual(response.status_code, 302)
        self.assertIn('/accounts/login/', response.url)

    def test_client_cannot_access_trainer_dashboard(self):
        """Клиент не может зайти в кабинет тренера"""
        self.login_client()
        response = self.client.get(reverse('trainer_dashboard'))
        self.assertEqual(response.status_code, 302) # Редирект

    def test_client_cannot_access_admin_dashboard(self):
        """Клиент не может зайти в дашборд админа"""
        self.login_client()
        response = self.client.get(reverse('admin_dashboard'))
        self.assertEqual(response.status_code, 302) # Редирект


class TrainerAndAdminTests(BaseTestCase):
    """Тесты для тренеров и администраторов"""

    def test_trainer_can_change_status(self):
        """Тренер может отметить клиента как 'Пришел'"""
        self.login_trainer()
        booking = Booking.objects.create(client=self.client_profile, training=self.training, status='CONFIRMED')
        
        response = self.trainer_client.get(reverse('update_booking_status', args=[booking.id, 'ATTENDED']))
        
        booking.refresh_from_db()
        self.assertEqual(booking.status, 'ATTENDED')

    def test_cancel_training_refunds_everyone(self):
        """Отмена тренировки тренером возвращает занятия всем клиентам"""
        self.login_trainer()
        # Записываем двух клиентов
        b1 = Booking.objects.create(client=self.client_profile, training=self.training, status='CONFIRMED')
        b2 = Booking.objects.create(client=self.client_profile2, training=self.training, status='CONFIRMED')
        
        # Даем второму абонемент
        sub2 = Subscription.objects.create(
            client=self.client_profile2, start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=30), sessions_left=5, is_active=True
        )
        # Имитируем, что они потратили по 1 занятию
        self.subscription.sessions_left = 7
        self.subscription.save()
        sub2.sessions_left = 4
        sub2.save()

        # Тренер отменяет тренировку
        response = self.trainer_client.post(reverse('cancel_training', args=[self.training.id]), {'reason': 'Болезнь'})
        
        self.training.refresh_from_db()
        b1.refresh_from_db()
        b2.refresh_from_db()
        self.subscription.refresh_from_db()
        sub2.refresh_from_db()

        self.assertTrue(self.training.is_cancelled)
        self.assertEqual(self.training.cancel_reason, 'Болезнь')
        self.assertEqual(b1.status, 'CANCELLED')
        self.assertEqual(b2.status, 'CANCELLED')
        self.assertEqual(self.subscription.sessions_left, 8) # Вернулось
        self.assertEqual(sub2.sessions_left, 5) # Вернулось

    def test_admin_can_export_csv(self):
        """Админ может выгрузить отчет в CSV (проверка кода ответа)"""
        self.login_admin()
        response = self.admin_client.get(reverse('export_sales_csv'))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response['Content-Type'], 'text/csv; charset=utf-8-sig')

    def test_public_lead_creation(self):
        """Публичная форма заявки создает LeadRequest"""
        response = self.client.post(reverse('create_lead'), {
            'name': 'Гость',
            'phone': '+79990000000',
            'type': 'GUEST'
        })
        self.assertEqual(response.status_code, 302)
        self.assertTrue(LeadRequest.objects.filter(name='Гость', phone='+79990000000').exists())