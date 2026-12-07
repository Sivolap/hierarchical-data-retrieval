# tnsr-org-cli

Команда `tnsr-org` загружает офисы, отделы и сотрудников из JSON в PostgreSQL.<br>
По ID сотрудника можно получить список всех сотрудников его офиса.
[Задание](docs/Задание_Python_иерархическое_обновление.docx)

## Запуск

Установите uv и запустите Docker с Compose. uv подберёт Python 3.12 по
`.python-version` и создаст окружение `.venv`.

```bash
uv sync --locked
cp .env.example .env
docker compose up -d --wait db
uv run --locked --env-file .env tnsr-org import data/organization.json
uv run --locked --env-file .env tnsr-org employees 3
```

Первый импорт добавит 19 записей. Повторный импорт того же файла даст
три нуля. Команда `tnsr-org employees 3` выведет три имени.

```text
Иванов
Сидоров
Петров
```

Импорт принимает **полный снимок**. Если в новом файле остался один офис,
узлы остальных офисов будут удалены из справочника.

## Команды

| Команда | Аргументы и результат |
| --- | --- |
| `tnsr-org import FILE` | `FILE` — обязательный путь к JSON-файлу. Применяет снимок и печатает, сколько записей добавлено, обновлено и удалено. |
| `tnsr-org employees ID` | `ID` — целое число от 1 до 2147483647. Печатает имена всех сотрудников его офиса в порядке ID, по одному имени на строку. |
| `tnsr-org --version` | Печатает версию установленного пакета. |
| `tnsr-org --help` | Показывает список команд и общие флаги. |
| `tnsr-org import --help`, `tnsr-org employees --help` | Показывает параметры выбранной команды. |

Имя сохраняется как в JSON. В списке сотрудников переносы внутри имени
заменяются пробелами, чтобы каждый сотрудник занимал одну строку.

Общий флаг `--verbose` или `-v` ставится перед подкомандой. Он включает
`DEBUG` и имеет приоритет над `LOG_LEVEL`. По умолчанию используется
уровень `WARNING`.

```bash
uv run --locked --env-file .env tnsr-org -v employees 3
```

Для импорта и поиска нужен `DATABASE_URL`. В примере выше `uv` загружает
настройки из `.env`. Справка и версия доступны без базы.


## Проверки

Модульные тесты, линтер и проверка типов работают без базы.

```bash
uv run --locked pytest -q tests/unit
uv run --locked ruff check .
MYPYPATH=src uv run --locked mypy --explicit-package-bases src tests
```

Для интеграционных тестов один раз создайте `org_test` в том же контейнере.
Её адрес задан в `TEST_DATABASE_URL` в примере `.env`. Тесты записывают и
очищают данные в этой отдельной базе.

```bash
docker compose exec db createdb -U org org_test
uv run --locked --env-file .env pytest -q -rs
```

При запуске без `TEST_DATABASE_URL` интеграционные тесты пропускаются.
`--env-file .env` передаёт эту переменную из `.env` в окружение pytest.
Флаг `-rs` показывает причины пропусков в итоговой сводке.

## Документация

- [Как устроен проект](docs/architecture.md)
- [SQL-запрос, замеры и варианты оптимизации](docs/sql_optimization.md)
