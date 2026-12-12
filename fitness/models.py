from datetime import timedelta

from django.db import models
from django.contrib.auth.models import User
from django.utils import timezone


class ClientProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name="Пользователь")
    phone = models.CharField(max_length=20, blank=True, null=True, verbose_name="Телефон")
    birth_date = models.DateField(blank=True, null=True, verbose_name="Дата рождения")

    class Meta:
        verbose_name = "Клиент"
        verbose_name_plural = "Клиенты"

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name}"

    def has_active_subscription(self):
        return self.subscription_set.filter(
            is_active=True,
            end_date__gte=timezone.now().date(),
            sessions_left__gt=0
        ).exclude(frozen_until__gte=timezone.now().date()).exists()

    def get_active_subscription(self):
        return self.subscription_set.filter(
            is_active=True,
            end_date__gte=timezone.now().date(),
            sessions_left__gt=0
        ).exclude(frozen_until__gte=timezone.now().date()).order_by('end_date').first()


class TrainerProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name="Пользователь")
    specialization = models.CharField(max_length=100, verbose_name="Специализация")
    experience = models.IntegerField(default=0, help_text="Стаж в годах", verbose_name="Стаж")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")

    class Meta:
        verbose_name = "Тренер"
        verbose_name_plural = "Тренеры"

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name}"


class Tariff(models.Model):
    name = models.CharField(max_length=100, verbose_name="Название тарифа")
    period_days = models.IntegerField(verbose_name="Период действия (дней)")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Цена")
    visits_limit = models.IntegerField(null=True, blank=True, verbose_name="Лимит посещений (пусто = безлимит)")
    time_restriction = models.CharField(max_length=50, blank=True, null=True, verbose_name="Ограничение по времени (напр., 'до 15:00')")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")

    class Meta:
        verbose_name = "Тариф"
        verbose_name_plural = "Тарифы"

    def __str__(self):
        return self.name


class Gym(models.Model):
    name = models.CharField(max_length=100, verbose_name="Название зала")
    capacity = models.IntegerField(default=15, verbose_name="Вместимость")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")

    class Meta:
        verbose_name = "Зал"
        verbose_name_plural = "Залы"

    def __str__(self):
        return self.name


class GroupProgram(models.Model):
    name = models.CharField(max_length=100, verbose_name="Название программы")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")
    category = models.CharField(max_length=50, verbose_name="Категория")

    class Meta:
        verbose_name = "Групповая программа"
        verbose_name_plural = "Групповые программы"

    def __str__(self):
        return self.name


class Subscription(models.Model):
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, verbose_name="Клиент")
    tariff = models.ForeignKey(Tariff, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Тариф")
    start_date = models.DateField(verbose_name="Дата начала")
    end_date = models.DateField(verbose_name="Дата окончания")
    sessions_left = models.IntegerField(default=0, verbose_name="Осталось тренировок")
    frozen_until = models.DateField(null=True, blank=True, verbose_name="Заморожен до")
    is_active = models.BooleanField(default=True, verbose_name="Активен")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, verbose_name="Стоимость")

    class Meta:
        verbose_name = "Абонемент"
        verbose_name_plural = "Абонементы"

    def __str__(self):
        return f"Абонемент {self.client.user.last_name} (до {self.end_date})"

    def save(self, *args, **kwargs):
        if self.end_date < timezone.now().date():
            self.is_active = False
        super().save(*args, **kwargs)


