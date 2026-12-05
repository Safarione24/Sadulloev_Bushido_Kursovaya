from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from datetime import timedelta
from .models import (
    Training, Booking, ClientProfile, Subscription,
    TrainerProfile
)
from .forms import CustomUserCreationForm


# --- ГЛАВНАЯ ---
def home(request):
    query = request.GET.get('q', '')
    trainer_id = request.GET.get('trainer', '')

    trainings = Training.objects.select_related('trainer__user').filter(
        start_time__gte=timezone.now(),
        is_cancelled=False
    ).order_by('start_time')

    if query:
        trainings = trainings.filter(title__icontains=query)
    if trainer_id:
        trainings = trainings.filter(trainer_id=trainer_id)

    trainers = TrainerProfile.objects.select_related('user').all()
    return render(request, 'fitness/home.html', {
        'trainings': trainings,
        'trainers': trainers,
        'query': query,
        'selected_trainer': trainer_id
    })


# --- РЕГИСТРАЦИЯ ---
def register(request):
    if request.method == 'POST':
        form = CustomUserCreationForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.first_name = form.cleaned_data['first_name']
            user.last_name = form.cleaned_data['last_name']
            user.email = form.cleaned_data['email']
            user.save()
            ClientProfile.objects.create(user=user, phone=form.cleaned_data['phone'])
            login(request, user)
            messages.success(request, 'Регистрация прошла успешно!')
            return redirect('home')
    else:
        form = CustomUserCreationForm()
    return render(request, 'fitness/register.html', {'form': form})


# --- ЗАПИСЬ НА ТРЕНИРОВКУ ---
@login_required
def book_training(request, training_id):
    training = get_object_or_404(Training, id=training_id)

    if training.start_time < timezone.now():
        messages.error(request, 'Нельзя записаться на прошедшую тренировку.')
        return redirect('home')

    if training.is_cancelled:
        messages.error(request, 'Эта тренировка отменена.')
        return redirect('home')

    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        messages.error(request, 'Вы не являетесь клиентом фитнес-центра.')
        return redirect('home')

    if Booking.objects.filter(client=client, training=training).exists():
        messages.warning(request, 'Вы уже записаны на эту тренировку!')
        return redirect('home')

    if training.is_full():
        messages.error(request, 'Мест нет!')
        return redirect('home')

    # --- ПРОВЕРКА НА ПЕРЕСЕЧЕНИЕ ВРЕМЕНИ ---
    new_start = training.start_time
    new_end = new_start + timedelta(minutes=training.duration)

    active_bookings = Booking.objects.filter(
        client=client,
        status__in=['PENDING', 'CONFIRMED'],
        training__start_time__gte=timezone.now()
    ).select_related('training')

    for b in active_bookings:
        b_start = b.training.start_time
        b_end = b_start + timedelta(minutes=b.training.duration)
        
        if new_start < b_end and b_start < new_end:
            messages.error(request, f'Вы уже записаны на тренировку «{b.training.title}» в это же время! Нельзя посещать две тренировки одновременно.')
            return redirect('home')
    # ---------------------------------------

    sub = client.get_active_subscription()
    if not sub:
        messages.error(request, 'У вас нет активного абонемента с оставшимися занятиями.')
        return redirect('home')

    sub.sessions_left -= 1
    if sub.sessions_left == 0:
        sub.is_active = False
    sub.save()

    Booking.objects.create(client=client, training=training, status='CONFIRMED')
    messages.success(request, f'Вы записаны на {training.title}!')
    return redirect('home')


# --- МОИ ЗАПИСИ ---
@login_required
def my_bookings(request):
    try:
        client = request.user.clientprofile
        bookings = Booking.objects.select_related('training__trainer__user').filter(
            client=client
        ).order_by('-training__start_time')
        active_sub = client.get_active_subscription()
    except ClientProfile.DoesNotExist:
        bookings = []
        active_sub = None
        
    return render(request, 'fitness/my_bookings.html', {
        'bookings': bookings,
        'active_sub': active_sub
    })


# --- ОТМЕНА ЗАПИСИ ---
@login_required
def cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)

    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        return redirect('home')

    if booking.client != client:
        messages.error(request, 'Это не ваша запись.')
        return redirect('my_bookings')

    if booking.status not in ['PENDING', 'CONFIRMED']:
        messages.warning(request, 'Эту запись нельзя отменить.')
        return redirect('my_bookings')

    # Ограничение: нельзя отменить менее чем за 2 часа
    time_until_training = booking.training.start_time - timezone.now()
    if time_until_training < timedelta(hours=2):
        messages.error(request, 'Отмена невозможна: до начала тренировки осталось менее 2 часов.')
        return redirect('my_bookings')

    sub = client.get_active_subscription()
    if sub:
        sub.sessions_left += 1
        sub.is_active = True
        sub.save()

    booking.status = 'CANCELLED'
    booking.save()
    messages.success(request, 'Запись отменена, занятие возвращено на абонемент.')
    return redirect('my_bookings')


# --- КАБИНЕТ ТРЕНЕРА ---
@login_required
def trainer_dashboard(request):
    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        messages.error(request, 'У вас нет прав тренера.')
        return redirect('home')

    trainings = Training.objects.filter(
        trainer=trainer,
        start_time__gte=timezone.now(),
        is_cancelled=False
    ).order_by('start_time')

    return render(request, 'fitness/trainer_dashboard.html', {
        'trainer': trainer,
        'trainings': trainings
    })


