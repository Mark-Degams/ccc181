# Week 6 performance: indexes and EXPLAIN ANALYZE

Data: 50 test users + 200,000 tickets over 90 days, then `ANALYZE tickets;`. The brief's plain `INSERT` was adapted so that served tickets also get `called_at` and `served_at`, because the CHECK constraints `ck_tickets_called_time` and `ck_tickets_served_time` require them.

## Query measured (the waiting line of one service)

```sql
EXPLAIN ANALYZE
SELECT id FROM tickets
WHERE service_id = 2 AND status = 'waiting'
ORDER BY created_at, id;
```

## Before (no index)

```
                                                    QUERY PLAN                                                    
------------------------------------------------------------------------------------------------------------------
 Sort  (cost=5138.52..5155.32 rows=6723 width=12) (actual time=50.478..51.193 rows=6685 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 401kB
   ->  Seq Scan on tickets  (cost=0.00..4711.10 rows=6723 width=12) (actual time=1.320..46.825 rows=6685 loops=1)
         Filter: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Rows Removed by Filter: 193322
 Planning Time: 0.598 ms
 Execution Time: 51.879 ms
(8 rows)
```

## Indexes (migration `e6320e603a1b_add_ticket_indexes.py`)

| Index | For which query | Why this shape |
| --- | --- | --- |
| `ix_tickets_user_id` | Joining tickets to users | Foreign keys are not indexed automatically |
| `ix_tickets_waiting` (`service_id`, `created_at`) `WHERE status = 'waiting'` | Waiting line per service, position in line | Partial (only waiting rows) and composite (equality column first, then the sort column) |
| `ix_tickets_created_at` | Daily summary | Range / grouping on a date |

## After

```
                                                               QUERY PLAN                                                                
-----------------------------------------------------------------------------------------------------------------------------------------
 Sort  (cost=2399.65..2416.45 rows=6723 width=12) (actual time=23.408..23.987 rows=6685 loops=1)
   Sort Key: created_at, id
   Sort Method: quicksort  Memory: 401kB
   ->  Bitmap Heap Scan on tickets  (cost=160.39..1972.24 rows=6723 width=12) (actual time=5.947..12.883 rows=6685 loops=1)
         Recheck Cond: ((service_id = 2) AND ((status)::text = 'waiting'::text))
         Heap Blocks: exact=1687
         ->  Bitmap Index Scan on ix_tickets_waiting  (cost=0.00..158.71 rows=6723 width=0) (actual time=5.605..5.606 rows=6685 loops=1)
               Index Cond: (service_id = 2)
 Planning Time: 6.159 ms
 Execution Time: 24.994 ms
(10 rows)
```

## Comparison

Before, PostgreSQL did a `Seq Scan on tickets` and read all 200,007 rows, removing 193,322 of them with the filter. After, it uses a `Bitmap Index Scan on ix_tickets_waiting` and reads only the 6,685 matching rows, so the execution time dropped from 51.879 ms to 24.994 ms, about twice as fast. The `Sort` step is still there, because a bitmap scan does not return rows in order. Indexes are not free: each one takes disk space and makes every `INSERT` and `UPDATE` a little slower, so I added them only for queries the app runs.