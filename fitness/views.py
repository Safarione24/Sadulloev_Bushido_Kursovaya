import calendar
import csv
import re
from datetime import datetime, timedelta

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Count, Q, Sum
from django.http import HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from .forms import CustomUserCreationForm
from .models import (
    Training, Booking, ClientProfile, Subscription, TrainerProfile,
    Tariff, Gym, GroupProgram, Payment, LeadRequest, Review, News
)


def _safe_int(value, default):
    """Приводит значение из запроса к int, на мусоре возвращает default."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _percent(part, whole):
    """Доля в процентах с округлением; без деления на ноль."""
    if not whole:
        return None
    return round(part / whole * 100, 1)


def _refund_session(booking):
    """Возвращает занятие в абонемент, действовавший на дату тренировки."""
    training_day = booking.training.start_time.date()
    sub = booking.client.subscription_set.filter(
        start_date__lte=training_day, end_date__gte=training_day
    ).order_by('-start_date').first() or booking.client.get_active_subscription()
    if not sub:
        return
    sub.sessions_left += 1
    sub.is_active = True
    sub.save()


def _week_start(request):
    """Понедельник запрошенной недели (по умолчанию — текущей)."""
    try:
        return datetime.strptime(request.GET.get('week_start'), '%Y-%m-%d').date()
    except (TypeError, ValueError):
        pass
    today = timezone.now().date()
    return today - timedelta(days=today.weekday())


def _week_grid(start_of_week):
    """Дни недели и сетка «время × 7 дней» для недели с понедельника start_of_week."""
    week_dates = [start_of_week + timedelta(days=i) for i in range(7)]
    trainings = Training.objects.filter(
        start_time__date__gte=start_of_week, start_time__date__lte=week_dates[-1], is_cancelled=False
    ).select_related('trainer__user').order_by('start_time')
    grid = {
        slot: [next((t for t in trainings if t.time_range == slot and t.start_time.date() == day), None) for day in week_dates]
        for slot in sorted({t.time_range for t in trainings})
    }
    return week_dates, grid


# --- ГЛАВНАЯ ---
def home(request):
    query = request.GET.get('q', '')
    trainer_id = _safe_int(request.GET.get('trainer'), 0)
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
        'trainings': trainings, 'query': query,
        'selected_sport': sport_type, 'sport_choices': Training.SPORT_CHOICES,
        'selected_date': date_filter, 'specific_date': specific_date,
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
        match = re.search(r'(\d{1,2}):(\d{2})', sub.tariff.time_restriction)
        if match:
            try:
                limit_minutes = int(match.group(1)) * 60 + int(match.group(2))
            except ValueError:
                limit_minutes = None
            training_minutes = training.start_time.hour * 60 + training.start_time.minute
            if limit_minutes is not None and training_minutes >= limit_minutes:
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
    status_filter = request.GET.get('status', '')
    bookings = Booking.objects.select_related('training__trainer__user').filter(client=client)

    if date_filter == 'future':
        bookings = bookings.filter(training__start_time__gte=timezone.now()).order_by('training__start_time')
    elif date_filter == 'past':
        bookings = bookings.filter(training__start_time__lt=timezone.now()).order_by('-training__start_time')
    else:
        bookings = bookings.order_by('-training__start_time')

    if status_filter in dict(Booking.STATUS_CHOICES):
        bookings = bookings.filter(status=status_filter)

    paginator = Paginator(bookings, 10)
    bookings = paginator.get_page(request.GET.get('page'))

    return render(request, 'fitness/my_bookings.html', {
        'bookings': bookings, 'date_filter': date_filter,
        'status_filter': status_filter, 'status_choices': Booking.STATUS_CHOICES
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

    if not booking.can_cancel:
        if is_ajax: return JsonResponse({'success': False, 'message': 'Отмена невозможна: менее 2 часов.'})
        return redirect('my_bookings')

    with transaction.atomic():
        _refund_session(booking)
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
    if rating not in range(1, 6):
        return JsonResponse({'success': False, 'message': 'Оценка должна быть от 1 до 5.'})
    if booking.client == request.user.clientprofile and booking.status == 'ATTENDED':
        booking.rating = rating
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
    paginator = Paginator(trainings, 9)
    trainings = paginator.get_page(request.GET.get('page'))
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

    bookings = Booking.objects.select_related('client__user').filter(training=training).exclude(status='CANCELLED').order_by('created_at')
    paginator = Paginator(bookings, 15)
    bookings = paginator.get_page(request.GET.get('page'))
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

        with transaction.atomic():
            for booking in Booking.objects.filter(training=training, status__in=['PENDING', 'CONFIRMED']):
                _refund_session(booking)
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
        if birth_date:
            try:
                client.birth_date = datetime.strptime(birth_date, '%Y-%m-%d').date()
            except ValueError:
                messages.error(request, 'Некорректная дата рождения.')
                return redirect('profile')
        else:
            client.birth_date = None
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
    today = timezone.now().date()
    start_of_week = _week_start(request)
    week_dates, grid = _week_grid(start_of_week)

    prev_week = (start_of_week - timedelta(days=7)).strftime('%Y-%m-%d')
    next_week = (start_of_week + timedelta(days=7)).strftime('%Y-%m-%d')

    current_week_start = today - timedelta(days=today.weekday())
    list_start = current_week_start - timedelta(weeks=8)
    list_end = current_week_start + timedelta(weeks=26)
    weeks_list = []
    current = list_start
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
    start_of_week = _week_start(request)
    week_dates, grid = _week_grid(start_of_week)

    response = HttpResponse(content_type='text/csv; charset=utf-8-sig')
    response['Content-Disposition'] = 'attachment; filename="schedule_export.csv"'
    writer = csv.writer(response, delimiter=';')

    headers = ['Время'] + [d.strftime('%d.%m (%a)') for d in week_dates]
    writer.writerow(headers)

    for time_slot, days in grid.items():
        row = [time_slot]
        for match in days:
            row.append(f"{match.title} ({match.trainer.user.last_name if match.trainer else '—'})" if match else '')
        writer.writerow(row)
    return response


# --- ДАШБОРД АДМИНА ---
@login_required
def admin_dashboard(request):
    if not request.user.is_staff:
        return redirect('home')

    now = timezone.now()
    today = now.date()
    month_labels = ['Янв', 'Фев', 'Мар', 'Апр', 'Май', 'Июн', 'Июл', 'Авг', 'Сен', 'Окт', 'Ноя', 'Дек']
    month_options = list(enumerate(month_labels, start=1))

    # --- ПЕРИОД: год + необязательный месяц (1..12, пусто = весь год) ---
    current_year = _safe_int(request.GET.get('year'), now.year)
    if not 2000 <= current_year <= 2100:
        current_year = now.year

    selected_month = None
    raw_month = (request.GET.get('month') or '').strip()
    if raw_month:
        month_number = _safe_int(raw_month, 0)
        if 1 <= month_number <= 12:
            selected_month = month_number
        else:
            # Совместимость со старым форматом «YYYY-MM».
            try:
                legacy_period = datetime.strptime(raw_month, '%Y-%m')
            except ValueError:
                legacy_period = None
            if legacy_period and 2000 <= legacy_period.year <= 2100:
                selected_month = legacy_period.month
                current_year = legacy_period.year

    payments_year = Payment.objects.filter(status='SUCCESS', payment_date__year=current_year)

    if selected_month:
        payments_for_chart = payments_year.filter(payment_date__month=selected_month)
        days_in_month = calendar.monthrange(current_year, selected_month)[1]
        labels = [str(day) for day in range(1, days_in_month + 1)]
        period_label = f"{month_labels[selected_month - 1]} {current_year}"
    else:
        payments_for_chart = payments_year
        labels = month_labels
        period_label = f"{current_year} год"

    total_revenue = payments_for_chart.aggregate(Sum('amount'))['amount__sum'] or 0
    payments_count = payments_for_chart.count()
    avg_check = total_revenue / payments_count if payments_count else 0

    revenue_by_month = [0] * len(labels)
    count_by_month = [0] * len(labels)
    for payment in payments_for_chart:
        index = (payment.payment_date.day if selected_month else payment.payment_date.month) - 1
        revenue_by_month[index] += float(payment.amount)
        count_by_month[index] += 1

    best = payments_year.values('payment_date__month').annotate(revenue=Sum('amount')).order_by('-revenue').first()

    # --- СРАВНЕНИЕ С ПРОШЛЫМ ПЕРИОДОМ (месяц к месяцу или год к году) ---
    if selected_month:
        prev_month, prev_year = selected_month - 1, current_year
        if prev_month == 0:
            prev_month, prev_year = 12, current_year - 1
        prev_payments = Payment.objects.filter(
            status='SUCCESS', payment_date__year=prev_year, payment_date__month=prev_month
        )
        prev_label = f"{month_labels[prev_month - 1]} {prev_year}"
    else:
        prev_payments = Payment.objects.filter(status='SUCCESS', payment_date__year=current_year - 1)
        prev_label = f"{current_year - 1} год"

    prev_revenue = prev_payments.aggregate(Sum('amount'))['amount__sum'] or 0
    growth = None
    if prev_revenue:
        growth = round((float(total_revenue) - float(prev_revenue)) / float(prev_revenue) * 100, 1)

    analysis = {
        'period_label': period_label,
        'best_month': month_labels[best['payment_date__month'] - 1] if best else '—',
        'best_revenue': best['revenue'] if best else 0,
        'prev_label': prev_label,
        'prev_revenue': prev_revenue,
        'growth': growth,
    }

    # --- ЗАПИСИ ПЕРИОДА: посещаемость, потери, топы ---
    period_bookings = Booking.objects.filter(training__start_time__year=current_year)
    if selected_month:
        period_bookings = period_bookings.filter(training__start_time__month=selected_month)

    status_counts = {
        row['status']: row['total']
        for row in period_bookings.values('status').annotate(total=Count('id')).order_by()
    }
    bookings_total = sum(status_counts.values())

    attendance = []
    for status_key, label, tone in (
        ('ATTENDED', 'Посещено', 'success'),
        ('MISSED', 'Пропущено', 'warning'),
        ('CANCELLED', 'Отменено', 'danger'),
    ):
        count = status_counts.get(status_key, 0)
        attendance.append({
            'label': label, 'tone': tone, 'count': count,
            'percent': _percent(count, bookings_total),
        })

    # --- ЗАГРУЗКА ТРЕНИРОВОК (вместимость есть в модели Training.capacity) ---
    period_trainings = Training.objects.filter(start_time__year=current_year, is_cancelled=False)
    if selected_month:
        period_trainings = period_trainings.filter(start_time__month=selected_month)

    capacity_total = period_trainings.aggregate(total=Sum('capacity'))['total'] or 0
    occupied_seats = Booking.objects.filter(
        training__in=period_trainings, status__in=['PENDING', 'CONFIRMED', 'ATTENDED', 'MISSED']
    ).count()
    load = {
        'capacity': capacity_total,
        'occupied': occupied_seats,
        'avg_percent': _percent(occupied_seats, capacity_total),
    }

    # --- ТОП-5 НАПРАВЛЕНИЙ И ТОП-5 ТРЕНЕРОВ (агрегация в ORM) ---
    done_bookings = Booking.objects.filter(training__in=period_trainings, status__in=['CONFIRMED', 'ATTENDED'])
    sport_titles = dict(Training.SPORT_CHOICES)

    top_directions = [
        {'name': sport_titles.get(row['training__sport_type'], row['training__sport_type'] or '—'),
         'total': row['total']}
        for row in done_bookings.values('training__sport_type')
        .annotate(total=Count('id')).order_by('-total', 'training__sport_type')[:5]
    ]

    top_trainers = []
    trainer_rows = (
        done_bookings.filter(training__trainer__isnull=False)
        .values('training__trainer_id', 'training__trainer__user__last_name', 'training__trainer__user__first_name')
        .annotate(total=Count('id'))
        .order_by('-total', 'training__trainer__user__last_name')[:5]
    )
    for row in trainer_rows:
        full_name = ' '.join(filter(None, [
            row['training__trainer__user__last_name'], row['training__trainer__user__first_name'],
        ])).strip()
        top_trainers.append({
            'name': full_name or f"Тренер #{row['training__trainer_id']}",
            'total': row['total'],
        })

    # --- ОПЕРАЦИОННЫЕ СИГНАЛЫ (не зависят от периода) ---
    next_week = today + timedelta(days=7)
    active_subs_qs = Subscription.objects.filter(is_active=True, end_date__gte=today)
    operational = [
        {'label': 'Новые заявки с сайта', 'tone': 'danger',
         'hint': 'LeadRequest со статусом «Новая»',
         'value': LeadRequest.objects.filter(status='NEW').count()},
        {'label': 'Истекают в ближайшие 7 дней', 'tone': 'warning',
         'hint': f"Активные абонементы до {next_week.strftime('%d.%m.%Y')}",
         'value': active_subs_qs.filter(end_date__lte=next_week).count()},
        {'label': 'Осталось ≤ 2 занятий', 'tone': 'warning',
         'hint': 'Активные абонементы с малым остатком',
         'value': active_subs_qs.filter(sessions_left__lte=2).count()},
    ]

    tariff_stats = Subscription.objects.filter(
        start_date__year=current_year
    ).values('tariff__name').annotate(
        total_sales=Count('id'), total_revenue=Sum('price')
    ).order_by('-total_sales')

    page = request.GET.get('page')
    table = request.GET.get('table', '')

    subs_list = Subscription.objects.filter(start_date__year=current_year).order_by('-start_date')
    paginator_subs = Paginator(subs_list, 8)
    recent_subs = paginator_subs.get_page(page if table == 'page_subs' else None)

    bookings_list = Booking.objects.select_related('client__user', 'training').all().order_by('-created_at')
    paginator_bookings = Paginator(bookings_list, 5)
    recent_bookings = paginator_bookings.get_page(page if table == 'page_bookings' else None)

    cancelled_list = Training.objects.filter(is_cancelled=True).order_by('-start_time')
    paginator_cancelled = Paginator(cancelled_list, 5)
    cancelled_trainings = paginator_cancelled.get_page(page if table == 'page_cancelled' else None)

    stats = {
        'clients': ClientProfile.objects.count(), 'trainers': TrainerProfile.objects.count(),
        'trainings': Training.objects.filter(start_time__gte=timezone.now(), is_cancelled=False).count(),
        'active_subs': Subscription.objects.filter(is_active=True, end_date__gte=timezone.now().date()).count(),
    }

    return render(request, 'fitness/admin_dashboard.html', {
        'stats': stats,
        'recent_bookings': recent_bookings,
        'cancelled_trainings': cancelled_trainings,
        'recent_subs': recent_subs,
        'current_year': current_year,
        'selected_month': selected_month,
        'month_options': month_options,
        'analysis': analysis,
        'total_revenue': total_revenue,
        'avg_check': avg_check,
        'payments_count': payments_count,
        'tariff_stats': tariff_stats,
        'bookings_total': bookings_total,
        'attendance': attendance,
        'load': load,
        'top_directions': top_directions,
        'top_trainers': top_trainers,
        'operational': operational,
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
        days = _safe_int(request.POST.get('days'), 7)
        sub.frozen_until = timezone.now().date() + timedelta(days=days)
        sub.save()
        messages.success(request, f'Абонемент заморожен на {days} дней.')
        return redirect('my_bookings')
    return render(request, 'fitness/freeze_subscription.html', {'sub': sub})


# --- ПУБЛИЧНЫЕ СТРАНИЦЫ ---
def public_tariffs(request):
    tariff_type = request.GET.get('type', '')
    tariffs = Tariff.objects.all()
    if tariff_type == 'single':
        tariffs = tariffs.filter(period_days__lte=1)
    elif tariff_type == 'day':
        tariffs = tariffs.filter(name__icontains='дневн')
    elif tariff_type == 'full':
        tariffs = tariffs.exclude(period_days__lte=1).exclude(name__icontains='дневн')
    return render(request, 'fitness/public_tariffs.html', {'tariffs': tariffs, 'tariff_type': tariff_type})


def trainer_catalog(request):
    query = request.GET.get('q', '')
    trainers_list = TrainerProfile.objects.select_related('user').all().order_by('id')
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
    sort = request.GET.get('sort', 'date')
    reviews = Review.objects.filter(is_published=True).select_related('client__user')
    if sort == 'rating':
        reviews = reviews.order_by('-rating', '-created_at')
    else:
        reviews = reviews.order_by('-created_at')
    paginator = Paginator(reviews, 9)
    reviews = paginator.get_page(request.GET.get('page'))

    can_review = False
    if request.user.is_authenticated and hasattr(request.user, 'clientprofile'):
        if not Review.objects.filter(client=request.user.clientprofile).exists():
            can_review = True

    if request.method == 'POST':
        if not can_review:
            messages.error(request, 'Оставить отзыв может только клиент, у которого ещё нет отзыва.')
            return redirect('public_reviews')
        rating = _safe_int(request.POST.get('rating'), 0)
        text = request.POST.get('text', '')
        if rating not in range(1, 6) or not text:
            messages.error(request, 'Укажите оценку от 1 до 5 и текст отзыва.')
            return redirect('public_reviews')
        Review.objects.create(client=request.user.clientprofile, rating=rating, text=text, is_published=False)
        messages.success(request, 'Спасибо за отзыв!')
        return redirect('public_reviews')

    return render(request, 'fitness/public_reviews.html', {
        'reviews': reviews, 'can_review': can_review, 'sort': sort
    })


def create_lead(request):
    if request.method == 'POST':
        name, phone, req_type = request.POST.get('name'), request.POST.get('phone'), request.POST.get('type')
        if name and phone:
            if req_type not in dict(LeadRequest.TYPE_CHOICES):
                req_type = 'CALLBACK'
            LeadRequest.objects.create(name=name, phone=phone, request_type=req_type)
            messages.success(request, 'Заявка отправлена!')
            return redirect('home')
        messages.error(request, 'Заполните поля.')
    return render(request, 'fitness/create_lead.html')