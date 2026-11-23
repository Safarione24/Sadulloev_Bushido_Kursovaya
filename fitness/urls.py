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
    path('profile/', views.profile, name='profile'),
    path('dashboard/', views.admin_dashboard, name='admin_dashboard'),
    path('buy-subscription/', views.buy_subscription, name='buy_subscription'),
    path('approve/<int:request_id>/', views.approve_request, name='approve_request'),
    path('reject/<int:request_id>/', views.reject_request, name='reject_request'),
]