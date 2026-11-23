. Создать виртуальное окружение

Windows (PowerShell):
powershell

python -m venv venv
venv\Scripts\activate

Linux / macOS:
bash

python3 -m venv venv
source venv/bin/activate

3. Установить зависимости
bash

pip install -r requirements.txt

Если файла requirements.txt нет, установи Django вручную:
bash

pip install django
pip freeze > requirements.txt

4. Применить миграции (создать базу данных)
bash

python manage.py makemigrations
python manage.py migrate

5. Создать администратора
bash

python manage.py createsuperuser

Введи логин, email (можно пропустить) и пароль.
6. (Опционально) Заполнить базу тестовыми данными
bash

python manage.py seed_data

Создаст:

    Тренера: trainer1 / 12345

    Клиента: client1 / 12345

    Тестовую тренировку «Утренний бокс»

7. Запустить сервер
bash

python manage.py runserver

Открыть в браузере: http://127.0.0.1:8000/
🧹 Сброс базы данных (если нужно начать заново)
Вариант 1: Полный сброс (рекомендуется для тестов)
bash

# Остановить сервер (Ctrl + C)
# Удалить файл базы данных
rm db.sqlite3          # Linux / macOS
del db.sqlite3         # Windows (cmd)
Remove-Item db.sqlite3 # Windows (PowerShell)

# Применить миграции заново
python manage.py migrate

# Создать администратора заново
python manage.py createsuperuser

# (Опционально) Заполнить тестовыми данными
python manage.py seed_data

Вариант 2: Сброс только приложения fitness
bash

# Удалить миграции приложения (кроме __init__.py)
rm -rf fitness/migrations/0*.py

# Удалить базу
rm db.sqlite3

# Создать миграции заново
python manage.py makemigrations fitness
python manage.py migrate

🔑 Роли пользователей
Роль	Как получить	Возможности
Клиент	Регистрация на сайте	Просмотр расписания, покупка абонемента, запись на тренировки, отмена записи, редактирование профиля
Тренер	Создаётся админом в админке + привязка TrainerProfile	Просмотр своих тренировок, списка записавшихся, отметка «Пришёл / Не пришёл»
Администратор	createsuperuser + is_staff=True	Всё выше + управление через админку, дашборд, подтверждение заявок на абонементы
📂 Структура проекта
text

Sadulloev_Bushido_Kursovaya/
├── main/                      # Настройки Django
│   ├── settings.py            # Конфигурация
│   ├── urls.py                # Главные маршруты
│   ├── wsgi.py
│   └── asgi.py
├── fitness/                   # Основное приложение
│   ├── models.py              # Модели БД
│   ├── views.py               # Логика (контроллеры)
│   ├── urls.py                # Маршруты приложения
│   ├── admin.py               # Настройка админки
│   ├── forms.py               # Формы (регистрация)
│   ├── migrations/            # Миграции БД
│   ├── management/            # Кастомные команды
│   │   └── commands/
│   │       └── seed_data.py   # Заполнение тестовыми данными
│   └── templates/
│       ├── fitness/           # Шаблоны приложения
│       │   ├── base.html
│       │   ├── home.html
│       │   ├── register.html
│       │   ├── my_bookings.html
│       │   ├── profile.html
│       │   ├── buy_subscription.html
│       │   ├── admin_dashboard.html
│       │   ├── trainer_dashboard.html
│       │   └── training_details.html
│       └── registration/
│           └── login.html     # Страница входа
├── db.sqlite3                 # База данных (создаётся автоматически)
├── manage.py
├── requirements.txt
└── README.md

🗄 Модели базы данных
Модель	Назначение	Ключевые поля
ClientProfile	Профиль клиента	user (OneToOne), phone, birth_date
TrainerProfile	Профиль тренера	user (OneToOne), specialization, experience
Subscription	Абонемент	client, start_date, end_date, sessions_left, is_active
SubscriptionRequest	Заявка на покупку абонемента	client, tariff, status
Training	Тренировка	title, trainer, start_time, duration, capacity, price
Booking	Запись на тренировку	client, training, status, created_at
Связи между моделями

    ClientProfile ↔ User — один к одному.

    TrainerProfile ↔ User — один к одному.

    Subscription → ClientProfile — многие к одному.

    Training → TrainerProfile — многие к одному.

    Booking → ClientProfile + Training — уникальная пара (нельзя записаться дважды).

