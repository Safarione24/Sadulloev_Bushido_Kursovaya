from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from .models import Training, Booking, ClientProfile, Subscription, TrainerProfile
from .forms import CustomUserCreationForm
from .models import Training, Booking, ClientProfile, Subscription, TrainerProfile, SubscriptionRequest

# --- ГЛАВНАЯ ---
def home(request):
    query = request.GET.get('q', '')
    trainer_id = request.GET.get('trainer', '')
    
    trainings = Training.objects.filter(start_time__gte=timezone.now()).order_by('start_time')
    if query:
        trainings = trainings.filter(title__icontains=query)
    if trainer_id:
        trainings = trainings.filter(trainer_id=trainer_id)
    
    trainers = TrainerProfile.objects.all()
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

    # Логика списания абонемента
    sub = client.get_active_subscription()
    if not sub:
        messages.error(request, 'У вас нет активного абонемента с оставшимися занятиями.')
        return redirect('home')
    
    # Списываем занятие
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
        bookings = Booking.objects.filter(client=client).order_by('-training__start_time')
    except ClientProfile.DoesNotExist:
        bookings = []
    return render(request, 'fitness/my_bookings.html', {'bookings': bookings})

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
    
    # Возврат занятия на абонемент
    sub = client.get_active_subscription()
    if sub:
        sub.sessions_left += 1
        sub.is_active = True
        sub.save()
    
    booking.status = 'CANCELLED'
    booking.save()
    messages.success(request, 'Запись отменена.')
    return redirect('my_bookings')

# --- КАБИНЕТ ТРЕНЕРА ---
@login_required
def trainer_dashboard(request):
    try:
        trainer = request.user.trainerprofile
    except TrainerProfile.DoesNotExist:
        messages.error(request, 'У вас нет прав тренера.')
        return redirect('home')

    trainings = Training.objects.filter(trainer=trainer, start_time__gte=timezone.now()).order_by('start_time')
    return render(request, 'fitness/trainer_dashboard.html', {'trainer': trainer, 'trainings': trainings})

# --- ДЕТАЛИ ТРЕНИРОВКИ (для тренера) ---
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

    bookings = Booking.objects.filter(training=training).exclude(status='CANCELLED')
    return render(request, 'fitness/training_details.html', {'training': training, 'bookings': bookings})

# --- ИЗМЕНЕНИЕ СТАТУСА ЗАПИСИ (тренер) ---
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
    
    return render(request, 'fitness/profile.html', {'client': client})

# --- ДАШБОРД АДМИНА ---
@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        messages.error(request, 'Доступ только для администратора.')
        return redirect('home')
    
    stats = {
        'clients': ClientProfile.objects.count(),
        'trainers': TrainerProfile.objects.count(),
        'trainings': Training.objects.filter(start_time__gte=timezone.now()).count(),
        'active_subs': Subscription.objects.filter(is_active=True, end_date__gte=timezone.now().date()).count(),
    }
    recent_bookings = Booking.objects.all().order_by('-created_at')[:10]
    sub_requests = SubscriptionRequest.objects.filter(status='PENDING').order_by('-created_at')
    
    return render(request, 'fitness/admin_dashboard.html', {
        'stats': stats, 
        'recent_bookings': recent_bookings,
        'sub_requests': sub_requests
    })
# --- ПОКУПКА АБОНЕМЕНТА (заявка) ---
@login_required
def buy_subscription(request):
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        messages.error(request, 'Только клиенты могут покупать абонементы.')
        return redirect('home')

    if request.method == 'POST':
        tariff = request.POST.get('tariff')
        if tariff in dict(SubscriptionRequest.TARIFF_CHOICES):
            SubscriptionRequest.objects.create(client=client, tariff=tariff)
            messages.success(request, 'Заявка отправлена! Ожидайте подтверждения администратора.')
            return redirect('my_bookings')
        else:
            messages.error(request, 'Выберите тариф.')

    return render(request, 'fitness/buy_subscription.html', {
        'tariffs': SubscriptionRequest.TARIFF_CHOICES
    })

# --- ПОДТВЕРЖДЕНИЕ ЗАЯВКИ АДМИНОМ ---
@login_required
def approve_request(request, request_id):
    if not request.user.is_staff:
        messages.error(request, 'Только для администратора.')
        return redirect('home')

    sub_request = get_object_or_404(SubscriptionRequest, id=request_id)

    if sub_request.status != 'PENDING':
        messages.warning(request, 'Эта заявка уже обработана.')
        return redirect('admin_dashboard')

    # Создаем абонемент
    tariff_days = {'8': 30, '12': 45, '24': 30}
    sessions = {'8': 8, '12': 12, '24': 999}
    
    Subscription.objects.create(
        client=sub_request.client,
        start_date=timezone.now().date(),
        end_date=timezone.now().date() + timedelta(days=tariff_days.get(sub_request.tariff, 30)),
        sessions_left=sessions.get(sub_request.tariff, 8),
        is_active=True
    )

    sub_request.status = 'APPROVED'
    sub_request.save()
    messages.success(request, f'Абонемент для {sub_request.client.user.last_name} активирован.')
    return redirect('admin_dashboard')

@login_required
def reject_request(request, request_id):
    if not request.user.is_staff:
        return redirect('home')
    sub_request = get_object_or_404(SubscriptionRequest, id=request_id)
    sub_request.status = 'REJECTED'
    sub_request.save()
    messages.info(request, 'Заявка отклонена.')
    return redirect('admin_dashboard')