from django.urls import path
from . import views

urlpatterns = [
    path('', views.home, name='home'),
    path('register/', views.register, name='register'),
    path('book/<int:training_id>/', views.book_training, name='book_training'),
    path('my-bookings/', views.my_bookings, name='my_bookings'),
    path('trainer/', views.trainer_dashboard, name='trainer_dashboard'),
    path('trainer/training/<int:training_id>/', views.training_details, name='training_details'),
]