✅ Основные сценарии работы
Сценарий 1: Клиент записывается на тренировку

    Клиент регистрируется на сайте.

    Заходит в раздел «💳 Купить абонемент» и выбирает тариф.

    Администратор подтверждает заявку на дашборде.

    У клиента появляется активный абонемент.

    На главной странице клиент записывается на тренировку — с абонемента списывается 1 занятие.

    При необходимости клиент может отменить запись — занятие возвращается на абонемент.

Сценарий 2: Тренер отмечает посещаемость

    Тренер входит в систему.

    Переходит в «⚡ Кабинет тренера».

    Открывает нужную тренировку и видит список записавшихся.

    Нажимает «Пришёл» или «Не пришёл».

Сценарий 3: Администратор управляет системой

    Заходит в «📊 Дашборд» — видит статистику и новые заявки.

    Подтверждает заявки на абонементы.

    Через /admin/ управляет пользователями, тренировками, записями.

📋 Полезные команды
Django
bash

# Запуск сервера разработки
python manage.py runserver

# Запуск на другом порту
python manage.py runserver 8001

# Создание миграций
python manage.py makemigrations

# Применение миграций
python manage.py migrate

# Создание администратора
python manage.py createsuperuser

# Список всех маршрутов
python manage.py show_urls

# Открыть Django shell
python manage.py shell

# Проверка на ошибки в проекте
python manage.py check

# Сбор статики (для продакшена)
python manage.py collectstatic

# Заполнить базу тестовыми данными
python manage.py seed_data

# Выгрузить данные из базы в JSON (фикстура)
python manage.py dumpdata fitness > fitness/fixtures/data.json

# Загрузить данные из фикстуры
python manage.py loaddata fitness/fixtures/data.json

Виртуальное окружение
bash

# Создать
python -m venv venv

# Активировать (Windows PowerShell)
venv\Scripts\activate

# Активировать (Linux / macOS)
source venv/bin/activate

# Деактивировать
deactivate

Установка пакетов
bash

# Установить Django
pip install django

# Установить из requirements.txt
pip install -r requirements.txt

# Сохранить текущие зависимости
pip freeze > requirements.txt

# Обновить pip
python -m pip install --upgrade pip

🧪 Тестовые аккаунты

После выполнения команды python manage.py seed_data:
Логин	Пароль	Роль
trainer1	12345	Тренер
client1	12345	Клиент

Для администратора создай своего через createsuperuser.
🐛 Возможные ошибки и их решение
no such table: fitness_training

Причина: не применены миграции после добавления моделей.
Решение:
bash

python manage.py makemigrations fitness
python manage.py migrate

TemplateDoesNotExist: registration/login.html

Причина: шаблон входа лежит не в папке registration.
Решение: создай файл fitness/templates/registration/login.html. Django ищет его именно по этому пути.
Unclosed tag on line X: 'if'. Looking for one of: endif

Причина: в шаблоне открыт {% if %}, но нет {% endif %}.
Решение: проверь парность тегов в HTML-файле.
RelatedObjectDoesNotExist: User has no clientprofile

Причина: пользователь не имеет профиля клиента.
Решение: создавай пользователя через регистрацию, а не через админку. Либо вручную привяжи ClientProfile в админке.
NoReverseMatch: Reverse for 'profile' not found

Причина: в urls.py отсутствует маршрут с именем profile.
Решение: проверь, что в fitness/urls.py есть строка:
python

path('profile/', views.profile, name='profile'),

Unknown command: 'seed_data'

Причина: папка называется managment (опечатка) или нет __init__.py.
Решение: папка должна называться management, и в ней должен быть файл __init__.py:
text

fitness/management/__init__.py
fitness/management/commands/__init__.py
fitness/management/commands/seed_data.py

Порт 8000 занят

Решение: запусти на другом порту:
bash

python manage.py runserver 8001

📝 Примечания

    База данных SQLite создаётся автоматически при выполнении migrate.

    Для полного сброса базы удали файл db.sqlite3 и повтори makemigrations + migrate.

    Стили Bootstrap подключены через CDN — при первом запуске нужен интернет.

    Если порт 8000 занят, запусти сервер на другом порту.

    Для входа в админку используй /admin/.