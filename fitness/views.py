from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Q
from django.core.paginator import Paginator
from django.http import HttpResponse
from datetime import timedelta
from collections import defaultdict
from decimal import Decimal
import csv
from .models import Training, Booking, ClientProfile, Subscription, TrainerProfile
from .forms import CustomUserCreationForm


# --- ГЛАВНАЯ ---
def home(request):
    query = request.GET.get('q', '')
    trainer_id = request.GET.get('trainer', '')
    sport_type = request.GET.get('sport', '')

    trainings_list = Training.objects.select_related('trainer__user').filter(
        start_time__gte=timezone.now(),
        is_cancelled=False,
        trainer__isnull=False
    ).order_by('start_time')

    if query:
        trainings_list = trainings_list.filter(title__icontains=query)
    if trainer_id:
        trainings_list = trainings_list.filter(trainer_id=trainer_id)
    if sport_type:
        trainings_list = trainings_list.filter(sport_type=sport_type)

    paginator = Paginator(trainings_list, 6)
    page_number = request.GET.get('page')
    trainings = paginator.get_page(page_number)

    trainers = TrainerProfile.objects.select_related('user').all()
    sport_choices = Training.SPORT_CHOICES

    return render(request, 'fitness/home.html', {
        'trainings': trainings,
        'trainers': trainers,
        'query': query,
        'selected_trainer': trainer_id,
        'selected_sport': sport_type,
        'sport_choices': sport_choices,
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

    new_start = training.start_time
    new_end = new_start + timedelta(minutes=training.duration)
    active_bookings = Booking.objects.filter(
        client=client, status__in=['PENDING', 'CONFIRMED'], training__start_time__gte=timezone.now()
    ).select_related('training')

    for b in active_bookings:
        b_start = b.training.start_time
        b_end = b_start + timedelta(minutes=b.training.duration)
        if new_start < b_end and b_start < new_end:
            messages.error(request, f'Вы уже записаны на тренировку «{b.training.title}» в это же время!')
            return redirect('home')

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
    except ClientProfile.DoesNotExist:
        return redirect('home')

    date_filter = request.GET.get('date_filter', 'all')
    bookings = Booking.objects.select_related('training__trainer__user').filter(client=client)

    if date_filter == 'future':
        bookings = bookings.filter(training__start_time__gte=timezone.now()).order_by('training__start_time')
    elif date_filter == 'past':
        bookings = bookings.filter(training__start_time__lt=timezone.now()).order_by('-training__start_time')
    else:
        bookings = bookings.order_by('-training__start_time')

    active_sub = client.get_active_subscription()

    return render(request, 'fitness/my_bookings.html', {
        'bookings': bookings,
        'active_sub': active_sub,
        'date_filter': date_filter,
        'now': timezone.now()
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

    time_until_training = booking.training.start_time - timezone.now()
    if time_until_training < timedelta(hours=2):
        messages.error(request, 'Отмена невозможна: до начала тренировки осталось менее 2 часов.')
        return redirect('my_bookings')

    sub = client.get_active_subscription()
    if sub:
        sub.sessions_left += 1
        sub.is_active = True
        sub.save()
    else:
        messages.warning(request, 'Запись отменена, но занятие не возвращено, так как абонемент неактивен.')

    booking.status = 'CANCELLED'
    booking.save()
    if sub:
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
        trainer=trainer, start_time__gte=timezone.now(), is_cancelled=False
    ).order_by('start_time')

    return render(request, 'fitness/trainer_dashboard.html', {'trainer': trainer, 'trainings': trainings})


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

    bookings = Booking.objects.select_related('client__user').filter(training=training).exclude(status='CANCELLED')
    return render(request, 'fitness/training_details.html', {'training': training, 'bookings': bookings})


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

    if request.method == 'POST':
        reason = request.POST.get('reason', '')
        if not reason:
            messages.error(request, 'Пожалуйста, укажите причину отмены.')
            return redirect('cancel_training', training_id=training.id)

        bookings = Booking.objects.filter(training=training, status__in=['PENDING', 'CONFIRMED'])
        for booking in bookings:
            sub = booking.client.get_active_subscription()
            if sub:
                sub.sessions_left += 1
                sub.is_active = True
                sub.save()
            booking.status = 'CANCELLED'
            booking.save()

        training.is_cancelled = True
        training.cancel_reason = reason
        training.save()

        messages.success(request, 'Тренировка отменена. Занятия возвращены клиентам.')
        return redirect('trainer_dashboard')

    return render(request, 'fitness/cancel_training.html', {'training': training})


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
    return render(request, 'fitness/profile.html', {'client': client, 'active_sub': active_sub, 'total_bookings': total_bookings})


# --- ДАШБОРД АДМИНА (С ФИЛЬТРАМИ И ПОИСКОМ) ---
@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        messages.error(request, 'Доступ только для администратора.')
        return redirect('home')

    # Получаем параметры фильтрации
    selected_month = request.GET.get('month', '')
    selected_year = request.GET.get('year', '')
    search_query = request.GET.get('q', '')

    subs = Subscription.objects.select_related('client__user').all()

    # Применяем фильтры
    if selected_month and selected_year:
        subs = subs.filter(start_date__month=selected_month, start_date__year=selected_year)
    elif selected_year:
        subs = subs.filter(start_date__year=selected_year)

    if search_query:
        subs = subs.filter(
            Q(client__user__first_name__icontains=search_query) | 
            Q(client__user__last_name__icontains=search_query)
        )

    # Считаем доходы на основе отфильтрованных данных
    total_revenue = subs.aggregate(Sum('price'))['price__sum'] or 0
    now = timezone.now()
    
    # Доход за текущий месяц (всегда независимо от фильтров)
    month_revenue = Subscription.objects.filter(
        start_date__month=now.month, 
        start_date__year=now.year
    ).aggregate(Sum('price'))['price__sum'] or 0

    stats = {
        'clients': ClientProfile.objects.count(),
        'trainers': TrainerProfile.objects.count(),
        'trainings': Training.objects.filter(start_time__gte=timezone.now(), is_cancelled=False, trainer__isnull=False).count(),
        'active_subs': Subscription.objects.filter(is_active=True, end_date__gte=timezone.now().date()).count(),
        'total_revenue': total_revenue, # Это отфильтрованный доход
        'month_revenue': month_revenue,
    }
    
    # Группировка по дням
    daily_sales_dict = defaultdict(lambda: {'total': Decimal('0.00'), 'count': 0})
    for sub in subs:
        day = sub.start_date
        daily_sales_dict[day]['total'] += sub.price
        daily_sales_dict[day]['count'] += 1
        
    daily_sales = [
        {'day': day, 'total': data['total'], 'count': data['count']} 
        for day, data in sorted(daily_sales_dict.items(), key=lambda x: x[0], reverse=True)
    ]

    # Пагинация для таблицы покупок
    paginator = Paginator(subs.order_by('-start_date'), 10) # по 10 на страницу
    page_number = request.GET.get('page')
    recent_subs = paginator.get_page(page_number)

    recent_bookings = Booking.objects.select_related('client__user', 'training').all().order_by('-created_at')[:10]
    cancelled_trainings = Training.objects.filter(is_cancelled=True).order_by('-start_time')[:10]
    orphan_trainings = Training.objects.filter(trainer__isnull=True)

    # Списки месяцев и годов для фильтров
    months = [(i, name) for i, name in enumerate(['Январь', 'Февраль', 'Март', 'Апрель', 'Май', 'Июнь', 'Июль', 'Август', 'Сентябрь', 'Октябрь', 'Ноябрь', 'Декабрь'], start=1)]
    years = [y for y in range(2024, now.year + 2)]

    return render(request, 'fitness/admin_dashboard.html', {
        'stats': stats,
        'recent_bookings': recent_bookings,
        'cancelled_trainings': cancelled_trainings,
        'recent_subs': recent_subs,
        'daily_sales': daily_sales,
        'orphan_trainings': orphan_trainings,
        'months': months,
        'years': years,
        'selected_month': selected_month,
        'selected_year': selected_year,
        'search_query': search_query,
        'is_paginated': recent_subs.has_other_pages,
        'page_obj': recent_subs,
    })


# --- ЭКСПОРТ В EXCEL (CSV) ---
@login_required
def export_sales_csv(request):
    if not request.user.is_staff:
        return redirect('home')

    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="sales_export.csv"'

    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Клиент', 'Телефон', 'Дата начала', 'Дата окончания', 'Остаток занятий', 'Стоимость', 'Активен'])

    subs = Subscription.objects.select_related('client__user').all().order_by('-start_date')
    
    # Применяем те же фильтры, что и на странице, чтобы экспортировать именно то, что видит админ
    selected_month = request.GET.get('month', '')
    selected_year = request.GET.get('year', '')
    if selected_month and selected_year:
        subs = subs.filter(start_date__month=selected_month, start_date__year=selected_year)
    elif selected_year:
        subs = subs.filter(start_date__year=selected_year)

    for sub in subs:
        writer.writerow([
            f"{sub.client.user.last_name} {sub.client.user.first_name}",
            sub.client.phone or '—',
            sub.start_date.strftime('%d.%m.%Y'),
            sub.end_date.strftime('%d.%m.%Y'),
            sub.sessions_left,
            sub.price,
            'Да' if sub.is_active else 'Нет'
        ])

    return response


# --- УДАЛЕНИЕ ПУСТОЙ ТРЕНИРОВКИ ---
@login_required
def delete_orphan_training(request, training_id):
    if not request.user.is_staff:
        return redirect('home')
    
    training = get_object_or_404(Training, id=training_id, trainer__isnull=True)
    training.delete()
    messages.success(request, 'Тренировка без тренера успешно удалена.')
    return redirect('admin_dashboard')


# --- ПОКУПКА АБОНЕМЕНТА ---
@login_required
def buy_subscription(request):
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        messages.error(request, 'Только клиенты могут покупать абонементы.')
        return redirect('home')

    if client.has_active_subscription():
        messages.warning(request, 'У вас уже есть активный абонемент.')
        return redirect('my_bookings')

    if request.method == 'POST':
        tariff = request.POST.get('tariff')
        tariffs_config = {
            '8':  {'days': 30, 'sessions': 8,  'name': '8 занятий (1 месяц)',   'price': 3500.00},
            '12': {'days': 45, 'sessions': 12, 'name': '12 занятий (1.5 месяца)', 'price': 5000.00},
            '24': {'days': 30, 'sessions': 999,'name': 'Безлимит на 1 месяц',    'price': 7000.00},
        }

        if tariff in tariffs_config:
            config = tariffs_config[tariff]
            Subscription.objects.create(
                client=client,
                start_date=timezone.now().date(),
                end_date=timezone.now().date() + timedelta(days=config['days']),
                sessions_left=config['sessions'],
                is_active=True,
                price=config['price']
            )
            messages.success(request, f'Абонемент «{config["name"]}» приобретен за {config["price"]} ₽!')
            return redirect('home')
        else:
            messages.error(request, 'Выберите корректный тариф.')

    tariffs = [
        ('8', '8 занятий (1 месяц)', '3500'),
        ('12', '12 занятий (1.5 месяца)', '5000'),
        ('24', 'Безлимит на 1 месяц', '7000'),
    ]
    return render(request, 'fitness/buy_subscription.html', {'tariffs': tariffs})


# --- ОТМЕНА АБОНЕМЕНТА КЛИЕНТОМ ---
@login_required
def cancel_subscription(request):
    try:
        client = request.user.clientprofile
    except ClientProfile.DoesNotExist:
        return redirect('home')

    sub = client.get_active_subscription()
    if not sub:
        messages.warning(request, 'У вас нет активного абонемента для отмены.')
        return redirect('my_bookings')

    sub.is_active = False
    sub.save()
    messages.success(request, 'Абонемент успешно отменен. Занятия сгорели согласно условиям.')
    return redirect('my_bookings')