# --- ДЕТАЛИ ТРЕНИРОВКИ ---
@login_required
def training_details(request, training_id):
    training = get_object_or_404(Training, id=training_id)

    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        return redirect('home')

    if training.trainer != trainer:
        messages.error(request, 'Это не ваша тренировка.')
        return redirect('trainer_dashboard')

    bookings = Booking.objects.select_related('client__user').filter(
        training=training
    ).exclude(status='CANCELLED')
    
    return render(request, 'fitness/training_details.html', {
        'training': training,
        'bookings': bookings
    })


# --- ИЗМЕНЕНИЕ СТАТУСА ЗАПИСИ ---
@login_required
def update_booking_status(request, booking_id, new_status):
    booking = get_object_or_404(Booking, id=booking_id)

    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        return redirect('home')

    if booking.training.trainer != trainer:
        messages.error(request, 'Вы не можете менять эту запись.')
        return redirect('trainer_dashboard')

    if new_status in ['ATTENDED', 'MISSED']:
        booking.status = new_status
        booking.save()
        messages.success(request, f'Статус изменен на {booking.get_status_display()}')

    return redirect('training_details', training_id=booking.training.id)


# --- ОТМЕНА ТРЕНИРОВКИ ТРЕНЕРОМ ---
@login_required
def cancel_training(request, training_id):
    training = get_object_or_404(Training, id=training_id)

    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        return redirect('home')

    if training.trainer != trainer:
        messages.error(request, 'Это не ваша тренировка.')
        return redirect('trainer_dashboard')

    if training.is_cancelled:
        messages.warning(request, 'Тренировка уже отменена.')
        return redirect('trainer_dashboard')

    bookings = Booking.objects.filter(
        training=training,
        status__in=['PENDING', 'CONFIRMED']
    )

    for booking in bookings:
        sub = booking.client.get_active_subscription()
        if sub:
            sub.sessions_left += 1
            sub.is_active = True
            sub.save()
        booking.status = 'CANCELLED'
        booking.save()

    training.is_cancelled = True
    training.save()

    messages.success(request, 'Тренировка отменена, занятия возвращены клиентам.')
    return redirect('trainer_dashboard')


# --- ПРОФИЛЬ КЛИЕНТА ---
@login_required
def profile(request):
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        return redirect('home')

    if request.method == 'POST':
        client.phone = request.POST.get('phone', '')
        birth_date = request.POST.get('birth_date', '')
        client.birth_date = birth_date if birth_date else None
        client.save()

        request.user.first_name = request.POST.get('first_name', '')
        request.user.last_name = request.POST.get('last_name', '')
        request.user.email = request.POST.get('email', '')
        request.user.save()

        messages.success(request, 'Профиль обновлен.')
        return redirect('profile')

    active_sub = client.get_active_subscription()
    total_bookings = Booking.objects.filter(client=client, status='ATTENDED').count()

    return render(request, 'fitness/profile.html', {
        'client': client,
        'active_sub': active_sub,
        'total_bookings': total_bookings
    })


# --- ДАШБОРД АДМИНА ---
@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        messages.error(request, 'Доступ только для администратора.')
        return redirect('home')

    stats = {
        'clients': ClientProfile.objects.count(),
        'trainers': TrainerProfile.objects.count(),
        'trainings': Training.objects.filter(
            start_time__gte=timezone.now(),
            is_cancelled=False
        ).count(),
        'active_subs': Subscription.objects.filter(
            is_active=True,
            end_date__gte=timezone.now().date()
        ).count(),
    }
    recent_bookings = Booking.objects.select_related('client__user', 'training').all().order_by('-created_at')[:10]
    cancelled_trainings = Training.objects.filter(is_cancelled=True).order_by('-start_time')[:10]

    return render(request, 'fitness/admin_dashboard.html', {
        'stats': stats,
        'recent_bookings': recent_bookings,
        'cancelled_trainings': cancelled_trainings,
    })


# --- ПОКУПКА АБОНЕМЕНТА ---
@login_required
def buy_subscription(request):
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        messages.error(request, 'Только клиенты могут покупать абонементы.')
        return redirect('home')

    if client.has_active_subscription():
        messages.warning(request, 'У вас уже есть активный абонемент. Вы можете использовать его или дождаться окончания.')
        return redirect('my_bookings')

    if request.method == 'POST':
        tariff = request.POST.get('tariff')
        tariffs_config = {
            '8': {'days': 30, 'sessions': 8, 'name': '8 занятий (1 месяц)'},
            '12': {'days': 45, 'sessions': 12, 'name': '12 занятий (1.5 месяца)'},
            '24': {'days': 30, 'sessions': 999, 'name': 'Безлимит на 1 месяц'},
        }

        if tariff in tariffs_config:
            config = tariffs_config[tariff]
            Subscription.objects.create(
                client=client,
                start_date=timezone.now().date(),
                end_date=timezone.now().date() + timedelta(days=config['days']),
                sessions_left=config['sessions'],
                is_active=True
            )
            messages.success(request, f'Абонемент «{config["name"]}» успешно приобретен и активирован!')
            return redirect('home')
        else:
            messages.error(request, 'Выберите корректный тариф.')

    tariffs = [
        ('8', '8 занятий (1 месяц)'),
        ('12', '12 занятий (1.5 месяца)'),
        ('24', 'Безлимит на 1 месяц'),
    ]
    return render(request, 'fitness/buy_subscription.html', {'tariffs': tariffs})