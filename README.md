# Brilliant • ТРПО • Николай Кажан, ИСИТ 2520

Рабочая папка для Windows CMD. Нужен запущенный Docker Desktop в режиме Linux containers с Compose v2. Интернет нужен для первой сборки и загрузки интерфейса Swagger. Порт 8000 должен быть свободен. Если запущен старый Uvicorn, остановите его Ctrl+C.

1. START.cmd или docker compose up -d --build --wait
2. docker compose ps
3. http://127.0.0.1:8000/docs — Swagger UI. Корень перенаправляет сюда. Если браузер открылся раньше готовности API, обновите страницу. http://127.0.0.1:8000/openapi.yaml — контракт магазина, /openapi.json включает также ЛР3.
4. http://127.0.0.1:8000/api/v1/products — каталог. Прежний POST /api/v1/lab3/invert принимает {"bits":"00101"}.
5. TEST.cmd — прогон в отдельной временной БД, затем открытие протокола. Команды можно показать в CMD.

    docker compose exec -T api python tests.py --export
    docker compose cp api:/app/protocol.html protocol.html
    start protocol.html

6. DEMO.cmd — реальная выдача 3303 с повторным запросом. Запустить один раз на свежих данных. SQL отдельно в CMD:

    docker compose exec -T db psql -U postgres -d brilliant < check.sql
    docker compose exec -T api python demo.py
    docker compose exec -T db psql -U postgres -d brilliant < check.sql

7. docker compose down останавливает проект, сохраняя том. Для новой записи с чистыми данными после остановки выполните set COMPOSE_PROJECT_NAME=brilliant_take2 в новом окне CMD и повторите шаги в этом окне, меняя имя для каждого дубля. Уже использованный заказ возвращает 409.

## Доступ

Гость не передаёт заголовок. POST /api/v1/auth/login без X-User-Id, тело {"email":"admin@brilliant.by","password":"Admin12345!"}. Скопируйте data.id в X-User-Id для защищённых запросов. В исходных данных активны следующие сессии.

- Администратор 11111111-1111-4111-8111-111111111101
- Оператор 11111111-1111-4111-8111-111111111102
- Покупатель 11111111-1111-4111-8111-111111111104

Упрощённая авторизация, подтверждение и смена пароля по email предусмотрены ТЗ. Используйте только учебные данные и изолированную среду. Не открывайте стенд в интернет без ограничения доступа. Лимит по умолчанию 120 запросов за 10 секунд на IP в одном процессе.

## Без Docker

PostgreSQL 16 и Python 3.12. В CMD из корня проекта последовательно выполните команды для нового экземпляра. Пароль замените на свой, в URL используйте процентное кодирование спецсимволов.

    psql -U postgres -d postgres -f create_database.sql
    psql -U postgres -d brilliant -v ON_ERROR_STOP=1 -f sql/01_schema.sql -f sql/02_seed.sql
    py -3.12 -m venv .venv
    .venv\Scripts\python -m pip install -r requirements.txt
    set DATABASE_URL=postgresql://postgres:postgres@localhost/brilliant
    .venv\Scripts\python tests.py --export
    .venv\Scripts\python -m uvicorn app:app --host 127.0.0.1 --port 8000

Тестовой роли нужен CREATEDB. Тесты не запускайте с флагом -O. Для demo.py во втором окне повторите set DATABASE_URL и выполните .venv\Scripts\python demo.py. SQL инициализации предназначен для пустой БД. В Docker базу создаёт POSTGRES_DB, затем скрипты выполняются автоматически при первом запуске.

## Развёртывание на отдельном сервере

На сервере с Docker Compose загрузите проект из Git, задайте собственный DB_PASSWORD из букв и цифр в .env до первого запуска. Выполните docker compose up -d --build --wait и docker compose logs api. Доступ к приватному стенду возможен через SSH-туннель с компьютера проверяющего (ssh -L 8000:127.0.0.1:8000 user@host). Для внешней ссылки настройте защищённый HTTPS-прокси на 127.0.0.1:8000 и проверьте /docs и /api/v1/products извне. БД не публикуется. При необходимости публикации образа в Docker Hub выполните docker login, docker build -t USERNAME/brilliant:1.0 . и docker push USERNAME/brilliant:1.0, заменив USERNAME. В образ входят учебные данные.
