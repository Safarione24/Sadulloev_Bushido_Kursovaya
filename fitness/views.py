from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Q, Count
from django.core.paginator import Paginator
from django.http import HttpResponse, JsonResponse
from datetime import timedelta, datetime, date
import csv
from .models import (
    Training, Booking, ClientProfile, Subscription, TrainerProfile,
    Tariff, Gym, GroupProgram, Payment, LeadRequest, Review, News
)
from .forms import CustomUserCreationForm


# --- ГЛАВНАЯ ---
def home(request):
    query = request.GET.get('q', '')
    trainer_id = request.GET.get('trainer', '')
    sport_type = request.GET.get('sport', '')
    date_filter = request.GET.get('date', 'all')
    specific_date = request.GET.get('specific_date', '')

    trainings_list = Training.objects.select_related('trainer__user', 'program').filter(
        start_time__gte=timezone.now(),
        is_cancelled=False,
        trainer__isnull=False
    ).order_by('start_time')

    now = timezone.now()
    if specific_date:
        try:
            parsed_date = datetime.strptime(specific_date, '%Y-%m-%d').date()
            trainings_list = trainings_list.filter(start_time__date=parsed_date)
        except ValueError:
            pass
    elif date_filter == 'today':
        trainings_list = trainings_list.filter(start_time__date=now.date())
    elif date_filter == 'tomorrow':
        trainings_list = trainings_list.filter(start_time__date=now.date() + timedelta(days=1))

    if query:
        trainings_list = trainings_list.filter(title__icontains=query)
    if trainer_id:
        trainings_list = trainings_list.filter(trainer_id=trainer_id)
    if sport_type:
        trainings_list = trainings_list.filter(sport_type=sport_type)

    paginator = Paginator(trainings_list, 8)
    trainings = paginator.get_page(request.GET.get('page'))

    return render(request, 'fitness/home.html', {
        'trainings': trainings, 'query': query, 'selected_trainer': trainer_id,
        'selected_sport': sport_type, 'sport_choices': Training.SPORT_CHOICES,
        'selected_date': date_filter, 'specific_date': specific_date,
        'trainers': TrainerProfile.objects.select_related('user').all(),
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


# --- AJAX: ЗАПИСЬ НА ТРЕНИРОВКУ ---
# --- AJAX: ЗАПИСЬ НА ТРЕНИРОВКУ ---
@login_required
def book_training(request, training_id):
    training = get_object_or_404(Training, id=training_id)
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    def error(msg):
        if is_ajax:
            return JsonResponse({'success': False, 'message': msg})
        messages.error(request, msg)
        return redirect('home')

    if training.start_time < timezone.now():
        return error('Нельзя записаться на прошедшую тренировку.')
    if training.is_cancelled:
        return error('Эта тренировка отменена.')

    if not hasattr(request.user, 'clientprofile'):
        return error('Вы не клиент фитнес-центра.')
    client = request.user.clientprofile

    if Booking.objects.filter(client=client, training=training).exists():
        return error('Вы уже записаны на эту тренировку!')
    if training.is_full():
        return error('Мест нет!')

    new_start = training.start_time
    new_end = training.end_time
    active_bookings = Booking.objects.filter(
        client=client, status__in=['PENDING', 'CONFIRMED'], training__start_time__gte=timezone.now()
    ).select_related('training')

    for b in active_bookings:
        if new_start < b.training.end_time and b.training.start_time < new_end:
            return error(f'Вы уже записаны на тренировку «{b.training.title}» в это же время!')

    sub = client.get_active_subscription()
    if not sub:
        return error('У вас нет активного абонемента.')

    # Проверка ограничения по времени тарифа (универсально: "до 16:00", "до 15:00" и т.п.)
    if sub.tariff and sub.tariff.time_restriction:
        import re
        match = re.search(r'(\d{1,2}):(\d{2})', sub.tariff.time_restriction)
        if match:
            limit_hour = int(match.group(1))
            limit_minute = int(match.group(2))
            training_minutes = training.start_time.hour * 60 + training.start_time.minute
            limit_minutes = limit_hour * 60 + limit_minute
            if training_minutes >= limit_minutes:
                return error(f'Ваш тариф «{sub.tariff.name}» позволяет посещать только {sub.tariff.time_restriction}.')

    sub.sessions_left -= 1
    if sub.sessions_left == 0:
        sub.is_active = False
    sub.save()

    Booking.objects.create(client=client, training=training, status='CONFIRMED')

    if is_ajax:
        return JsonResponse({'success': True, 'message': f'Вы записаны на {training.title}!'})

    messages.success(request, f'Вы записаны на {training.title}!')
    return redirect('home')

# --- МОИ ЗАПИСИ ---
@login_required
def my_bookings(request):
    if not hasattr(request.user, 'clientprofile'):
        return redirect('home')
    client = request.user.clientprofile

    date_filter = request.GET.get('date_filter', 'all')
    bookings = Booking.objects.select_related('training__trainer__user').filter(client=client)

    if date_filter == 'future':
        bookings = bookings.filter(training__start_time__gte=timezone.now()).order_by('training__start_time')
    elif date_filter == 'past':
        bookings = bookings.filter(training__start_time__lt=timezone.now()).order_by('-training__start_time')
    else:
        bookings = bookings.order_by('-training__start_time')

    return render(request, 'fitness/my_bookings.html', {
        'bookings': bookings, 'active_sub': client.get_active_subscription(),
        'date_filter': date_filter, 'now': timezone.now()
    })


# --- AJAX: ОТМЕНА ЗАПИСИ ---
@login_required
def cancel_booking(request, booking_id):
    booking = get_object_or_404(Booking, id=booking_id)
    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if not hasattr(request.user, 'clientprofile'):
        if is_ajax: return JsonResponse({'success': False, 'message': 'Ошибка профиля'})
        return redirect('home')
    client = request.user.clientprofile

    if booking.client != client or booking.status not in ['PENDING', 'CONFIRMED']:
        if is_ajax: return JsonResponse({'success': False, 'message': 'Невозможно отменить.'})
        return redirect('my_bookings')

    if booking.training.start_time - timezone.now() < timedelta(hours=2):
        if is_ajax: return JsonResponse({'success': False, 'message': 'Отмена невозможна: менее 2 часов.'})
        return redirect('my_bookings')

    sub = client.get_active_subscription()
    if sub:
        sub.sessions_left += 1
        sub.is_active = True
        sub.save()

    booking.status = 'CANCELLED'
    booking.save()

    if is_ajax:
        return JsonResponse({'success': True, 'message': 'Запись отменена, занятие возвращено.'})

    messages.success(request, 'Запись отменена.')
    return redirect('my_bookings')


# --- AJAX: ОЦЕНКА ---
@login_required
def rate_training(request, booking_id, rating):
    booking = get_object_or_404(Booking, id=booking_id)
    if not hasattr(request.user, 'clientprofile'):
        return JsonResponse({'success': False, 'message': 'Ошибка профиля.'})
    if booking.client == request.user.clientprofile and booking.status == 'ATTENDED':
        booking.rating = int(rating)
        booking.save()
        return JsonResponse({'success': True, 'message': 'Спасибо за оценку!'})
    return JsonResponse({'success': False, 'message': 'Ошибка.'})


# --- КАБИНЕТ ТРЕНЕРА ---
@login_required
def trainer_dashboard(request):
    if not hasattr(request.user, 'trainerprofile'):
        return redirect('home')
    trainer = request.user.trainerprofile

    trainings = Training.objects.filter(
        trainer=trainer, start_time__gte=timezone.now(), is_cancelled=False
    ).order_by('start_time')
    return render(request, 'fitness/trainer_dashboard.html', {'trainer': trainer, 'trainings': trainings})


# --- ДЕТАЛИ ТРЕНИРОВКИ ---
@login_required
def training_details(request, training_id):
    training = get_object_or_404(Training, id=training_id)
    if not hasattr(request.user, 'trainerprofile'):
        return redirect('home')
    trainer = request.user.trainerprofile

    if training.trainer != trainer:
        return redirect('trainer_dashboard')

    bookings = Booking.objects.select_related('client__user').filter(training=training).exclude(status='CANCELLED')
    return render(request, 'fitness/training_details.html', {'training': training, 'bookings': bookings})


# --- ИЗМЕНЕНИЕ СТАТУСА ЗАПИСИ (ТРЕНЕР) ---
@login_required
def update_booking_status(request, booking_id, new_status):
    booking = get_object_or_404(Booking, id=booking_id)
    if not hasattr(request.user, 'trainerprofile'):
        return redirect('home')
    trainer = request.user.trainerprofile

    if booking.training.trainer == trainer and new_status in ['ATTENDED', 'MISSED']:
        booking.status = new_status
        booking.save()
        messages.success(request, f'Статус: {booking.get_status_display()}')
    return redirect('training_details', training_id=booking.training.id)


# --- ОТМЕНА ТРЕНИРОВКИ ТРЕНЕРОМ ---
@login_required
def cancel_training(request, training_id):
    training = get_object_or_404(Training, id=training_id)
    if not hasattr(request.user, 'trainerprofile'):
        return redirect('home')
    trainer = request.user.trainerprofile

    if training.trainer != trainer or training.is_cancelled:
        return redirect('trainer_dashboard')

    if request.method == 'POST':
        reason = request.POST.get('reason', '')
        if not reason:
            messages.error(request, 'Укажите причину.')
            return redirect('cancel_training', training_id=training.id)

        for booking in Booking.objects.filter(training=training, status__in=['PENDING', 'CONFIRMED']):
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
        messages.success(request, 'Тренировка отменена.')
        return redirect('trainer_dashboard')

    return render(request, 'fitness/cancel_training.html', {'training': training})


# --- ПРОФИЛЬ ---
@login_required
def profile(request):
    if not hasattr(request.user, 'clientprofile'):
        return redirect('home')
    client = request.user.clientprofile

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

    return render(request, 'fitness/profile.html', {
        'client': client, 'active_sub': client.get_active_subscription(),
        'total_bookings': Booking.objects.filter(client=client, status='ATTENDED').count()
    })


# --- СЕТКА РАСПИСАНИЯ ---
@login_required
def schedule_grid(request):
    selected_week_str = request.GET.get('week_start')
    today = timezone.now().date()

    if selected_week_str:
        try:
            start_of_week = datetime.strptime(selected_week_str, '%Y-%m-%d').date()
        except ValueError:
            start_of_week = today - timedelta(days=today.weekday())
    else:
        start_of_week = today - timedelta(days=today.weekday())

    week_dates = [start_of_week + timedelta(days=i) for i in range(7)]

    trainings = Training.objects.filter(
        start_time__date__gte=start_of_week,
        start_time__date__lte=start_of_week + timedelta(days=6),
        is_cancelled=False
    ).select_related('trainer__user').order_by('start_time')

    time_slots = sorted(list(set([t.time_range for t in trainings])))
    grid = {}
    for time_slot in time_slots:
        grid[time_slot] = {}
        for day_idx in range(7):
            day_date = start_of_week + timedelta(days=day_idx)
            match = next((t for t in trainings if t.time_range == time_slot and t.start_time.date() == day_date), None)
            grid[time_slot][day_idx] = match

    prev_week = (start_of_week - timedelta(days=7)).strftime('%Y-%m-%d')
    next_week = (start_of_week + timedelta(days=7)).strftime('%Y-%m-%d')

    list_start = date(2026, 11, 1)
    list_end = date(2027, 12, 31)
    weeks_list = []
    current = list_start - timedelta(days=list_start.weekday())
    while current <= list_end:
        end_of_week = current + timedelta(days=6)
        weeks_list.append({
            'value': current.strftime('%Y-%m-%d'),
            'label': f"Неделя: {current.strftime('%d.%m')} — {end_of_week.strftime('%d.%m.%Y')}"
        })
        current += timedelta(days=7)

    return render(request, 'fitness/schedule_grid.html', {
        'week_dates': week_dates, 'grid': grid,
        'weeks_list': weeks_list, 'selected_week': start_of_week.strftime('%Y-%m-%d'),
        'prev_week': prev_week, 'next_week': next_week,
    })


# --- ЭКСПОРТ РАСПИСАНИЯ В CSV ---
@login_required
def export_schedule_csv(request):
    selected_week_str = request.GET.get('week_start')
    today = timezone.now().date()
    if selected_week_str:
        try:
            start_of_week = datetime.strptime(selected_week_str, '%Y-%m-%d').date()
        except ValueError:
            start_of_week = today - timedelta(days=today.weekday())
    else:
        start_of_week = today - timedelta(days=today.weekday())

    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="schedule_export.csv"'
    writer = csv.writer(response, delimiter=';')

    week_dates = [start_of_week + timedelta(days=i) for i in range(7)]
    headers = ['Время'] + [d.strftime('%d.%m (%a)') for d in week_dates]
    writer.writerow(headers)

    trainings = Training.objects.filter(
        start_time__date__gte=start_of_week,
        start_time__date__lte=start_of_week + timedelta(days=6),
        is_cancelled=False
    )

    time_slots = sorted(list(set([t.time_range for t in trainings])))
    for time_slot in time_slots:
        row = [time_slot]
        for day_idx in range(7):
            day_date = start_of_week + timedelta(days=day_idx)
            match = next((t for t in trainings if t.time_range == time_slot and t.start_time.date() == day_date), None)
            if match:
                row.append(f"{match.title} ({match.trainer.user.last_name if match.trainer else '—'})")
            else:
                row.append('')
        writer.writerow(row)
    return response


# --- AJAX: ДАШБОРД АДМИНА ---
@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        return redirect('home')

    period = request.GET.get('period', 'year')
    current_year = int(request.GET.get('year', 2026))

    payments = Payment.objects.filter(status='SUCCESS', payment_date__year=current_year)
    now = timezone.now()

    if period == 'month':
        payments_for_chart = payments.filter(payment_date__month=now.month)
        labels = [now.strftime('%B')]
    else:
        payments_for_chart = payments
        labels = ['Янв', 'Фев', 'Мар', 'Апр', 'Май', 'Июн', 'Июл', 'Авг', 'Сен', 'Окт', 'Ноя', 'Дек']

    total_revenue = payments_for_chart.aggregate(Sum('amount'))['amount__sum'] or 0
    avg_check = total_revenue / payments_for_chart.count() if payments_for_chart.count() > 0 else 0

    revenue_by_month = [0] * len(labels)
    count_by_month = [0] * len(labels)

    if period == 'month':
        revenue_by_month[0] = float(total_revenue)
        count_by_month[0] = payments_for_chart.count()
    else:
        for p in payments:
            month_idx = p.payment_date.month - 1
            revenue_by_month[month_idx] += float(p.amount)
            count_by_month[month_idx] += 1

    tariff_stats = Subscription.objects.filter(
        start_date__year=current_year
    ).values('tariff__name').annotate(
        total_sales=Count('id'), total_revenue=Sum('price')
    ).order_by('-total_sales')

    subs_list = Subscription.objects.filter(start_date__year=current_year).order_by('-start_date')
    paginator_subs = Paginator(subs_list, 8)
    recent_subs = paginator_subs.get_page(request.GET.get('page_subs'))

    bookings_list = Booking.objects.select_related('client__user', 'training').all().order_by('-created_at')
    paginator_bookings = Paginator(bookings_list, 5)
    recent_bookings = paginator_bookings.get_page(request.GET.get('page_bookings'))

    cancelled_list = Training.objects.filter(is_cancelled=True).order_by('-start_time')
    paginator_cancelled = Paginator(cancelled_list, 5)
    cancelled_trainings = paginator_cancelled.get_page(request.GET.get('page_cancelled'))

    stats = {
        'clients': ClientProfile.objects.count(), 'trainers': TrainerProfile.objects.count(),
        'trainings': Training.objects.filter(start_time__gte=timezone.now(), is_cancelled=False).count(),
        'active_subs': Subscription.objects.filter(is_active=True, end_date__gte=timezone.now().date()).count(),
    }

    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        return JsonResponse({
            'total_revenue': float(total_revenue),
            'avg_check': float(avg_check),
            'payments_count': payments_for_chart.count(),
            'chart_labels': labels,
            'chart_revenue': revenue_by_month,
            'chart_count': count_by_month,
        })

    return render(request, 'fitness/admin_dashboard.html', {
        'stats': stats,
        'recent_bookings': recent_bookings,
        'cancelled_trainings': cancelled_trainings,
        'recent_subs': recent_subs,
        'current_year': current_year,
        'period': period,
        'total_revenue': total_revenue,
        'avg_check': avg_check,
        'payments_count': payments_for_chart.count(),
        'tariff_stats': tariff_stats,
        'chart_labels': labels,
        'chart_revenue': revenue_by_month,
        'chart_count': count_by_month,
    })


# --- ЭКСПОРТ ПРОДАЖ В CSV ---
@login_required
def export_sales_csv(request):
    if not request.user.is_staff:
        return redirect('home')
    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="sales_export.csv"'
    writer = csv.writer(response, delimiter=';')
    writer.writerow(['Клиент', 'Телефон', 'Начало', 'Конец', 'Остаток', 'Стоимость', 'Активен'])
    for sub in Subscription.objects.select_related('client__user').all().order_by('-start_date'):
        writer.writerow([
            f"{sub.client.user.last_name} {sub.client.user.first_name}", sub.client.phone or '—',
            sub.start_date.strftime('%d.%m.%Y'), sub.end_date.strftime('%d.%m.%Y'),
            sub.sessions_left, sub.price, 'Да' if sub.is_active else 'Нет'
        ])
    return response


# --- AJAX: ПОКУПКА АБОНЕМЕНТА ---
@login_required
def buy_subscription(request):
    if not hasattr(request.user, 'clientprofile'):
        return redirect('home')
    client = request.user.clientprofile

    is_ajax = request.headers.get('x-requested-with') == 'XMLHttpRequest'

    if client.has_active_subscription():
        if is_ajax: return JsonResponse({'success': False, 'message': 'У вас уже есть активный абонемент.'})
        messages.warning(request, 'У вас уже есть активный абонемент.')
        return redirect('my_bookings')

    tariffs = Tariff.objects.all()
    if request.method == 'POST':
        tariff_id = request.POST.get('tariff_id')
        if not tariff_id:
            if is_ajax: return JsonResponse({'success': False, 'message': 'Выберите тариф.'})
            return redirect('buy_subscription')

        tariff = get_object_or_404(Tariff, id=tariff_id)
        sub = Subscription.objects.create(
            client=client, tariff=tariff, start_date=timezone.now().date(),
            end_date=timezone.now().date() + timedelta(days=tariff.period_days),
            sessions_left=tariff.visits_limit if tariff.visits_limit else 999,
            is_active=True, price=tariff.price
        )
        Payment.objects.create(client=client, subscription=sub, amount=tariff.price, method='CARD', purpose='SUBSCRIPTION', status='SUCCESS')

        if is_ajax:
            return JsonResponse({'success': True, 'message': f'Абонемент куплен!', 'redirect': '/'})

        messages.success(request, f'Абонемент «{tariff.name}» приобретен!')
        return redirect('home')

    return render(request, 'fitness/buy_subscription.html', {'tariffs': tariffs})


# --- ОТМЕНА И ЗАМОРОЗКА ---
@login_required
def cancel_subscription(request):
    if not hasattr(request.user, 'clientprofile'):
        return redirect('my_bookings')
    sub = request.user.clientprofile.get_active_subscription()
    if sub:
        sub.is_active = False
        sub.save()
        messages.success(request, 'Абонемент отменен.')
    return redirect('my_bookings')


@login_required
def freeze_subscription(request):
    if not hasattr(request.user, 'clientprofile'):
        return redirect('my_bookings')
    sub = request.user.clientprofile.get_active_subscription()
    if not sub:
        messages.error(request, 'Нет активного абонемента.')
        return redirect('my_bookings')

    if request.method == 'POST':
        days = int(request.POST.get('days', 7))
        sub.frozen_until = timezone.now().date() + timedelta(days=days)
        sub.save()
        messages.success(request, f'Абонемент заморожен на {days} дней.')
        return redirect('my_bookings')
    return render(request, 'fitness/freeze_subscription.html', {'sub': sub})


# --- ПУБЛИЧНЫЕ СТРАНИЦЫ ---
def public_tariffs(request):
    return render(request, 'fitness/public_tariffs.html', {'tariffs': Tariff.objects.all()})


def trainer_catalog(request):
    query = request.GET.get('q', '')
    trainers_list = TrainerProfile.objects.select_related('user').all()
    if query:
        trainers_list = trainers_list.filter(
            Q(user__first_name__icontains=query) | Q(user__last_name__icontains=query) | Q(specialization__icontains=query)
        )
    paginator = Paginator(trainers_list, 6)
    trainers = paginator.get_page(request.GET.get('page'))
    return render(request, 'fitness/trainer_catalog.html', {'trainers': trainers, 'query': query})


def news_list(request):
    news_list = News.objects.all().order_by('-published_at')
    paginator = Paginator(news_list, 6)
    news = paginator.get_page(request.GET.get('page'))
    return render(request, 'fitness/news_list.html', {'news': news})


def news_detail(request, news_id):
    news_item = get_object_or_404(News, id=news_id)
    return render(request, 'fitness/news_detail.html', {'news_item': news_item})


def public_reviews(request):
    reviews = Review.objects.filter(is_published=True).order_by('-created_at')
    can_review = False
    if request.user.is_authenticated and hasattr(request.user, 'clientprofile'):
        if not Review.objects.filter(client=request.user.clientprofile).exists():
            can_review = True

    if request.method == 'POST' and can_review:
        rating, text = request.POST.get('rating'), request.POST.get('text')
        if rating and text:
            Review.objects.create(client=request.user.clientprofile, rating=int(rating), text=text, is_published=False)
            messages.success(request, 'Спасибо за отзыв!')
            return redirect('public_reviews')
    return render(request, 'fitness/public_reviews.html', {'reviews': reviews, 'can_review': can_review})


def create_lead(request):
    if request.method == 'POST':
        name, phone, req_type = request.POST.get('name'), request.POST.get('phone'), request.POST.get('type')
        if name and phone:
            LeadRequest.objects.create(name=name, phone=phone, request_type=req_type)
            messages.success(request, 'Заявка отправлена!')
            return redirect('home')
        messages.error(request, 'Заполните поля.')
    return render(request, 'fitness/create_lead.html')