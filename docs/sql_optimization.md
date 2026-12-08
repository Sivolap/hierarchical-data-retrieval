# SQL-выборка и её сложность

## Как работает запрос

В одном `WITH RECURSIVE` выполняются два обхода. `ancestors` поднимается от сотрудника к его офису по цепочке родителей.
PostgreSQL может искать каждый родительский узел по первичному ключу `id`.
Затем `office_tree` спускается по дереву офиса, используя индекс `parent_id`,
если планировщик его выбирает. После обхода запрос оставляет сотрудников и
сортирует их по ID.
[SQL в репозитории](../src/tnsr_org/infrastructure/postgres.py)

## Сложность

Рекурсивный обход посещает `O(H + S)` узлов. Здесь `H` — число узлов
от сотрудника до офиса, `S` — размер дерева офиса. Если PostgreSQL ищет
родителей и дочерние узлы через индексы, оценка стоимости обхода —
`O((H + S) log N)`, где `N` — число строк в таблице. При полном сканировании
таблицы на каждом уровне спуска стоимость будет зависеть и от глубины дерева.

Финальное соединение с таблицей и сортировка добавляют свою стоимость.
Например, для `Merge Join` PostgreSQL может пройти по первичному ключу
до `N` строк, даже если дерево офиса небольшое.

## Замеры

На синтетическом наборе из 100 000 строк с индексом `parent_id` медиана времени выполнения для
сотрудника с ID `12` составила **0,083 мс**, а для ID `99912` — **5,622 мс**.
В обоих офисах по 100 узлов, из которых 90 — сотрудники. Во втором случае
для `Merge Join` сканирование по первичному ключу просмотрело все 100 000
строк таблицы. На исходных 19 записях после `ANALYZE` PostgreSQL
использовал `Seq Scan`.

## Варианты оптимизации

- **Обходить только офис и отделы.** После рекурсии выбрать сотрудников
  отдельным `JOIN` по `parent_id`. Это уменьшит рабочую таблицу рекурсии
  в офисах с большим числом сотрудников.
- **Хранить `office_id` у сотрудников.** Сначала узнать офис заданного
  сотрудника по `id`, затем получить сотрудников офиса в порядке `id` через индекс
  `(office_id, id)`. При переносе ветки в другой офис нужно обновить
  `office_id` у всех её сотрудников.

## Приложение

<details>
<summary>Планы выполнения, сравнение индексов и методика замеров</summary>

### Методика и результаты

Планы сняты на PostgreSQL 10.23 после `ANALYZE`. Для каждого ID и варианта
индекса запрос выполнили 18 раз подряд. Первые три запуска прогревали кэш.
Из остальных 15 значений `Execution Time` взята медиана вместе с планом
соответствующего запуска. `Execution Time` показывает время выполнения
запроса внутри PostgreSQL. Время планирования в каждом плане указано
отдельно.

`shared hit` показывает обращения к блокам, уже находившимся в общих
буферах PostgreSQL. `shared read` показывает загрузки блоков в эти буферы.
Оба счётчика взяты из верхнего узла плана.

| Набор и индекс спуска | ID | Узлов в офисе | Сотрудников | Execution Time, мс | shared hit | shared read |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 19 узлов, `parent_id` | 3 | 6 | 3 | 0,042 | 6 | 0 |
| 19 узлов, `parent_id` | 13 | 13 | 7 | 0,044 | 7 | 0 |
| 100 000 узлов, `parent_id` | 12 | 100 | 90 | 0,083 | 325 | 0 |
| 100 000 узлов, `(parent_id, node_type)` | 12 | 100 | 90 | 0,074 | 225 | 0 |
| 100 000 узлов, `parent_id` | 50012 | 100 | 90 | 2,921 | 829 | 0 |
| 100 000 узлов, `(parent_id, node_type)` | 50012 | 100 | 90 | 2,934 | 728 | 0 |
| 100 000 узлов, `parent_id` | 99912 | 100 | 90 | 5,622 | 1332 | 0 |
| 100 000 узлов, `(parent_id, node_type)` | 99912 | 100 | 90 | 5,835 | 1232 | 0 |

