from django.urls import path
from . import views

urlpatterns = [
    # --- ОСНОВНЫЕ ---
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    
    # --- ЗАПИСИ КЛИЕНТА ---
    path('book/<int:training_id>/', views.book_training, name='book_training'),
    path('my-bookings/', views.my_bookings, name='my_bookings'),
    path('cancel/<int:booking_id>/', views.cancel_booking, name='cancel_booking'),
    path('rate/<int:booking_id>/<int:rating>/', views.rate_training, name='rate_training'),
    
    # --- ТРЕНЕР ---
    path('trainer/', views.trainer_dashboard, name='trainer_dashboard'),
    path('trainer/training/<int:training_id>/', views.training_details, name='training_details'),
    path('trainer/booking/<int:booking_id>/<str:new_status>/', views.update_booking_status, name='update_booking_status'),
    path('trainer/training/<int:training_id>/cancel/', views.cancel_training, name='cancel_training'),
    
    # --- ПРОФИЛЬ И АБОНЕМЕНТЫ ---
    path('profile/', views.profile, name='profile'),
    path('buy-subscription/', views.buy_subscription, name='buy_subscription'),
    path('cancel-subscription/', views.cancel_subscription, name='cancel_subscription'),
    path('freeze-subscription/', views.freeze_subscription, name='freeze_subscription'),
    
    # --- РАСПИСАНИЕ ---
    path('schedule/', views.schedule_grid, name='schedule_grid'),
    path('schedule/export/', views.export_schedule_csv, name='export_schedule_csv'),
    
    # --- ДАШБОРД АДМИНА ---
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/export/', views.export_sales_csv, name='export_sales_csv'),
    
    # --- ПУБЛИЧНЫЕ СТРАНИЦЫ ---
    path('tariffs/', views.public_tariffs, name='public_tariffs'),
    path('trainers/', views.trainer_catalog, name='trainer_catalog'),
    path('news/', views.news_list, name='news_list'),
    path('news/<int:news_id>/', views.news_detail, name='news_detail'),
    path('reviews/', views.public_reviews, name='public_reviews'),
    path('lead/', views.create_lead, name='create_lead'),
]