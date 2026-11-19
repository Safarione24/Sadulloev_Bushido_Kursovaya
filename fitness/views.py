from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from .models import Training, Booking, ClientProfile, Subscription
from .forms import CustomUserCreationForm
from .models import Training, Booking, ClientProfile, Subscription, TrainerProfile

# 1. Главная страница (список тренировок)
def home(request):
    # Берем все тренировки, сортируем по времени (сначала ближайшие)
    trainings = Training.objects.all().order_by('start_time')
    return render(request, 'fitness/home.html', {'trainings': trainings})

# 2. Регистрация
def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.first_name = form.cleaned_data['first_name']
            user.last_name = form.cleaned_data['last_name']
            user.email = form.cleaned_data['email']
            user.save()
            
            # Создаем профиль клиента и привязываем телефон
            ClientProfile.objects.create(
                user=user,
                phone=form.cleaned_data['phone']
            )
            login(request, user)  # Сразу авторизуем
            messages.success(request, 'Регистрация прошла успешно!')
            return redirect('home')
    else:
        form = CustomUserCreationForm()
    return render(request, 'fitness/register.html', {'form': form})

# 3. Запись на тренировку
@login_required
def book_training(request, training_id):
    training = get_object_or_404(Training, id=training_id)
    
    # Проверяем, есть ли у пользователя профиль клиента
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        messages.error(request, 'Вы не являетесь клиентом фитнес-центра.')
        return redirect('home')

    # Проверяем, не записан ли уже
    if Booking.objects.filter(client=client, training=training).exists():
        messages.warning(request, 'Вы уже записаны на эту тренировку!')
        return redirect('home')

    # Проверяем, есть ли свободные места
    if Booking.objects.filter(training=training, status__in=['PENDING', 'CONFIRMED']).count() >= training.capacity:
        messages.error(request, 'Мест нет!')
        return redirect('home')

    # Создаем запись
    Booking.objects.create(client=client, training=training, status='CONFIRMED')
    messages.success(request, f'Вы записаны на {training.title}!')
    return redirect('home')

# 4. Мои записи (личный кабинет)
@login_required
def my_bookings(request):
    try:
        client = request.user.clientprofile
        bookings = Booking.objects.filter(client=client).order_by('-created_at')
    except ClientProfile.DoesNotExist:
        bookings = []
    return render(request, 'fitness/my_bookings.html', {'bookings': bookings})


# --- КАБИНЕТ ТРЕНЕРА ---

@login_required
def trainer_dashboard(request):
    # Проверяем, является ли пользователь тренером
    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        messages.error(request, 'У вас нет прав тренера.')
        return redirect('home')

    # Берем все тренировки этого тренера
    trainings = Training.objects.filter(trainer=trainer).order_by('start_time')
    
    # Считаем, сколько человек записалось на каждую
    # (мы передадим это в шаблон, чтобы тренер видел загрузку)
    return render(request, 'fitness/trainer_dashboard.html', {
        'trainer': trainer,
        'trainings': trainings
    })

@login_required
def training_details(request, training_id):
    # Страница конкретной тренировки для тренера (кто записался)
    training = get_object_or_404(Training, id=training_id)
    
    # Проверка безопасности: тренер видит только свои тренировки
    if training.trainer != request.user.trainerprofile:
        messages.error(request, 'Это не ваша тренировка.')
        return redirect('trainer_dashboard')

    # Получаем все записи на эту тренировку
    bookings = Booking.objects.filter(training=training).exclude(status='CANCELLED')
    
    return render(request, 'fitness/training_details.html', {
        'training': training,
        'bookings': bookings
    })