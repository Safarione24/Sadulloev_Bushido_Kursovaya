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
        return f"{self.user.first_name} {self.user.last_name} (Клиент)"

    def has_active_subscription(self):
        return self.subscription_set.filter(
            is_active=True,
            end_date__gte=timezone.now().date(),
            sessions_left__gt=0
        ).exists()

    def get_active_subscription(self):
        return self.subscription_set.filter(
            is_active=True,
            end_date__gte=timezone.now().date(),
            sessions_left__gt=0
        ).order_by('end_date').first()


class TrainerProfile(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, verbose_name="Пользователь")
    specialization = models.CharField(max_length=100, verbose_name="Специализация")
    experience = models.IntegerField(default=0, help_text="Стаж в годах", verbose_name="Стаж")
    description = models.TextField(blank=True, null=True, verbose_name="Описание")

    class Meta:
        verbose_name = "Тренер"
        verbose_name_plural = "Тренеры"

    def __str__(self):
        return f"{self.user.first_name} {self.user.last_name} (Тренер)"


class Subscription(models.Model):
    client = models.ForeignKey(ClientProfile, on_delete=models.CASCADE, verbose_name="Клиент")
    start_date = models.DateField(verbose_name="Дата начала")
    end_date = models.DateField(verbose_name="Дата окончания")
    sessions_left = models.IntegerField(default=0, verbose_name="Осталось тренировок")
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
    sport_type = models.CharField(max_length=20, choices=SPORT_CHOICES, default='boxing', verbose_name="Вид спорта")
    trainer = models.ForeignKey(TrainerProfile, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="Тренер")
    start_time = models.DateTimeField(verbose_name="Время начала")
    duration = models.IntegerField(default=60, help_text="Длительность в минутах", verbose_name="Длительность (мин)")
    capacity = models.IntegerField(default=15, help_text="Максимальное количество мест", verbose_name="Вместимость")
    price = models.DecimalField(max_digits=10, decimal_places=2, default=0.00, verbose_name="Цена (разово)")
    is_cancelled = models.BooleanField(default=False, verbose_name="Отменена")
    cancel_reason = models.TextField(blank=True, null=True, verbose_name="Причина отмены")

    class Meta:
        verbose_name = "Тренировка"
        verbose_name_plural = "Тренировки"

    def __str__(self):
        return f"{self.title} — {self.start_time.strftime('%d.%m.%Y %H:%M')}"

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
    created_at = models.DateTimeField(auto_now_add=True, verbose_name="Дата создания записи")

    class Meta:
        verbose_name = "Запись"
        verbose_name_plural = "Записи"
        unique_together = ('client', 'training')

    def __str__(self):
        return f"{self.client.user.last_name} -> {self.training.title}"