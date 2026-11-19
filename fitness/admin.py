from django.contrib import admin
from .models import ClientProfile, TrainerProfile, Subscription, Training, Booking
# Register your models here.

admin.site.register(ClientProfile)
admin.site.register(TrainerProfile)
admin.site.register(Subscription)
admin.site.register(Training)
admin.site.register(Booking)