### Сравнение индексов

Для ID `12` с составным индексом `shared hit` снизился с 325 до 225.
Условие спуска в обоих планах использовало только `parent_id`.
Фильтр `node_type = 3` применялся при формировании выдачи.
Для среднего и последнего офисов время с двумя индексами было близким.

### Как повторить

Для малого набора импортируйте [пример JSON](../data/organization.json)
в отдельную базу. После импорта обновите статистику в той же базе отдельной
командой.

```sql
ANALYZE tnsr.org_nodes;
```

Возьмите запрос из `list_office_employees`, замените `%s` на `3` или `13`
и добавьте перед ним `EXPLAIN (ANALYZE, BUFFERS, TIMING OFF)`.
Повторите замеры по описанной схеме.

Для большого набора примените [начальную схему](../src/tnsr_org/infrastructure/sql/01-tnsr.sql)
к отдельной пустой базе. Этот SQL создаёт 1 000 офисов по 100 узлов.

```sql
INSERT INTO tnsr.org_nodes (id, parent_id, name, node_type)
SELECT office * 100 + node,
       CASE
           WHEN node = 1 THEN NULL
           WHEN node = 2 THEN office * 100 + 1
           WHEN node <= 10 THEN office * 100 + 2
           ELSE office * 100 + 2 + (node - 11) % 9
       END,
       'Узел ' || (office * 100 + node),
       CASE WHEN node = 1 THEN 1 WHEN node <= 10 THEN 2 ELSE 3 END
FROM generate_series(0, 999) AS offices(office)
CROSS JOIN generate_series(1, 100) AS nodes(node);

ANALYZE tnsr.org_nodes;
```

Там же снимите планы для `12`, `50012` и `99912`. Замените индекс спуска
в отдельной базе, обновите статистику и повторите замеры для тех же ID.

```sql
DROP INDEX tnsr.org_nodes_parent_id_idx;
CREATE INDEX org_nodes_parent_type_idx ON tnsr.org_nodes (parent_id, node_type);
ANALYZE tnsr.org_nodes;
```

### План на 19 узлах для ID 3

```text
Sort  (cost=48.62..48.64 rows=10 width=30) (actual rows=3 loops=1)
  Sort Key: node.id
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=6
  CTE ancestors
    ->  Recursive Union  (cost=0.00..19.95 rows=101 width=10) (actual rows=3 loops=1)
          Buffers: shared hit=2
          ->  Seq Scan on org_nodes  (cost=0.00..1.28 rows=1 width=10) (actual rows=1 loops=1)
                Filter: ((id = '3'::smallint) AND (node_type = 3))
                Rows Removed by Filter: 18
                Buffers: shared hit=1
          ->  Hash Join  (cost=1.43..1.66 rows=10 width=10) (actual rows=1 loops=3)
                Hash Cond: (child.parent_id = parent.id)
                Buffers: shared hit=1
                ->  WorkTable Scan on ancestors child  (cost=0.00..0.20 rows=10 width=4) (actual rows=1 loops=3)
                ->  Hash  (cost=1.19..1.19 rows=19 width=10) (actual rows=19 loops=1)
                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                      Buffers: shared hit=1
                      ->  Seq Scan on org_nodes parent  (cost=0.00..1.19 rows=19 width=10) (actual rows=19 loops=1)
                            Buffers: shared hit=1
  CTE office_tree
    ->  Recursive Union  (cost=0.00..23.25 rows=171 width=4) (actual rows=6 loops=1)
          Buffers: shared hit=5
          ->  CTE Scan on ancestors  (cost=0.00..2.27 rows=1 width=4) (actual rows=1 loops=1)
                Filter: (node_type = 1)
                Rows Removed by Filter: 2
                Buffers: shared hit=2
          ->  Hash Join  (cost=0.33..1.76 rows=17 width=4) (actual rows=2 loops=3)
                Hash Cond: (child_1.parent_id = parent_1.id)
                Buffers: shared hit=3
                ->  Seq Scan on org_nodes child_1  (cost=0.00..1.19 rows=19 width=8) (actual rows=19 loops=3)
                      Buffers: shared hit=3
                ->  Hash  (cost=0.20..0.20 rows=10 width=4) (actual rows=2 loops=3)
                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                      ->  WorkTable Scan on office_tree parent_1  (cost=0.00..0.20 rows=10 width=4) (actual rows=2 loops=3)
  ->  Hash Join  (cost=1.36..5.24 rows=10 width=30) (actual rows=3 loops=1)
        Hash Cond: (office_tree.id = node.id)
        Buffers: shared hit=6
        ->  CTE Scan on office_tree  (cost=0.00..3.42 rows=171 width=4) (actual rows=6 loops=1)
              Buffers: shared hit=5
        ->  Hash  (cost=1.24..1.24 rows=10 width=30) (actual rows=10 loops=1)
              Buckets: 1024  Batches: 1  Memory Usage: 9kB
              Buffers: shared hit=1
              ->  Seq Scan on org_nodes node  (cost=0.00..1.24 rows=10 width=30) (actual rows=10 loops=1)
                    Filter: (node_type = 3)
                    Rows Removed by Filter: 9
                    Buffers: shared hit=1
Planning time: 0.055 ms
Execution time: 0.042 ms
```

