from django.contrib import admin
from .models import ClientProfile, TrainerProfile, Subscription, Training, Booking

@admin.register(ClientProfile)
class ClientAdmin(admin.ModelAdmin):
    list_display = ('user', 'phone', 'birth_date')
    search_fields = ('user__username', 'user__last_name', 'phone')

@admin.register(TrainerProfile)
class TrainerAdmin(admin.ModelAdmin):
    list_display = ('user', 'specialization', 'experience')
    search_fields = ('user__last_name', 'specialization')

@admin.register(Subscription)
class SubscriptionAdmin(admin.ModelAdmin):
    list_display = ('client', 'start_date', 'end_date', 'sessions_left', 'price', 'is_active')
    list_filter = ('is_active', 'start_date')
    search_fields = ('client__user__last_name',)

@admin.register(Training)
class TrainingAdmin(admin.ModelAdmin):
    list_display = ('title', 'sport_type', 'trainer', 'start_time', 'capacity', 'booked_count', 'is_cancelled')
    list_filter = ('trainer', 'sport_type', 'is_cancelled', 'start_time')
    search_fields = ('title',)
    ordering = ('-start_time',)

@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ('client', 'training', 'status', 'created_at')
    list_filter = ('status', 'training__trainer')
    search_fields = ('client__user__last_name', 'training__title')