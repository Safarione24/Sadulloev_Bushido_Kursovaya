from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('book/<int:training_id>/', views.book_training, name='book_training'),
    path('my-bookings/', views.my_bookings, name='my_bookings'),
    path('cancel/<int:booking_id>/', views.cancel_booking, name='cancel_booking'),
    path('trainer/', views.trainer_dashboard, name='trainer_dashboard'),
    path('trainer/training/<int:training_id>/', views.training_details, name='training_details'),
    path('trainer/booking/<int:booking_id>/<str:new_status>/', views.update_booking_status, name='update_booking_status'),
    path('trainer/training/<int:training_id>/cancel/', views.cancel_training, name='cancel_training'),
    path('profile/', views.profile, name='profile'),
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('dashboard/export/', views.export_sales_csv, name='export_sales_csv'), # <-- НОВЫЙ
    path('dashboard/delete-orphan/<int:training_id>/', views.delete_orphan_training, name='delete_orphan_training'),
    path('buy-subscription/', views.buy_subscription, name='buy_subscription'),
    path('cancel-subscription/', views.cancel_subscription, name='cancel_subscription'),
]