class Training(models.Model):
    SPORT_CHOICES = [
        ('boxing', 'Бокс'),
        ('yoga', 'Йога'),
        ('crossfit', 'Кроссфит'),
        ('stretching', 'Растяжка'),
        ('functional', 'Функциональный тренинг'),
    ]

    title = models.CharField(max_length=200, verbose_name="Название")
    sport_type = models.CharField(max_length=20, choices=SPORT_CHOICES, default='boxing', verbose_name="Вид спорта (по умолчанию)")
    program = models.ForeignKey(GroupProgram, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Программа")
    gym = models.ForeignKey(Gym, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Зал")
    trainer = models.ForeignKey(TrainerProfile, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Тренер")

    start_time = models.DateTimeField(verbose_name="Время начала")
    end_time = models.DateTimeField(verbose_name="Время окончания")
    capacity = models.IntegerField(default=15, verbose_name="Вместимость")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, verbose_name="Цена (разово)")
    is_cancelled = models.BooleanField(default=False, verbose_name="Отменена")
    cancel_reason = models.TextField(blank=True, null=True, verbose_name="Причина отмены")

    class Meta:
        verbose_name = "Тренировка"
        verbose_name_plural = "Тренировки"

    def __str__(self):
        return f"{self.title} — {self.start_time.strftime('%d.%m.%Y %H:%M')}"

    @property
    def duration(self):
        if self.end_time and self.start_time:
            return int((self.end_time - self.start_time).total_seconds() / 60)
        return 60

    @property
    def time_range(self):
        return f"{self.start_time.strftime('%H:%M')} - {self.end_time.strftime('%H:%M')}"

    def booked_count(self):
        return self.booking_set.filter(status__in=['PENDING', 'CONFIRMED']).count()

    def free_seats(self):
        return max(0, self.capacity - self.booked_count())

    def is_full(self):
        return self.free_seats() == 0


class Booking(models.Model):
    STATUS_CHOICES = [
        ('PENDING', 'Ожидает подтверждения'),
        ('CONFIRMED', 'Подтверждена'),
        ('CANCELLED', 'Отменена'),
        ('ATTENDED', 'Посещена'),
        ('MISSED', 'Пропущена'),
    ]

    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, verbose_name="Клиент")
    training = models.ForeignKey(Training, on_delete=models.CASCADE, verbose_name="Тренировка")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='PENDING', verbose_name="Статус")
    rating = models.IntegerField(null=True, blank=True, choices=[(i, str(i)) for i in range(1, 6)], verbose_name="Оценка")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания записи")

    class Meta:
        verbose_name = "Запись"
        verbose_name_plural = "Записи"
        unique_together = ('client', 'training')

    def __str__(self):
        return f"{self.client.user.last_name} -> {self.training.title}"

    @property
    def can_cancel(self):
        """Можно ли отменить запись: статус активный и до начала > 2 часов."""
        if self.status not in ['PENDING', 'CONFIRMED']:
            return False
        return (self.training.start_time - timezone.now()) > timedelta(hours=2)

    @property
    def is_past(self):
        return self.training.start_time < timezone.now()


class Payment(models.Model):
    PURPOSE_CHOICES = [
        ('SUBSCRIPTION', 'Абонемент'),
        ('PERSONAL', 'Персональная тренировка'),
        ('GOODS', 'Товар'),
    ]
    METHOD_CHOICES = [
        ('CASH', 'Наличные'),
        ('CARD', 'Карта'),
        ('ONLINE', 'Онлайн'),
    ]
    STATUS_CHOICES = [
        ('PENDING', 'Ожидает'),
        ('SUCCESS', 'Успешно'),
        ('FAILED', 'Ошибка'),
    ]

    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, verbose_name="Клиент")
    subscription = models.ForeignKey(Subscription, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Связанный абонемент")
    amount = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Сумма")

    payment_date = models.DateTimeField(default=timezone.now, verbose_name="Дата платежа")

    method = models.CharField(max_length=20, choices=METHOD_CHOICES, default='CARD', verbose_name="Способ оплаты")
    purpose = models.CharField(max_length=20, choices=PURPOSE_CHOICES, default='SUBSCRIPTION', verbose_name="Назначение")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='SUCCESS', verbose_name="Статус")

    class Meta:
        verbose_name = "Платёж"
        verbose_name_plural = "Платежи"

    def __str__(self):
        return f"Платёж {self.client.user.last_name} на {self.amount} ₽"


class LeadRequest(models.Model):
    TYPE_CHOICES = [
        ('GUEST', 'Гостевая тренировка'),
        ('CALLBACK', 'Обратный звонок'),
    ]
    STATUS_CHOICES = [
        ('NEW', 'Новая'),
        ('DONE', 'Обработана'),
    ]

    name = models.CharField(max_length=100, verbose_name="Имя")
    phone = models.CharField(max_length=20, verbose_name="Телефон")
    request_type = models.CharField(max_length=20, choices=TYPE_CHOICES, default='CALLBACK', verbose_name="Тип заявки")
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default='NEW', verbose_name="Статус")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")

    class Meta:
        verbose_name = "Заявка с сайта"
        verbose_name_plural = "Заявки с сайта"

    def __str__(self):
        return f"Заявка от {self.name} ({self.phone})"


class Review(models.Model):
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, verbose_name="Клиент")
    rating = models.IntegerField(choices=[(i, str(i)) for i in range(1, 6)], verbose_name="Оценка")
    text = models.TextField(verbose_name="Текст отзыва")
    is_published = models.BooleanField(default=False, verbose_name="Опубликован")
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания")

    class Meta:
        verbose_name = "Отзыв"
        verbose_name_plural = "Отзывы"

    def __str__(self):
        return f"Отзыв от {self.client.user.last_name} ({self.rating}★)"


class News(models.Model):
    title = models.CharField(max_length=200, verbose_name="Заголовок")
    text = models.TextField(verbose_name="Текст")
    published_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата публикации")

    class Meta:
        verbose_name = "Новость"
        verbose_name_plural = "Новости"

    def __str__(self):
        return self.title