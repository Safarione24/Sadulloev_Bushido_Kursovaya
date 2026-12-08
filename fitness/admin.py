from django.contrib import admin
from django.http import HttpResponse
from django.utils.html import format_html
import csv
from .models import (
    ClientProfile, TrainerProfile, Subscription, Training, Booking,
    Tariff, Gym, GroupProgram, Payment, LeadRequest, Review, News
)

admin.site.site_header = "Бушидо | CRM Система"
admin.site.site_title = "Бушидо Админ"
admin.site.index_title = "Управление фитнес-клубом"

@admin.register(ClientProfile)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'birth_date')
    search_fields = ('user__username', 'user__last_name', 'phone')
    list_per_page = 15
    list_filter = ('birth_date',)

@admin.register(TrainerProfile)
class TrainerAdmin(admin.ModelAdmin):
    list_display = ('user', 'specialization', 'experience')
    search_fields = ('user__last_name', 'specialization')
    list_per_page = 15
    list_filter = ('specialization',)

@admin.register(Tariff)
class TariffAdmin(admin.ModelAdmin):
    list_display = ('name', 'period_days', 'price', 'visits_limit')
    search_fields = ('name',)
    list_filter = ('period_days',)

@admin.register(Gym)
class GymAdmin(admin.ModelAdmin):
    list_display = ('name', 'capacity')
    search_fields = ('name',)

@admin.register(GroupProgram)
class GroupProgramAdmin(admin.ModelAdmin):
    list_display = ('name', 'category')
    search_fields = ('name', 'category')
    list_filter = ('category',)

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('client', 'tariff', 'start_date', 'end_date', 'sessions_left', 'price', 'is_active')
    search_fields = ('client__user__last_name', 'tariff__name')
    list_filter = ('is_active', 'start_date', 'tariff')
    list_per_page = 20
    actions = ['export_to_csv']

    @admin.action(description='📥 Экспорт в Excel (CSV)')
    def export_to_csv(self, request, queryset):
        response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        response['Content-Disposition'] = 'attachment; filename="subscriptions.csv"'
        writer = csv.writer(response, delimiter=';')
        writer.writerow(['Клиент', 'Телефон', 'Тариф', 'Начало', 'Конец', 'Остаток', 'Стоимость', 'Активен'])
        for sub in queryset:
            writer.writerow([
                f"{sub.client.user.last_name} {sub.client.user.first_name}", sub.client.phone or '—',
                sub.tariff.name if sub.tariff else '—',
                sub.start_date.strftime('%d.%m.%Y'), sub.end_date.strftime('%d.%m.%Y'),
                sub.sessions_left, sub.price, 'Да' if sub.is_active else 'Нет'
            ])
        return response

@admin.register(Training)
class TrainingAdmin(admin.ModelAdmin):
    list_display = ('title', 'sport_type', 'trainer', 'gym', 'start_time', 'is_cancelled')
    search_fields = ('title', 'trainer__user__last_name')
    list_filter = ('trainer', 'gym', 'sport_type', 'is_cancelled')
    list_per_page = 20
    date_hierarchy = 'start_time' # Удобная навигация по датам

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('client', 'training', 'status', 'rating', 'created_at')
    search_fields = ('client__user__last_name', 'training__title')
    list_filter = ('status', 'rating', 'created_at')
    list_per_page = 20

@admin.register(Payment)
class PaymentAdmin(admin.ModelAdmin):
    list_display = ('client', 'amount', 'purpose', 'method', 'status', 'payment_date')
    search_fields = ('client__user__last_name',)
    list_filter = ('status', 'method', 'purpose', 'payment_date')
    list_per_page = 20
    actions = ['export_payments']

    @admin.action(description='📥 Экспорт платежей в CSV')
    def export_payments(self, request, queryset):
        response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
        response['Content-Disposition'] = 'attachment; filename="payments.csv"'
        writer = csv.writer(response, delimiter=';')
        writer.writerow(['Клиент', 'Сумма', 'Назначение', 'Способ', 'Статус', 'Дата'])
        for p in queryset:
            writer.writerow([
                f"{p.client.user.last_name} {p.client.user.first_name}", p.amount,
                p.get_purpose_display(), p.get_method_display(), p.get_status_display(),
                p.payment_date.strftime('%d.%m.%Y %H:%M')
            ])
        return response

@admin.register(LeadRequest)
class LeadRequestAdmin(admin.ModelAdmin):
    list_display = ('name', 'phone', 'request_type', 'status', 'created_at')
    search_fields = ('name', 'phone')
    list_filter = ('status', 'request_type')
    list_per_page = 20

@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ('client', 'rating', 'is_published', 'created_at')
    search_fields = ('client__user__last_name',)
    list_filter = ('is_published', 'rating')
    list_per_page = 20

@admin.register(News)
class NewsAdmin(admin.ModelAdmin):
    list_display = ('title', 'published_at')
    search_fields = ('title',)
    date_hierarchy = 'published_at'