### План на 100 000 узлах для ID 99912, индекс по parent_id

```text
Merge Join  (cost=1814.69..5637.90 rows=948 width=18) (actual rows=90 loops=1)
  Merge Cond: (node.id = office_tree.id)
  Buffers: shared hit=1332
  CTE ancestors
    ->  Recursive Union  (cost=0.29..843.33 rows=101 width=10) (actual rows=4 loops=1)
          Buffers: shared hit=12
          ->  Index Scan using org_nodes_pkey on org_nodes  (cost=0.29..8.31 rows=1 width=10) (actual rows=1 loops=1)
                Index Cond: (id = 99912)
                Filter: (node_type = 3)
                Buffers: shared hit=3
          ->  Nested Loop  (cost=0.29..83.30 rows=10 width=10) (actual rows=1 loops=4)
                Buffers: shared hit=9
                ->  WorkTable Scan on ancestors child  (cost=0.00..0.20 rows=10 width=4) (actual rows=1 loops=4)
                ->  Index Scan using org_nodes_pkey on org_nodes parent  (cost=0.29..8.31 rows=1 width=10) (actual rows=1 loops=4)
                      Index Cond: (id = child.parent_id)
                      Buffers: shared hit=9
  CTE office_tree
    ->  Recursive Union  (cost=0.00..897.30 rows=1051 width=4) (actual rows=100 loops=1)
          Buffers: shared hit=331
          ->  CTE Scan on ancestors  (cost=0.00..2.27 rows=1 width=4) (actual rows=1 loops=1)
                Filter: (node_type = 1)
                Rows Removed by Filter: 3
                Buffers: shared hit=12
          ->  Nested Loop  (cost=0.42..87.40 rows=105 width=4) (actual rows=25 loops=4)
                Buffers: shared hit=319
                ->  WorkTable Scan on office_tree parent_1  (cost=0.00..0.20 rows=10 width=4) (actual rows=25 loops=4)
                ->  Index Scan using org_nodes_parent_id_idx on org_nodes child_1  (cost=0.42..8.61 rows=11 width=8) (actual rows=1 loops=100)
                      Index Cond: (parent_id = parent_1.id)
                      Buffers: shared hit=319
  ->  Index Scan using org_nodes_pkey on org_nodes node  (cost=0.29..3583.29 rows=90190 width=18) (actual rows=90000 loops=1)
        Filter: (node_type = 3)
        Rows Removed by Filter: 10000
        Buffers: shared hit=1001
  ->  Sort  (cost=73.77..76.39 rows=1051 width=4) (actual rows=100 loops=1)
        Sort Key: office_tree.id
        Sort Method: quicksort  Memory: 29kB
        Buffers: shared hit=331
        ->  CTE Scan on office_tree  (cost=0.00..21.02 rows=1051 width=4) (actual rows=100 loops=1)
              Buffers: shared hit=331
Planning time: 0.045 ms
Execution time: 5.622 ms
```

</details>
