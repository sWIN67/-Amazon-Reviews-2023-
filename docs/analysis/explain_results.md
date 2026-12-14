# EXPLAIN ANALYZE: до и после создания индексов (Этап 7)

Методика: перед каждой фазой контейнер перезапускался
(чистый shared_buffers), в начале фазы — pg_stat_statements_reset().

| Запрос | Индекс | Время до (ms) | Время после (ms) | Тип сканирования до/после |
| --- | --- | --- | --- | --- |
| Q3 категории с негативом (JOIN+GROUP BY по review) | idx_review_ts_brin (BRIN по дате) | 1516.205 | 1754.68 | Seq Scan → Seq Scan/Index Only Scan |
| Q6 динамика отзывов продавца (партиции + B-tree) | idx_product_seller (B-tree) | 874.228 | 697.461 | Seq Scan → Seq Scan/Index Scan/Bitmap Heap Scan/Bitmap Index Scan |
| Q7 полнотекстовый поиск названия (GIN) | idx_product_title_gin (GIN) | 147.255 | 1.434 | Seq Scan → Index Scan/Bitmap Heap Scan/Bitmap Index Scan |
| Q1 ТОП-5 по прибыли (CTE+JOIN платежей) | idx_payment_contract (B-tree) | 110.839 | 77.601 | Seq Scan → Seq Scan |
| Q2 залог < 80% (оконные функции) | idx_collateral_contract (B-tree) | 26.649 | 25.004 | Seq Scan → Index Scan |

## Полные планы выполнения

### Q3 категории с негативом (JOIN+GROUP BY по review) — фаза before
Buffers: Buffers: shared hit=57 read=43204, temp read=21525 written=21660
```
Limit  (cost=178726.81..178726.86 rows=20 width=66) (actual time=1317.242..1336.145 rows=20 loops=1)
  Buffers: shared hit=57 read=43204, temp read=21525 written=21660
  I/O Timings: shared read=493.188, temp read=28.474 write=199.717
  ->  Sort  (cost=178726.81..178727.58 rows=308 width=66) (actual time=1259.436..1278.336 rows=20 loops=1)
        Sort Key: (count(*) FILTER (WHERE (r.rating <= '2'::numeric))) DESC
        Sort Method: top-N heapsort  Memory: 27kB
        Buffers: shared hit=57 read=43204, temp read=21525 written=21660
        I/O Timings: shared read=493.188, temp read=28.474 write=199.717
        ->  Finalize GroupAggregate  (cost=178465.27..178718.62 rows=308 width=66) (actual time=1258.083..1278.250 rows=193 loops=1)
              Group Key: cat.category_name
              Filter: (count(*) >= 1000)
              Rows Removed by Filter: 460
              Buffers: shared hit=54 read=43204, temp read=21525 written=21660
              I/O Timings: shared read=493.188, temp read=28.474 write=199.717
              ->  Gather Merge  (cost=178465.27..178680.89 rows=1848 width=66) (actual time=1258.043..1277.429 rows=1744 loops=1)
                    Workers Planned: 2
                    Workers Launched: 2
                    Buffers: shared hit=54 read=43204, temp read=21525 written=21660
                    I/O Timings: shared read=493.188, temp read=28.474 write=199.717
                    ->  Sort  (cost=177465.25..177467.56 rows=924 width=66) (actual time=1233.988..1235.004 rows=581 loops=3)
                          Sort Key: cat.category_name
                          Sort Method: quicksort  Memory: 95kB
                          Buffers: shared hit=54 read=43204, temp read=21525 written=21660
                          I/O Timings: shared read=493.188, temp read=28.474 write=199.717
                          Worker 0:  Sort Method: quicksort  Memory: 96kB
                          Worker 1:  Sort Method: quicksort  Memory: 95kB
                          ->  Partial HashAggregate  (cost=177408.18..177419.73 rows=924 width=66) (actual time=1233.081..1234.270 rows=581 loops=3)
                                Group Key: cat.category_name
                                Batches: 1  Memory Usage: 321kB
                                Buffers: shared hit=38 read=43204, temp read=21525 written=21660
                                I/O Timings: shared read=493.188, temp read=28.474 write=199.717
                                Worker 0:  Batches: 1  Memory Usage: 321kB
                                Worker 1:  Batches: 1  Memory Usage: 321kB
                                ->  Hash Join  (cost=115321.07..166817.46 rows=847258 width=23) (actual time=749.329..1055.871 rows=770014 loops=3)
                                      Hash Cond: (pc.category_id = cat.category_id)
                                      Buffers: shared hit=38 read=43204, temp read=21525 written=21660
                                      I/O Timings: shared read=493.188, temp read=28.474 write=199.717
                                      ->  Parallel Hash Join  (cost=115293.28..164555.42 rows=847258 width=9) (actual time=715.621..914.751 rows=770014 loops=3)
                                            Hash Cond: ((pc.product_asin)::text = (p.parent_asin)::text)
                                            Buffers: shared read=43199, temp read=21525 written=21660
                                            I/O Timings: shared read=492.474, temp read=28.474 write=199.717
                                            ->  Parallel Seq Scan on product_category pc  (cost=0.00..27680.65 rows=1203265 width=15) (actual time=7.576..133.450 rows=962612 loops=3)
                                                  Buffers: shared read=15648
                                                  I/O Timings: shared read=177.738
                                            ->  Parallel Hash  (cost=110239.13..110239.13 rows=261372 width=27) (actual time=414.452..415.435 rows=206420 loops=3)
                                                  Buckets: 131072  Batches: 8  Memory Usage: 6016kB
                                                  Buffers: shared read=27551, temp read=5696 written=8924
                                                  I/O Timings: shared read=314.736, temp read=7.996 write=73.190
                                                  ->  Parallel Hash Join  (cost=30668.95..110239.13 rows=261372 width=27) (actual time=293.834..362.256 rows=206420 loops=3)
                                                        Hash Cond: ((r.parent_asin)::text = (p.parent_asin)::text)
                                                        Buffers: shared read=27551, temp read=5696 written=5768
                                                        I/O Timings: shared read=314.736, temp read=7.996 write=48.847
                                                        ->  Parallel Append  (cost=0.00..74516.98 rows=261410 width=16) (actual time=0.697..80.807 rows=206420 loops=3)
                                                              Buffers: shared read=7047
                                                              I/O Timings: shared read=116.780
                                                              Subplans Removed: 264
                                                              ->  Parallel Seq Scan on review_2022_12 r_12  (cost=0.00..1335.68 rows=41970 width=16) (actual time=0.629..21.297 rows=71356 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=811
                                                                    I/O Timings: shared read=12.268
                                                              ->  Parallel Seq Scan on review_2023_01 r_13  (cost=0.00..1309.37 rows=41145 width=16) (actual time=0.756..23.188 rows=69954 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=795
                                                                    I/O Timings: shared read=12.519
                                                              ->  Parallel Seq Scan on review_2022_11 r_11  (cost=0.00..1056.90 rows=33188 width=16) (actual time=0.588..16.963 rows=56426 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=642
                                                                    I/O Timings: shared read=9.817
                                                              ->  Parallel Seq Scan on review_2023_03 r_15  (cost=0.00..945.10 rows=29685 width=16) (actual time=0.612..15.129 rows=50470 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=574
                                                                    I/O Timings: shared read=8.518
                                                              ->  Parallel Seq Scan on review_2022_01 r_1  (cost=0.00..813.19 rows=25533 width=16) (actual time=0.503..13.099 rows=43410 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=494
                                                                    I/O Timings: shared read=7.680
                                                              ->  Parallel Seq Scan on review_2022_10 r_10  (cost=0.00..811.96 rows=25514 width=16) (actual time=0.350..12.419 rows=43378 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=493
                                                                    I/O Timings: shared read=7.203
                                                              ->  Parallel Seq Scan on review_2023_02 r_14  (cost=0.00..800.12 rows=25127 width=16) (actual time=0.624..13.032 rows=42720 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=486
                                                                    I/O Timings: shared read=7.087
                                                              ->  Parallel Seq Scan on review_2022_08 r_8  (cost=0.00..607.22 rows=19056 width=16) (actual time=0.522..10.360 rows=32398 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=369
                                                                    I/O Timings: shared read=5.779
                                                              ->  Parallel Seq Scan on review_2022_09 r_9  (cost=0.00..539.60 rows=16926 width=16) (actual time=0.224..3.058 rows=9593 loops=3)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=328
                                                                    I/O Timings: shared read=5.011
                                                              ->  Parallel Seq Scan on review_2022_07 r_7  (cost=0.00..523.56 rows=16443 width=16) (actual time=0.643..8.406 rows=27956 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=318
                                                                    I/O Timings: shared read=5.142
                                                              ->  Parallel Seq Scan on review_2022_04 r_4  (cost=0.00..493.96 rows=15515 width=16) (actual time=0.512..7.373 rows=26379 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=300
                                                                    I/O Timings: shared read=4.437
                                                              ->  Parallel Seq Scan on review_2022_03 r_3  (cost=0.00..490.26 rows=15379 width=16) (actual time=0.528..8.440 rows=26148 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=298
                                                                    I/O Timings: shared read=4.865
                                                              ->  Parallel Seq Scan on review_2022_02 r_2  (cost=0.00..465.87 rows=14628 width=16) (actual time=0.479..6.518 rows=24870 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=283
                                                                    I/O Timings: shared read=3.845
                                                              ->  Parallel Seq Scan on review_2022_05 r_5  (cost=0.00..444.60 rows=13967 width=16) (actual time=0.893..8.610 rows=23746 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=270
                                                                    I/O Timings: shared read=5.098
                                                              ->  Parallel Seq Scan on review_2022_06 r_6  (cost=0.00..423.22 rows=13296 width=16) (actual time=0.559..7.182 rows=22606 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=257
                                                                    I/O Timings: shared read=4.103
                                                              ->  Parallel Seq Scan on review_2023_04 r_16  (cost=0.00..404.88 rows=12709 width=16) (actual time=2.748..9.923 rows=21607 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=246
                                                                    I/O Timings: shared read=7.486
                                                              ->  Parallel Seq Scan on review_2023_05 r_17  (cost=0.00..70.31 rows=2185 width=16) (actual time=0.346..2.159 rows=3714 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=43
                                                                    I/O Timings: shared read=1.464
                                                              ->  Parallel Seq Scan on review_2023_06 r_18  (cost=0.00..27.78 rows=862 width=16) (actual time=0.620..1.598 rows=1466 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=17
                                                                    I/O Timings: shared read=1.410
                                                              ->  Parallel Seq Scan on review_2023_07 r_19  (cost=0.00..20.78 rows=622 width=16) (actual time=0.493..1.453 rows=1058 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=13
                                                                    I/O Timings: shared read=1.241
                                                              ->  Parallel Seq Scan on review_2023_08 r_20  (cost=0.00..14.65 rows=452 width=16) (actual time=0.455..1.281 rows=768 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=9
                                                                    I/O Timings: shared read=1.148
                                                              ->  Parallel Seq Scan on review_2023_09 r_21  (cost=0.00..1.39 rows=31 width=16) (actual time=0.702..0.714 rows=53 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared read=1
                                                                    I/O Timings: shared read=0.658
                                                        ->  Parallel Hash  (cost=24215.97..24215.97 rows=371198 width=11) (actual time=157.479..157.480 rows=296958 loops=3)
                                                              Buckets: 262144  Batches: 8  Memory Usage: 7328kB
                                                              Buffers: shared read=20504, temp written=2992
                                                              I/O Timings: shared read=197.956, temp write=26.500
                                                              ->  Parallel Seq Scan on product p  (cost=0.00..24215.97 rows=371198 width=11) (actual time=0.298..94.893 rows=296958 loops=3)
                                                                    Buffers: shared read=20504
                                                                    I/O Timings: shared read=197.956
                                      ->  Hash  (cost=16.24..16.24 rows=924 width=22) (actual time=33.660..33.661 rows=924 loops=3)
                                            Buckets: 1024  Batches: 1  Memory Usage: 59kB
                                            Buffers: shared hit=16 read=5
                                            I/O Timings: shared read=0.714
                                            ->  Seq Scan on category cat  (cost=0.00..16.24 rows=924 width=22) (actual time=33.175..33.500 rows=924 loops=3)
                                                  Buffers: shared hit=16 read=5
                                                  I/O Timings: shared read=0.714
Planning:
  Buffers: shared hit=17371 read=923 dirtied=3
  I/O Timings: shared read=375.094
Planning Time: 453.659 ms
JIT:
  Functions: 344
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 17.498 ms, Inlining 0.000 ms, Optimization 7.463 ms, Emission 150.737 ms, Total 175.698 ms
Execution Time: 1516.205 ms
```

### Q3 категории с негативом (JOIN+GROUP BY по review) — фаза after
Buffers: Buffers: shared hit=493959 read=20041, temp read=15832 written=15896
```
Limit  (cost=174744.47..174744.52 rows=20 width=66) (actual time=1721.103..1734.740 rows=20 loops=1)
  Buffers: shared hit=493959 read=20041, temp read=15832 written=15896
  I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
  ->  Sort  (cost=174744.47..174745.24 rows=308 width=66) (actual time=1679.987..1693.621 rows=20 loops=1)
        Sort Key: (count(*) FILTER (WHERE (r.rating <= '2'::numeric))) DESC
        Sort Method: top-N heapsort  Memory: 27kB
        Buffers: shared hit=493959 read=20041, temp read=15832 written=15896
        I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
        ->  Finalize GroupAggregate  (cost=174482.93..174736.28 rows=308 width=66) (actual time=1678.598..1693.530 rows=193 loops=1)
              Group Key: cat.category_name
              Filter: (count(*) >= 1000)
              Rows Removed by Filter: 460
              Buffers: shared hit=493956 read=20041, temp read=15832 written=15896
              I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
              ->  Gather Merge  (cost=174482.93..174698.55 rows=1848 width=66) (actual time=1678.564..1692.664 rows=1747 loops=1)
                    Workers Planned: 2
                    Workers Launched: 2
                    Buffers: shared hit=493956 read=20041, temp read=15832 written=15896
                    I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
                    ->  Sort  (cost=173482.91..173485.22 rows=924 width=66) (actual time=1649.917..1650.089 rows=582 loops=3)
                          Sort Key: cat.category_name
                          Sort Method: quicksort  Memory: 95kB
                          Buffers: shared hit=493956 read=20041, temp read=15832 written=15896
                          I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
                          Worker 0:  Sort Method: quicksort  Memory: 95kB
                          Worker 1:  Sort Method: quicksort  Memory: 96kB
                          ->  Partial HashAggregate  (cost=173425.84..173437.39 rows=924 width=66) (actual time=1648.984..1649.333 rows=582 loops=3)
                                Group Key: cat.category_name
                                Batches: 1  Memory Usage: 321kB
                                Buffers: shared hit=493940 read=20041, temp read=15832 written=15896
                                I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
                                Worker 0:  Batches: 1  Memory Usage: 321kB
                                Worker 1:  Batches: 1  Memory Usage: 321kB
                                ->  Hash Join  (cost=111558.30..162963.70 rows=836971 width=23) (actual time=1126.825..1454.581 rows=770014 loops=3)
                                      Hash Cond: (pc.category_id = cat.category_id)
                                      Buffers: shared hit=493940 read=20041, temp read=15832 written=15896
                                      I/O Timings: shared read=1126.869, temp read=21.070 write=116.460
                                      ->  Parallel Hash Join  (cost=111530.51..160728.79 rows=836971 width=9) (actual time=1092.980..1304.480 rows=770014 loops=3)
                                            Hash Cond: ((pc.product_asin)::text = (p.parent_asin)::text)
                                            Buffers: shared hit=493903 read=20035, temp read=15832 written=15896
                                            I/O Timings: shared read=1126.851, temp read=21.070 write=116.460
                                            ->  Parallel Seq Scan on product_category pc  (cost=0.00..27680.65 rows=1203265 width=15) (actual time=0.033..63.538 rows=962612 loops=3)
                                                  Buffers: shared read=15648
                                                  I/O Timings: shared read=20.620
                                            ->  Parallel Hash  (cost=106537.02..106537.02 rows=258199 width=27) (actual time=893.957..893.964 rows=206420 loops=3)
                                                  Buckets: 131072  Batches: 8  Memory Usage: 6016kB
                                                  Buffers: shared hit=493903 read=4387, temp written=3160
                                                  I/O Timings: shared read=1106.231, temp write=31.163
                                                  ->  Nested Loop  (cost=0.43..106537.02 rows=258199 width=27) (actual time=0.669..833.038 rows=206420 loops=3)
                                                        Buffers: shared hit=493903 read=4387
                                                        I/O Timings: shared read=1106.231
                                                        ->  Parallel Append  (cost=0.00..73721.62 rows=258282 width=16) (actual time=0.026..51.228 rows=206420 loops=3)
                                                              Buffers: shared hit=7047
                                                              Subplans Removed: 264
                                                              ->  Parallel Seq Scan on review_2022_12 r_12  (cost=0.00..1335.68 rows=41970 width=16) (actual time=0.020..14.360 rows=71356 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=811
                                                              ->  Parallel Seq Scan on review_2023_01 r_13  (cost=0.00..1309.37 rows=41145 width=16) (actual time=0.017..14.144 rows=69954 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=795
                                                              ->  Parallel Seq Scan on review_2022_11 r_11  (cost=0.00..1056.90 rows=33188 width=16) (actual time=0.038..9.761 rows=56426 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=642
                                                              ->  Parallel Seq Scan on review_2023_03 r_15  (cost=0.00..945.10 rows=29685 width=16) (actual time=0.039..8.666 rows=50470 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=574
                                                              ->  Parallel Seq Scan on review_2022_01 r_1  (cost=0.00..813.19 rows=25533 width=16) (actual time=0.070..6.628 rows=43410 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=494
                                                              ->  Parallel Seq Scan on review_2022_10 r_10  (cost=0.00..811.96 rows=25514 width=16) (actual time=0.029..5.251 rows=43378 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=493
                                                              ->  Parallel Seq Scan on review_2023_02 r_14  (cost=0.00..800.12 rows=25127 width=16) (actual time=0.036..5.855 rows=42720 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=486
                                                              ->  Parallel Seq Scan on review_2022_08 r_8  (cost=0.00..607.22 rows=19056 width=16) (actual time=0.034..1.679 rows=10799 loops=3)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=369
                                                              ->  Parallel Seq Scan on review_2022_09 r_9  (cost=0.00..539.60 rows=16926 width=16) (actual time=0.040..2.292 rows=14389 loops=2)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=328
                                                              ->  Parallel Seq Scan on review_2022_07 r_7  (cost=0.00..523.56 rows=16443 width=16) (actual time=0.034..4.051 rows=27956 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=318
                                                              ->  Parallel Seq Scan on review_2022_04 r_4  (cost=0.00..493.96 rows=15515 width=16) (actual time=0.042..4.050 rows=26379 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=300
                                                              ->  Parallel Seq Scan on review_2022_03 r_3  (cost=0.00..490.26 rows=15379 width=16) (actual time=0.039..3.876 rows=26148 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=298
                                                              ->  Parallel Seq Scan on review_2022_02 r_2  (cost=0.00..465.87 rows=14628 width=16) (actual time=0.039..3.803 rows=24870 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=283
                                                              ->  Parallel Seq Scan on review_2022_05 r_5  (cost=0.00..444.60 rows=13967 width=16) (actual time=0.034..4.892 rows=23746 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=270
                                                              ->  Parallel Seq Scan on review_2022_06 r_6  (cost=0.00..423.22 rows=13296 width=16) (actual time=0.034..3.009 rows=22606 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=257
                                                              ->  Parallel Seq Scan on review_2023_04 r_16  (cost=0.00..404.88 rows=12709 width=16) (actual time=0.031..2.540 rows=21607 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=246
                                                              ->  Parallel Seq Scan on review_2023_05 r_17  (cost=0.00..70.31 rows=2185 width=16) (actual time=0.036..0.495 rows=3714 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=43
                                                              ->  Parallel Seq Scan on review_2023_06 r_18  (cost=0.00..27.78 rows=862 width=16) (actual time=0.054..0.494 rows=1466 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=17
                                                              ->  Parallel Seq Scan on review_2023_07 r_19  (cost=0.00..20.78 rows=622 width=16) (actual time=0.034..0.679 rows=1058 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=13
                                                              ->  Parallel Seq Scan on review_2023_08 r_20  (cost=0.00..14.65 rows=452 width=16) (actual time=0.031..0.898 rows=768 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=9
                                                              ->  Parallel Seq Scan on review_2023_09 r_21  (cost=0.00..1.39 rows=31 width=16) (actual time=0.037..0.122 rows=53 loops=1)
                                                                    Filter: (review_ts >= '2022-01-01'::date)
                                                                    Buffers: shared hit=1
                                                        ->  Memoize  (cost=0.43..0.48 rows=1 width=11) (actual time=0.004..0.004 rows=1 loops=619261)
                                                              Cache Key: r.parent_asin
                                                              Cache Mode: logical
                                                              Hits: 137332  Misses: 59407  Evictions: 0  Overflows: 0  Memory Usage: 6846kB
                                                              Buffers: shared hit=486856 read=4387
                                                              I/O Timings: shared read=1106.231
                                                              Worker 0:  Hits: 169151  Misses: 51467  Evictions: 0  Overflows: 0  Memory Usage: 5931kB
                                                              Worker 1:  Hits: 149032  Misses: 52872  Evictions: 0  Overflows: 0  Memory Usage: 6093kB
                                                              ->  Index Only Scan using product_pkey on product p  (cost=0.42..0.47 rows=1 width=11) (actual time=0.012..0.012 rows=1 loops=163746)
                                                                    Index Cond: (parent_asin = (r.parent_asin)::text)
                                                                    Heap Fetches: 0
                                                                    Buffers: shared hit=486856 read=4387
                                                                    I/O Timings: shared read=1106.231
                                      ->  Hash  (cost=16.24..16.24 rows=924 width=22) (actual time=33.802..33.803 rows=924 loops=3)
                                            Buckets: 1024  Batches: 1  Memory Usage: 59kB
                                            Buffers: shared hit=15 read=6
                                            I/O Timings: shared read=0.018
                                            ->  Seq Scan on category cat  (cost=0.00..16.24 rows=924 width=22) (actual time=33.501..33.615 rows=924 loops=3)
                                                  Buffers: shared hit=15 read=6
                                                  I/O Timings: shared read=0.018
Planning:
  Buffers: shared hit=23850 read=916 dirtied=3
  I/O Timings: shared read=2.782
Planning Time: 42.618 ms
JIT:
  Functions: 341
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 16.921 ms, Inlining 0.000 ms, Optimization 6.252 ms, Emission 136.582 ms, Total 159.755 ms
Execution Time: 1754.680 ms
```

### Q6 динамика отзывов продавца (партиции + B-tree) — фаза before
Buffers: Buffers: shared hit=3045 read=61537 written=40
```
Finalize GroupAggregate  (cost=106391.17..106445.84 rows=200 width=44) (actual time=845.999..853.452 rows=155 loops=1)
  Group Key: ((date_trunc('month'::text, r.review_ts))::date)
  Buffers: shared hit=3045 read=61537 written=40
  I/O Timings: shared read=489.942 write=0.379
  ->  Gather Merge  (cost=106391.17..106437.84 rows=400 width=44) (actual time=845.982..853.331 rows=158 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=3045 read=61537 written=40
        I/O Timings: shared read=489.942 write=0.379
        ->  Sort  (cost=105391.15..105391.65 rows=200 width=44) (actual time=809.038..809.068 rows=53 loops=3)
              Sort Key: ((date_trunc('month'::text, r.review_ts))::date)
              Sort Method: quicksort  Memory: 34kB
              Buffers: shared hit=3045 read=61537 written=40
              I/O Timings: shared read=489.942 write=0.379
              Worker 0:  Sort Method: quicksort  Memory: 28kB
              Worker 1:  Sort Method: quicksort  Memory: 28kB
              ->  Partial HashAggregate  (cost=105380.00..105383.50 rows=200 width=44) (actual time=808.972..809.013 rows=53 loops=3)
                    Group Key: (date_trunc('month'::text, r.review_ts))::date
                    Batches: 1  Memory Usage: 96kB
                    Buffers: shared hit=3029 read=61537 written=40
                    I/O Timings: shared read=489.942 write=0.379
                    Worker 0:  Batches: 1  Memory Usage: 48kB
                    Worker 1:  Batches: 1  Memory Usage: 48kB
                    ->  Parallel Hash Join  (cost=25218.21..105185.81 rows=25893 width=9) (actual time=236.231..798.152 rows=44880 loops=3)
                          Hash Cond: ((r.parent_asin)::text = (p.parent_asin)::text)
                          Buffers: shared hit=3029 read=61537 written=40
                          I/O Timings: shared read=489.942 write=0.379
                          ->  Parallel Append  (cost=0.00..75589.93 rows=1618357 width=24) (actual time=7.209..390.586 rows=1287295 loops=3)
                                Buffers: shared hit=2905 read=41129 written=40
                                I/O Timings: shared read=466.460 write=0.379
                                ->  Parallel Seq Scan on review_2020_01 r_241  (cost=0.00..1493.10 rows=50910 width=24) (actual time=7.181..21.629 rows=86547 loops=1)
                                      Buffers: shared read=984
                                      I/O Timings: shared read=12.793
                                ->  Parallel Seq Scan on review_2019_12 r_240  (cost=0.00..1303.25 rows=44425 width=24) (actual time=7.339..19.591 rows=75523 loops=1)
                                      Buffers: shared read=859
                                      I/O Timings: shared read=12.204
                                ->  Parallel Seq Scan on review_2019_01 r_229  (cost=0.00..1245.68 rows=42468 width=24) (actual time=0.716..14.166 rows=72196 loops=1)
                                      Buffers: shared read=821
                                      I/O Timings: shared read=6.008
                                ->  Parallel Seq Scan on review_2022_12 r_276  (cost=0.00..1230.74 rows=41974 width=24) (actual time=0.024..8.390 rows=71356 loops=1)
                                      Buffers: shared hit=811
                                ->  Parallel Seq Scan on review_2023_01 r_277  (cost=0.00..1206.49 rows=41149 width=24) (actual time=0.023..7.668 rows=69954 loops=1)
                                      Buffers: shared hit=795
                                ->  Parallel Seq Scan on review_2017_01 r_205  (cost=0.00..1057.37 rows=36037 width=24) (actual time=0.346..11.049 rows=61263 loops=1)
                                      Buffers: shared read=697
                                      I/O Timings: shared read=4.758
                                ->  Parallel Seq Scan on review_2018_12 r_228  (cost=0.00..1044.12 rows=35612 width=24) (actual time=0.665..12.125 rows=60541 loops=1)
                                      Buffers: shared read=688
                                      I/O Timings: shared read=5.389
                                ->  Parallel Seq Scan on review_2016_12 r_204  (cost=0.00..1007.29 rows=34329 width=24) (actual time=0.684..12.066 rows=58359 loops=1)
                                      Buffers: shared read=664
                                      I/O Timings: shared read=5.643
                                ->  Parallel Seq Scan on review_2022_11 r_275  (cost=0.00..973.92 rows=33192 width=24) (actual time=0.026..6.835 rows=56426 loops=1)
                                      Buffers: shared hit=642
                                ->  Parallel Seq Scan on review_2018_01 r_217  (cost=0.00..961.92 rows=32792 width=24) (actual time=0.631..11.681 rows=55746 loops=1)
                                      Buffers: shared read=634
                                      I/O Timings: shared read=5.170
                                ->  Parallel Seq Scan on review_2021_01 r_253  (cost=0.00..925.44 rows=31544 width=24) (actual time=0.513..10.738 rows=53624 loops=1)
                                      Buffers: shared read=610
                                      I/O Timings: shared read=4.364
                                ->  Parallel Seq Scan on review_2020_12 r_252  (cost=0.00..874.11 rows=29811 width=24) (actual time=0.582..9.826 rows=50678 loops=1)
                                      Buffers: shared read=576
                                      I/O Timings: shared read=4.353
                                ->  Parallel Seq Scan on review_2023_03 r_279  (cost=0.00..870.88 rows=29688 width=24) (actual time=0.027..5.192 rows=50470 loops=1)
                                      Buffers: shared hit=574
                                ->  Parallel Seq Scan on review_2016_01 r_193  (cost=0.00..869.46 rows=29646 width=24) (actual time=0.636..10.918 rows=50398 loops=1)
                                      Buffers: shared read=573
                                      I/O Timings: shared read=5.427
                                ->  Parallel Seq Scan on review_2020_02 r_242  (cost=0.00..828.55 rows=28255 width=24) (actual time=0.352..9.491 rows=48033 loops=1)
                                      Buffers: shared read=546
                                      I/O Timings: shared read=4.480
                                ->  Parallel Seq Scan on review_2019_07 r_235  (cost=0.00..801.20 rows=27320 width=24) (actual time=0.522..10.060 rows=46444 loops=1)
                                      Buffers: shared read=528
                                      I/O Timings: shared read=4.740
                                ->  Parallel Seq Scan on review_2015_01 r_181  (cost=0.00..767.55 rows=26155 width=24) (actual time=1.461..10.035 rows=44463 loops=1)
                                      Buffers: shared read=506
                                      I/O Timings: shared read=5.744
                                ->  Parallel Seq Scan on review_2022_01 r_265  (cost=0.00..749.35 rows=25535 width=24) (actual time=0.058..6.606 rows=43410 loops=1)
                                      Buffers: shared read=494
                                      I/O Timings: shared read=1.714
                                ->  Parallel Seq Scan on review_2022_10 r_274  (cost=0.00..748.16 rows=25516 width=24) (actual time=0.043..5.682 rows=43378 loops=1)
                                      Buffers: shared read=493
                                      I/O Timings: shared read=1.555
                                ->  Parallel Seq Scan on review_2017_12 r_216  (cost=0.00..746.64 rows=25464 width=24) (actual time=0.714..8.644 rows=43288 loops=1)
                                      Buffers: shared read=492
                                      I/O Timings: shared read=4.185
                                ->  Parallel Seq Scan on review_2023_02 r_278  (cost=0.00..737.29 rows=25129 width=24) (actual time=0.041..6.362 rows=42720 loops=1)
                                      Buffers: shared read=486
                                      I/O Timings: shared read=1.507
                                ->  Parallel Seq Scan on review_2015_12 r_192  (cost=0.00..711.42 rows=24242 width=24) (actual time=0.669..11.262 rows=41211 loops=1)
                                      Buffers: shared read=469
                                      I/O Timings: shared read=6.222
                                ->  Parallel Seq Scan on review_2014_12 r_180  (cost=0.00..704.01 rows=24001 width=24) (actual time=0.446..9.907 rows=40802 loops=1)
                                      Buffers: shared read=464
                                      I/O Timings: shared read=4.900
                                ->  Parallel Seq Scan on review_2021_12 r_264  (cost=0.00..687.23 rows=23423 width=24) (actual time=0.708..8.794 rows=39819 loops=1)
                                      Buffers: shared read=453
                                      I/O Timings: shared read=4.614
                                ->  Parallel Seq Scan on review_2021_04 r_256  (cost=0.00..670.56 rows=22856 width=24) (actual time=0.713..10.022 rows=38855 loops=1)
                                      Buffers: shared read=442
                                      I/O Timings: shared read=5.230
                                ->  Parallel Seq Scan on review_2019_06 r_234  (cost=0.00..668.78 rows=22778 width=24) (actual time=0.518..7.124 rows=38722 loops=1)
                                      Buffers: shared read=441
                                      I/O Timings: shared read=3.681
                                ->  Parallel Seq Scan on review_2021_03 r_255  (cost=0.00..666.15 rows=22715 width=24) (actual time=0.456..7.957 rows=38616 loops=1)
                                      Buffers: shared read=439
                                      I/O Timings: shared read=4.241
                                ->  Parallel Seq Scan on review_2019_08 r_236  (cost=0.00..657.00 rows=22400 width=24) (actual time=0.330..8.145 rows=38080 loops=1)
                                      Buffers: shared read=433
                                      I/O Timings: shared read=3.837
                                ->  Parallel Seq Scan on review_2019_02 r_230  (cost=0.00..644.89 rows=21989 width=24) (actual time=1.514..9.710 rows=37382 loops=1)
                                      Buffers: shared read=425
                                      I/O Timings: shared read=5.502
                                ->  Parallel Seq Scan on review_2019_03 r_231  (cost=0.00..636.94 rows=21694 width=24) (actual time=0.689..8.340 rows=36880 loops=1)
                                      Buffers: shared read=420
                                      I/O Timings: shared read=4.550
                                ->  Parallel Seq Scan on review_2020_07 r_247  (cost=0.00..633.90 rows=21590 width=24) (actual time=1.381..7.362 rows=36703 loops=1)
                                      Buffers: shared read=418
                                      I/O Timings: shared read=4.031
                                ->  Parallel Seq Scan on review_2020_08 r_248  (cost=0.00..629.82 rows=21482 width=24) (actual time=0.669..7.328 rows=36520 loops=1)
                                      Buffers: shared read=415
                                      I/O Timings: shared read=4.052
                                ->  Parallel Seq Scan on review_2019_11 r_239  (cost=0.00..623.53 rows=21253 width=24) (actual time=0.451..7.387 rows=36130 loops=1)
                                      Buffers: shared read=411
                                      I/O Timings: shared read=3.034
                                ->  Parallel Seq Scan on review_2018_03 r_219  (cost=0.00..610.00 rows=20800 width=24) (actual time=0.659..8.511 rows=35360 loops=1)
                                      Buffers: shared read=402
                                      I/O Timings: shared read=4.005
                                ->  Parallel Seq Scan on review_2021_02 r_254  (cost=0.00..605.39 rows=20639 width=24) (actual time=0.349..8.214 rows=35087 loops=1)
                                      Buffers: shared read=399 written=1
                                      I/O Timings: shared read=3.762 write=0.047
                                ->  Parallel Seq Scan on review_2019_05 r_233  (cost=0.00..599.36 rows=20436 width=24) (actual time=0.471..6.820 rows=34741 loops=1)
                                      Buffers: shared read=395
                                      I/O Timings: shared read=3.455
                                ->  Parallel Seq Scan on review_2020_05 r_245  (cost=0.00..596.34 rows=20334 width=24) (actual time=0.771..6.956 rows=34567 loops=1)
                                      Buffers: shared read=393
                                      I/O Timings: shared read=3.568
                                ->  Parallel Seq Scan on review_2016_02 r_194  (cost=0.00..594.75 rows=20275 width=24) (actual time=1.624..8.739 rows=34468 loops=1)
                                      Buffers: shared read=392
                                      I/O Timings: shared read=4.712
                                ->  Parallel Seq Scan on review_2018_02 r_218  (cost=0.00..588.74 rows=20074 width=24) (actual time=0.372..6.680 rows=34125 loops=1)
                                      Buffers: shared read=388
                                      I/O Timings: shared read=3.400
                                ->  Parallel Seq Scan on review_2019_10 r_238  (cost=0.00..579.64 rows=19764 width=24) (actual time=0.448..8.020 rows=33599 loops=1)
                                      Buffers: shared read=382
                                      I/O Timings: shared read=3.919
                                ->  Parallel Seq Scan on review_2020_10 r_250  (cost=0.00..579.62 rows=19762 width=24) (actual time=0.363..8.302 rows=33596 loops=1)
                                      Buffers: shared read=382
                                      I/O Timings: shared read=3.961
                                ->  Parallel Seq Scan on review_2020_06 r_246  (cost=0.00..573.37 rows=19537 width=24) (actual time=0.706..7.284 rows=33213 loops=1)
                                      Buffers: shared read=378
                                      I/O Timings: shared read=4.029
                                ->  Parallel Seq Scan on review_2019_04 r_232  (cost=0.00..571.94 rows=19494 width=24) (actual time=0.330..6.960 rows=33140 loops=1)
                                      Buffers: shared read=377
                                      I/O Timings: shared read=3.760
                                ->  Parallel Seq Scan on review_2018_04 r_220  (cost=0.00..571.78 rows=19478 width=24) (actual time=0.506..5.999 rows=33112 loops=1)
                                      Buffers: shared read=377
                                      I/O Timings: shared read=3.148
                                ->  Parallel Seq Scan on review_2022_08 r_272  (cost=0.00..559.58 rows=19058 width=24) (actual time=0.040..4.018 rows=32398 loops=1)
                                      Buffers: shared read=369
                                      I/O Timings: shared read=0.910
                                ->  Parallel Seq Scan on review_2021_05 r_257  (cost=0.00..555.05 rows=18905 width=24) (actual time=0.519..7.705 rows=32139 loops=1)
                                      Buffers: shared read=366
                                      I/O Timings: shared read=3.931
                                ->  Parallel Seq Scan on review_2020_03 r_243  (cost=0.00..552.30 rows=18830 width=24) (actual time=0.388..6.556 rows=32011 loops=1)
                                      Buffers: shared read=364
                                      I/O Timings: shared read=3.483
                                ->  Parallel Seq Scan on review_2017_02 r_206  (cost=0.00..550.83 rows=18783 width=24) (actual time=0.526..6.311 rows=31931 loops=1)
                                      Buffers: shared read=363
                                      I/O Timings: shared read=3.184
                                ->  Parallel Seq Scan on review_2019_09 r_237  (cost=0.00..550.64 rows=18764 width=24) (actual time=0.454..6.718 rows=31899 loops=1)
                                      Buffers: shared read=363
                                      I/O Timings: shared read=3.343
                                ->  Parallel Seq Scan on review_2020_09 r_249  (cost=0.00..549.24 rows=18724 width=24) (actual time=0.513..6.602 rows=31830 loops=1)
                                      Buffers: shared read=362
                                      I/O Timings: shared read=3.547
                                ->  Parallel Seq Scan on review_2021_07 r_259  (cost=0.00..544.52 rows=18552 width=24) (actual time=0.452..7.968 rows=31539 loops=1)
                                      Buffers: shared read=359
                                      I/O Timings: shared read=4.084
                                ->  Parallel Seq Scan on review_2020_11 r_251  (cost=0.00..532.24 rows=18124 width=24) (actual time=0.651..7.158 rows=30811 loops=1)
                                      Buffers: shared read=351
                                      I/O Timings: shared read=3.656
                                ->  Parallel Seq Scan on review_2021_06 r_258  (cost=0.00..523.45 rows=17845 width=24) (actual time=0.457..6.985 rows=30336 loops=1)
                                      Buffers: shared read=345
                                      I/O Timings: shared read=3.310
                                ->  Parallel Seq Scan on review_2017_03 r_207  (cost=0.00..522.05 rows=17805 width=24) (actual time=0.708..6.918 rows=30268 loops=1)
                                      Buffers: shared read=344
                                      I/O Timings: shared read=3.694
                                ->  Parallel Seq Scan on review_2016_03 r_195  (cost=0.00..520.52 rows=17752 width=24) (actual time=0.962..6.591 rows=30179 loops=1)
                                      Buffers: shared read=343
                                      I/O Timings: shared read=3.405
                                ->  Parallel Seq Scan on review_2015_02 r_182  (cost=0.00..517.19 rows=17619 width=24) (actual time=0.443..6.122 rows=29952 loops=1)
                                      Buffers: shared read=341
                                      I/O Timings: shared read=3.373
                                ->  Parallel Seq Scan on review_2018_07 r_223  (cost=0.00..517.10 rows=17610 width=24) (actual time=0.644..5.903 rows=29937 loops=1)
                                      Buffers: shared read=341
                                      I/O Timings: shared read=2.830
                                ->  Parallel Seq Scan on review_2018_11 r_227  (cost=0.00..509.68 rows=17368 width=24) (actual time=0.467..6.697 rows=29525 loops=1)
                                      Buffers: shared read=336
                                      I/O Timings: shared read=2.911
                                ->  Parallel Seq Scan on review_2020_04 r_244  (cost=0.00..504.95 rows=17195 width=24) (actual time=0.498..7.119 rows=29232 loops=1)
                                      Buffers: shared read=333
                                      I/O Timings: shared read=3.591
                                ->  Parallel Seq Scan on review_2022_09 r_273  (cost=0.00..497.28 rows=16928 width=24) (actual time=0.061..3.812 rows=28778 loops=1)
                                      Buffers: shared read=328
                                      I/O Timings: shared read=0.521
                                ->  Parallel Seq Scan on review_2016_08 r_200  (cost=0.00..492.74 rows=16774 width=24) (actual time=0.868..5.805 rows=28516 loops=1)
                                      Buffers: shared read=325
                                      I/O Timings: shared read=3.232
                                ->  Parallel Seq Scan on review_2018_10 r_226  (cost=0.00..485.64 rows=16564 width=24) (actual time=0.554..4.776 rows=28159 loops=1)
                                      Buffers: shared read=320
                                      I/O Timings: shared read=2.270
                                ->  Parallel Seq Scan on review_2018_06 r_222  (cost=0.00..485.17 rows=16517 width=24) (actual time=0.493..5.568 rows=28079 loops=1)
                                      Buffers: shared read=320 written=9
                                      I/O Timings: shared read=2.591 write=0.099
                                ->  Parallel Seq Scan on review_2022_07 r_271  (cost=0.00..482.45 rows=16445 width=24) (actual time=0.050..3.766 rows=27956 loops=1)
                                      Buffers: shared read=318 written=13
                                      I/O Timings: shared read=0.659 write=0.099
                                ->  Parallel Seq Scan on review_2018_08 r_224  (cost=0.00..482.35 rows=16435 width=24) (actual time=0.826..6.238 rows=27939 loops=1)
                                      Buffers: shared read=318
                                      I/O Timings: shared read=3.559
                                ->  Parallel Seq Scan on review_2015_11 r_191  (cost=0.00..479.25 rows=16325 width=24) (actual time=0.557..6.604 rows=27752 loops=1)
                                      Buffers: shared read=316
                                      I/O Timings: shared read=3.733
                                ->  Parallel Seq Scan on review_2021_08 r_260  (cost=0.00..468.63 rows=15963 width=24) (actual time=0.284..1.786 rows=9046 loops=3)
                                      Buffers: shared read=309
                                      I/O Timings: shared read=2.884
                                ->  Parallel Seq Scan on review_2018_05 r_221  (cost=0.00..468.58 rows=15958 width=24) (actual time=0.256..3.019 rows=13564 loops=2)
                                      Buffers: shared read=309
                                      I/O Timings: shared read=3.201
                                ->  Parallel Seq Scan on review_2016_07 r_199  (cost=0.00..467.32 rows=15932 width=24) (actual time=0.632..6.001 rows=27085 loops=1)
                                      Buffers: shared read=308 written=1
                                      I/O Timings: shared read=3.105 write=0.036
                                ->  Parallel Seq Scan on review_2016_11 r_203  (cost=0.00..465.79 rows=15879 width=24) (actual time=0.445..5.561 rows=26995 loops=1)
                                      Buffers: shared read=307 written=16
                                      I/O Timings: shared read=2.644 write=0.099
                                ->  Parallel Seq Scan on review_2022_04 r_268  (cost=0.00..455.17 rows=15517 width=24) (actual time=0.033..2.876 rows=26379 loops=1)
                                      Buffers: shared read=300
                                      I/O Timings: shared read=0.734
                                ->  Parallel Seq Scan on review_2022_03 r_267  (cost=0.00..451.81 rows=15381 width=24) (actual time=0.030..3.300 rows=26148 loops=1)
                                      Buffers: shared read=298
                                      I/O Timings: shared read=0.878
                                ->  Parallel Seq Scan on review_2017_04 r_208  (cost=0.00..450.49 rows=15349 width=24) (actual time=0.884..5.493 rows=26093 loops=1)
                                      Buffers: shared read=297
                                      I/O Timings: shared read=3.268
                                ->  Parallel Seq Scan on review_2015_03 r_183  (cost=0.00..448.88 rows=15288 width=24) (actual time=0.402..4.583 rows=25990 loops=1)
                                      Buffers: shared read=296
                                      I/O Timings: shared read=2.291
                                ->  Parallel Seq Scan on review_2016_09 r_201  (cost=0.00..446.07 rows=15207 width=24) (actual time=0.421..5.105 rows=25852 loops=1)
                                      Buffers: shared read=294
                                      I/O Timings: shared read=2.605
                                ->  Parallel Seq Scan on review_2017_11 r_215  (cost=0.00..443.05 rows=15105 width=24) (actual time=0.764..5.785 rows=25678 loops=1)
                                      Buffers: shared read=292
                                      I/O Timings: shared read=3.029
                                ->  Parallel Seq Scan on review_2016_10 r_202  (cost=0.00..441.59 rows=15059 width=24) (actual time=0.704..5.533 rows=25601 loops=1)
                                      Buffers: shared read=291
                                      I/O Timings: shared read=3.033
                                ->  Parallel Seq Scan on review_2016_05 r_197  (cost=0.00..438.39 rows=14939 width=24) (actual time=1.317..7.128 rows=25396 loops=1)
                                      Buffers: shared read=289
                                      I/O Timings: shared read=3.896
                                ->  Parallel Seq Scan on review_2017_08 r_212  (cost=0.00..433.76 rows=14776 width=24) (actual time=0.411..4.879 rows=25120 loops=1)
                                      Buffers: shared read=286
                                      I/O Timings: shared read=2.378
                                ->  Parallel Seq Scan on review_2016_04 r_196  (cost=0.00..432.14 rows=14714 width=24) (actual time=0.721..6.536 rows=25013 loops=1)
                                      Buffers: shared read=285
                                      I/O Timings: shared read=3.348
                                ->  Parallel Seq Scan on review_2016_06 r_198  (cost=0.00..429.48 rows=14648 width=24) (actual time=0.416..5.292 rows=24902 loops=1)
                                      Buffers: shared read=283
                                      I/O Timings: shared read=2.570
                                ->  Parallel Seq Scan on review_2022_02 r_266  (cost=0.00..429.29 rows=14629 width=24) (actual time=0.036..2.994 rows=24870 loops=1)
                                      Buffers: shared read=283
                                      I/O Timings: shared read=0.777
                                ->  Parallel Seq Scan on review_2015_10 r_190  (cost=0.00..426.30 rows=14530 width=24) (actual time=0.447..4.881 rows=24701 loops=1)
                                      Buffers: shared read=281
                                      I/O Timings: shared read=2.682
                                ->  Parallel Seq Scan on review_2017_07 r_211  (cost=0.00..421.42 rows=14342 width=24) (actual time=0.806..5.133 rows=24381 loops=1)
                                      Buffers: shared read=278
                                      I/O Timings: shared read=2.940
                                ->  Parallel Seq Scan on review_2015_08 r_188  (cost=0.00..415.64 rows=14164 width=24) (actual time=0.631..5.227 rows=24079 loops=1)
                                      Buffers: shared read=274
                                      I/O Timings: shared read=2.906
                                ->  Parallel Seq Scan on review_2017_10 r_214  (cost=0.00..413.92 rows=14092 width=24) (actual time=1.106..5.942 rows=23957 loops=1)
                                      Buffers: shared read=273
                                      I/O Timings: shared read=2.986
                                ->  Parallel Seq Scan on review_2017_05 r_209  (cost=0.00..409.71 rows=13971 width=24) (actual time=0.550..4.566 rows=23751 loops=1)
                                      Buffers: shared read=270
                                      I/O Timings: shared read=2.286
                                ->  Parallel Seq Scan on review_2022_05 r_269  (cost=0.00..409.68 rows=13968 width=24) (actual time=0.032..2.973 rows=23746 loops=1)
                                      Buffers: shared read=270
                                      I/O Timings: shared read=0.455
                                ->  Parallel Seq Scan on review_2021_09 r_261  (cost=0.00..405.09 rows=13809 width=24) (actual time=0.609..4.343 rows=23476 loops=1)
                                      Buffers: shared read=267
                                      I/O Timings: shared read=2.092
                                ->  Parallel Seq Scan on review_2018_09 r_225  (cost=0.00..403.56 rows=13756 width=24) (actual time=0.486..5.057 rows=23386 loops=1)
                                      Buffers: shared read=266
                                      I/O Timings: shared read=2.954
                                ->  Parallel Seq Scan on review_2021_10 r_262  (cost=0.00..403.41 rows=13741 width=24) (actual time=1.188..6.035 rows=23360 loops=1)
                                      Buffers: shared read=266
                                      I/O Timings: shared read=3.204
                                ->  Parallel Seq Scan on review_2015_07 r_187  (cost=0.00..401.76 rows=13676 width=24) (actual time=0.539..5.149 rows=23249 loops=1)
                                      Buffers: shared read=265
                                      I/O Timings: shared read=2.608
                                ->  Parallel Seq Scan on review_2021_11 r_263  (cost=0.00..399.10 rows=13610 width=24) (actual time=0.443..5.464 rows=23137 loops=1)
                                      Buffers: shared read=263
                                      I/O Timings: shared read=2.892
                                ->  Parallel Seq Scan on review_2017_09 r_213  (cost=0.00..399.08 rows=13608 width=24) (actual time=0.577..4.577 rows=23134 loops=1)
                                      Buffers: shared read=263
                                      I/O Timings: shared read=2.577
                                ->  Parallel Seq Scan on review_2017_06 r_210  (cost=0.00..392.67 rows=13367 width=24) (actual time=0.736..5.446 rows=22724 loops=1)
                                      Buffers: shared read=259
                                      I/O Timings: shared read=2.926
                                ->  Parallel Seq Scan on review_2022_06 r_270  (cost=0.00..389.98 rows=13298 width=24) (actual time=0.041..2.671 rows=22606 loops=1)
                                      Buffers: shared read=257
                                      I/O Timings: shared read=0.677
                                ->  Parallel Seq Scan on review_2015_09 r_189  (cost=0.00..385.08 rows=13108 width=24) (actual time=0.584..5.323 rows=22284 loops=1)
                                      Buffers: shared read=254
                                      I/O Timings: shared read=2.901
                                ->  Parallel Seq Scan on review_2015_04 r_184  (cost=0.00..382.36 rows=13036 width=24) (actual time=0.504..6.314 rows=22161 loops=1)
                                      Buffers: shared read=252
                                      I/O Timings: shared read=3.444
                                ->  Parallel Seq Scan on review_2023_04 r_280  (cost=0.00..373.10 rows=12710 width=24) (actual time=0.051..2.683 rows=21607 loops=1)
                                      Buffers: shared read=246
                                      I/O Timings: shared read=0.759
                                ->  Parallel Seq Scan on review_2015_06 r_186  (cost=0.00..362.37 rows=12337 width=24) (actual time=0.947..7.277 rows=20973 loops=1)
                                      Buffers: shared read=239
                                      I/O Timings: shared read=4.823
                                ->  Parallel Seq Scan on review_2014_01 r_169  (cost=0.00..356.46 rows=12146 width=24) (actual time=0.726..4.318 rows=20649 loops=1)
                                      Buffers: shared read=235
                                      I/O Timings: shared read=2.475
                                ->  Parallel Seq Scan on review_2015_05 r_185  (cost=0.00..345.78 rows=11778 width=24) (actual time=0.947..4.427 rows=20023 loops=1)
                                      Buffers: shared read=228
                                      I/O Timings: shared read=2.758
                                ->  Parallel Seq Scan on review_2014_11 r_179  (cost=0.00..342.68 rows=11668 width=24) (actual time=0.584..4.634 rows=19835 loops=1)
                                      Buffers: shared read=226
                                      I/O Timings: shared read=2.648
                                ->  Parallel Seq Scan on review_2014_10 r_178  (cost=0.00..318.25 rows=10825 width=24) (actual time=0.832..5.359 rows=18403 loops=1)
                                      Buffers: shared read=210
                                      I/O Timings: shared read=2.774
                                ->  Parallel Seq Scan on review_2013_12 r_168  (cost=0.00..306.31 rows=10431 width=24) (actual time=0.612..3.670 rows=17732 loops=1)
                                      Buffers: shared read=202
                                      I/O Timings: shared read=2.242
                                ->  Parallel Seq Scan on review_2014_08 r_176  (cost=0.00..295.73 rows=10073 width=24) (actual time=0.684..4.560 rows=17124 loops=1)
                                      Buffers: shared read=195
                                      I/O Timings: shared read=2.463
                                ->  Parallel Seq Scan on review_2014_09 r_177  (cost=0.00..284.99 rows=9699 width=24) (actual time=0.435..3.987 rows=16488 loops=1)
                                      Buffers: shared read=188
                                      I/O Timings: shared read=2.139
                                ->  Parallel Seq Scan on review_2014_07 r_175  (cost=0.00..269.88 rows=9188 width=24) (actual time=0.601..3.311 rows=15619 loops=1)
                                      Buffers: shared read=178
                                      I/O Timings: shared read=1.944
                                ->  Parallel Seq Scan on review_2013_01 r_157  (cost=0.00..226.10 rows=7710 width=24) (actual time=0.525..3.714 rows=13107 loops=1)
                                      Buffers: shared read=149
                                      I/O Timings: shared read=2.079
                                ->  Parallel Seq Scan on review_2012_12 r_156  (cost=0.00..207.66 rows=7066 width=24) (actual time=1.018..3.697 rows=12012 loops=1)
                                      Buffers: shared read=137
                                      I/O Timings: shared read=2.231
                                ->  Parallel Seq Scan on review_2014_02 r_170  (cost=0.00..191.14 rows=6514 width=24) (actual time=0.461..2.531 rows=11074 loops=1)
                                      Buffers: shared read=126
                                      I/O Timings: shared read=1.280
                                ->  Parallel Seq Scan on review_2014_03 r_171  (cost=0.00..175.92 rows=5992 width=24) (actual time=0.471..2.692 rows=10187 loops=1)
                                      Buffers: shared read=116
                                      I/O Timings: shared read=1.348
                                ->  Parallel Seq Scan on review_2014_06 r_174  (cost=0.00..157.32 rows=5332 width=24) (actual time=0.503..3.382 rows=9065 loops=1)
                                      Buffers: shared read=104
                                      I/O Timings: shared read=2.006
                                ->  Parallel Seq Scan on review_2014_05 r_173  (cost=0.00..155.84 rows=5284 width=24) (actual time=0.500..3.574 rows=8982 loops=1)
                                      Buffers: shared read=103
                                      I/O Timings: shared read=1.944
                                ->  Parallel Seq Scan on review_2014_04 r_172  (cost=0.00..151.75 rows=5175 width=24) (actual time=0.429..2.275 rows=8798 loops=1)
                                      Buffers: shared read=100
                                      I/O Timings: shared read=1.335
                                ->  Parallel Seq Scan on review_2013_11 r_167  (cost=0.00..149.75 rows=5075 width=24) (actual time=0.549..2.651 rows=8628 loops=1)
                                      Buffers: shared read=99
                                      I/O Timings: shared read=1.551
                                ->  Parallel Seq Scan on review_2013_10 r_166  (cost=0.00..125.85 rows=4285 width=24) (actual time=0.301..2.395 rows=7284 loops=1)
                                      Buffers: shared read=83
                                      I/O Timings: shared read=1.344
                                ->  Parallel Seq Scan on review_2013_02 r_158  (cost=0.00..122.79 rows=4179 width=24) (actual time=0.369..1.921 rows=7105 loops=1)
                                      Buffers: shared read=81
                                      I/O Timings: shared read=1.201
                                ->  Parallel Seq Scan on review_2013_08 r_164  (cost=0.00..119.81 rows=4081 width=24) (actual time=0.729..2.035 rows=6937 loops=1)
                                      Buffers: shared read=79
                                      I/O Timings: shared read=1.403
                                ->  Parallel Seq Scan on review_2013_03 r_159  (cost=0.00..110.67 rows=3767 width=24) (actual time=0.847..2.778 rows=6404 loops=1)
                                      Buffers: shared read=73
                                      I/O Timings: shared read=2.124
                                ->  Parallel Seq Scan on review_2013_07 r_163  (cost=0.00..110.34 rows=3734 width=24) (actual time=0.370..2.028 rows=6348 loops=1)
                                      Buffers: shared read=73
                                      I/O Timings: shared read=1.352
                                ->  Parallel Seq Scan on review_2013_09 r_165  (cost=0.00..103.08 rows=3508 width=24) (actual time=0.394..1.945 rows=5963 loops=1)
                                      Buffers: shared read=68
                                      I/O Timings: shared read=1.200
                                ->  Parallel Seq Scan on review_2013_04 r_160  (cost=0.00..102.78 rows=3478 width=24) (actual time=0.436..2.034 rows=5912 loops=1)
                                      Buffers: shared read=68
                                      I/O Timings: shared read=1.188
                                ->  Parallel Seq Scan on review_2013_05 r_161  (cost=0.00..95.61 rows=3261 width=24) (actual time=0.439..1.885 rows=5544 loops=1)
                                      Buffers: shared read=63
                                      I/O Timings: shared read=1.164
                                ->  Parallel Seq Scan on review_2013_06 r_162  (cost=0.00..92.10 rows=3110 width=24) (actual time=0.417..1.730 rows=5287 loops=1)
                                      Buffers: shared read=61
                                      I/O Timings: shared read=1.263
                                ->  Parallel Seq Scan on review_2012_11 r_155  (cost=0.00..69.63 rows=2363 width=24) (actual time=0.433..1.498 rows=4017 loops=1)
                                      Buffers: shared read=46
                                      I/O Timings: shared read=1.024
                                ->  Parallel Seq Scan on review_2023_05 r_281  (cost=0.00..64.85 rows=2185 width=24) (actual time=0.015..0.318 rows=3714 loops=1)
                                      Buffers: shared hit=43
                                ->  Parallel Seq Scan on review_2011_12 r_144  (cost=0.00..55.91 rows=1891 width=24) (actual time=1.022..2.004 rows=3215 loops=1)
                                      Buffers: shared read=37
                                      I/O Timings: shared read=1.717
                                ->  Parallel Seq Scan on review_2012_01 r_145  (cost=0.00..53.06 rows=1806 width=24) (actual time=1.067..2.277 rows=3071 loops=1)
                                      Buffers: shared read=35
                                      I/O Timings: shared read=1.869
                                ->  Parallel Seq Scan on review_2012_10 r_154  (cost=0.00..43.94 rows=1494 width=24) (actual time=0.485..1.416 rows=2540 loops=1)
                                      Buffers: shared read=29
                                      I/O Timings: shared read=1.089
                                ->  Parallel Seq Scan on review_2012_09 r_153  (cost=0.00..36.34 rows=1234 width=24) (actual time=2.742..3.459 rows=2097 loops=1)
                                      Buffers: shared read=24
                                      I/O Timings: shared read=3.193
                                ->  Parallel Seq Scan on review_2012_08 r_152  (cost=0.00..35.96 rows=1196 width=24) (actual time=0.412..2.807 rows=2033 loops=1)
                                      Buffers: shared read=24
                                      I/O Timings: shared read=2.569
                                ->  Parallel Seq Scan on review_2010_12 r_132  (cost=0.00..34.55 rows=1155 width=24) (actual time=0.304..1.140 rows=1964 loops=1)
                                      Buffers: shared read=23
                                      I/O Timings: shared read=0.859
                                ->  Parallel Seq Scan on review_2011_01 r_133  (cost=0.00..34.52 rows=1152 width=24) (actual time=0.361..1.118 rows=1959 loops=1)
                                      Buffers: shared read=23
                                      I/O Timings: shared read=0.915
                                ->  Parallel Seq Scan on review_2012_07 r_151  (cost=0.00..30.15 rows=1015 width=24) (actual time=0.342..0.852 rows=1726 loops=1)
                                      Buffers: shared read=20
                                      I/O Timings: shared read=0.646
                                ->  Parallel Seq Scan on review_2012_03 r_147  (cost=0.00..27.28 rows=928 width=24) (actual time=0.310..0.890 rows=1578 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.707
                                ->  Parallel Seq Scan on review_2011_11 r_143  (cost=0.00..27.19 rows=919 width=24) (actual time=0.440..1.248 rows=1563 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=1.049
                                ->  Parallel Seq Scan on review_2012_06 r_150  (cost=0.00..27.12 rows=912 width=24) (actual time=0.337..1.322 rows=1551 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=1.115
                                ->  Parallel Seq Scan on review_2012_05 r_149  (cost=0.00..27.03 rows=903 width=24) (actual time=0.423..1.217 rows=1535 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.986
                                ->  Parallel Seq Scan on review_2011_09 r_141  (cost=0.00..27.01 rows=901 width=24) (actual time=0.364..0.995 rows=1531 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.780
                                ->  Parallel Seq Scan on review_2012_02 r_146  (cost=0.00..26.98 rows=898 width=24) (actual time=0.394..0.979 rows=1527 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.763
                                ->  Parallel Seq Scan on review_2012_04 r_148  (cost=0.00..25.67 rows=867 width=24) (actual time=0.413..2.214 rows=1474 loops=1)
                                      Buffers: shared read=17
                                      I/O Timings: shared read=2.017
                                ->  Parallel Seq Scan on review_2023_06 r_282  (cost=0.00..25.62 rows=862 width=24) (actual time=0.015..0.191 rows=1466 loops=1)
                                      Buffers: shared hit=17
                                ->  Parallel Seq Scan on review_2011_10 r_142  (cost=0.00..25.57 rows=857 width=24) (actual time=0.369..1.451 rows=1457 loops=1)
                                      Buffers: shared read=17
                                      I/O Timings: shared read=1.256
                                ->  Parallel Seq Scan on review_2011_08 r_140  (cost=0.00..22.39 rows=739 width=24) (actual time=0.304..0.848 rows=1257 loops=1)
                                      Buffers: shared read=15
                                      I/O Timings: shared read=0.681
                                ->  Parallel Seq Scan on review_2011_07 r_139  (cost=0.00..20.74 rows=674 width=24) (actual time=0.384..1.117 rows=1145 loops=1)
                                      Buffers: shared read=14
                                      I/O Timings: shared read=0.961
                                ->  Parallel Seq Scan on review_2023_07 r_283  (cost=0.00..19.22 rows=622 width=24) (actual time=0.013..0.089 rows=1058 loops=1)
                                      Buffers: shared hit=13
                                ->  Parallel Seq Scan on review_2011_05 r_137  (cost=0.00..17.98 rows=598 width=24) (actual time=0.345..0.821 rows=1017 loops=1)
                                      Buffers: shared read=12
                                      I/O Timings: shared read=0.708
                                ->  Parallel Seq Scan on review_2011_03 r_135  (cost=0.00..16.68 rows=568 width=24) (actual time=0.322..0.746 rows=966 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.609
                                ->  Parallel Seq Scan on review_2011_02 r_134  (cost=0.00..16.29 rows=529 width=24) (actual time=0.344..0.626 rows=899 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.518
                                ->  Parallel Seq Scan on review_2011_06 r_138  (cost=0.00..16.26 rows=526 width=24) (actual time=0.333..0.976 rows=894 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.852
                                ->  Parallel Seq Scan on review_2011_04 r_136  (cost=0.00..16.22 rows=522 width=24) (actual time=0.340..0.974 rows=887 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.817
                                ->  Parallel Seq Scan on review_2010_11 r_131  (cost=0.00..15.12 rows=512 width=24) (actual time=0.310..0.712 rows=871 loops=1)
                                      Buffers: shared read=10
                                      I/O Timings: shared read=0.569
                                ->  Parallel Seq Scan on review_2010_01 r_121  (cost=0.00..14.74 rows=474 width=24) (actual time=0.357..0.804 rows=806 loops=1)
                                      Buffers: shared read=10
                                      I/O Timings: shared read=0.675
                                ->  Parallel Seq Scan on review_2023_08 r_284  (cost=0.00..13.52 rows=452 width=24) (actual time=0.011..0.071 rows=768 loops=1)
                                      Buffers: shared hit=9
                                ->  Parallel Seq Scan on review_2009_12 r_120  (cost=0.00..13.38 rows=438 width=24) (actual time=0.210..0.500 rows=745 loops=1)
                                      Buffers: shared read=9
                                      I/O Timings: shared read=0.414
                                ->  Parallel Seq Scan on review_2000_01 r_1  (cost=0.00..12.00 rows=200 width=58) (actual time=0.001..0.001 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2000_02 r_2  (cost=0.00..12.00 rows=200 width=58) (actual time=0.000..0.001 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2000_03 r_3  (cost=0.00..12.00 rows=200 width=58) (actual time=0.183..0.183 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.173
                                ->  Parallel Seq Scan on review_2000_04 r_4  (cost=0.00..12.00 rows=200 width=58) (actual time=0.001..0.001 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2000_05 r_5  (cost=0.00..12.00 rows=200 width=58) (actual time=0.213..0.213 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.203
                                ->  Parallel Seq Scan on review_2000_06 r_6  (cost=0.00..12.00 rows=200 width=58) (actual time=0.001..0.001 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2000_07 r_7  (cost=0.00..12.00 rows=200 width=58) (actual time=0.214..0.215 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.205
                                ->  Parallel Seq Scan on review_2000_08 r_8  (cost=0.00..12.00 rows=200 width=58) (actual time=0.227..0.229 rows=4 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.215
                                ->  Parallel Seq Scan on review_2000_09 r_9  (cost=0.00..12.00 rows=200 width=58) (actual time=0.330..0.331 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.319
                                ->  Parallel Seq Scan on review_2000_10 r_10  (cost=0.00..12.00 rows=200 width=58) (actual time=0.468..0.471 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.450
                                ->  Parallel Seq Scan on review_2000_11 r_11  (cost=0.00..12.00 rows=200 width=58) (actual time=0.261..0.263 rows=4 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.244
                                ->  Parallel Seq Scan on review_2000_12 r_12  (cost=0.00..12.00 rows=200 width=58) (actual time=0.208..0.210 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.199
                                ->  Parallel Seq Scan on review_2001_01 r_13  (cost=0.00..12.00 rows=200 width=58) (actual time=0.308..0.311 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.297
                                ->  Parallel Seq Scan on review_2001_02 r_14  (cost=0.00..12.00 rows=200 width=58) (actual time=0.401..0.402 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.386
                                ->  Parallel Seq Scan on review_2001_03 r_15  (cost=0.00..12.00 rows=200 width=58) (actual time=0.398..0.400 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.380
                                ->  Parallel Seq Scan on review_2001_04 r_16  (cost=0.00..12.00 rows=200 width=58) (actual time=0.275..0.276 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.258
                                ->  Parallel Seq Scan on review_2001_05 r_17  (cost=0.00..12.00 rows=200 width=58) (actual time=0.182..0.183 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.170
                                ->  Parallel Seq Scan on review_2001_06 r_18  (cost=0.00..12.00 rows=200 width=58) (actual time=0.188..0.189 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.180
                                ->  Parallel Seq Scan on review_2001_07 r_19  (cost=0.00..12.00 rows=200 width=58) (actual time=0.188..0.188 rows=2 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.180
                                ->  Parallel Seq Scan on review_2001_08 r_20  (cost=0.00..12.00 rows=200 width=58) (actual time=0.186..0.187 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.179
                                ->  Parallel Seq Scan on review_2001_09 r_21  (cost=0.00..12.00 rows=200 width=58) (actual time=0.001..0.001 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2001_10 r_22  (cost=0.00..12.00 rows=200 width=58) (actual time=0.171..0.172 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.163
                                ->  Parallel Seq Scan on review_2001_11 r_23  (cost=0.00..12.00 rows=200 width=58) (actual time=0.193..0.194 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.185
                                ->  Parallel Seq Scan on review_2001_12 r_24  (cost=0.00..12.00 rows=200 width=58) (actual time=0.173..0.175 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.164
                                ->  Parallel Seq Scan on review_2002_01 r_25  (cost=0.00..12.00 rows=200 width=58) (actual time=0.189..0.191 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.181
                                ->  Parallel Seq Scan on review_2002_02 r_26  (cost=0.00..12.00 rows=200 width=58) (actual time=0.171..0.172 rows=9 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.163
                                ->  Parallel Seq Scan on review_2002_03 r_27  (cost=0.00..12.00 rows=200 width=58) (actual time=0.190..0.191 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.182
                                ->  Parallel Seq Scan on review_2002_04 r_28  (cost=0.00..12.00 rows=200 width=58) (actual time=0.195..0.196 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.187
                                ->  Parallel Seq Scan on review_2002_05 r_29  (cost=0.00..12.00 rows=200 width=58) (actual time=0.220..0.221 rows=11 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.209
                                ->  Parallel Seq Scan on review_2002_06 r_30  (cost=0.00..12.00 rows=200 width=58) (actual time=0.195..0.198 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.186
                                ->  Parallel Seq Scan on review_2002_07 r_31  (cost=0.00..12.00 rows=200 width=58) (actual time=0.190..0.192 rows=8 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.183
                                ->  Parallel Seq Scan on review_2002_08 r_32  (cost=0.00..12.00 rows=200 width=58) (actual time=0.194..0.194 rows=2 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.186
                                ->  Parallel Seq Scan on review_2002_09 r_33  (cost=0.00..12.00 rows=200 width=58) (actual time=0.202..0.204 rows=9 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.192
                                ->  Parallel Seq Scan on review_2002_10 r_34  (cost=0.00..12.00 rows=200 width=58) (actual time=0.227..0.229 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.218
                                ->  Parallel Seq Scan on review_2002_11 r_35  (cost=0.00..12.00 rows=200 width=58) (actual time=0.175..0.177 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.167
                                ->  Parallel Seq Scan on review_2002_12 r_36  (cost=0.00..12.00 rows=200 width=58) (actual time=0.204..0.206 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.195
                                ->  Parallel Seq Scan on review_2003_01 r_37  (cost=0.00..12.00 rows=200 width=58) (actual time=0.278..0.281 rows=22 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.269
                                ->  Parallel Seq Scan on review_2003_02 r_38  (cost=0.00..12.00 rows=200 width=58) (actual time=0.235..0.237 rows=12 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.198
                                ->  Parallel Seq Scan on review_2003_03 r_39  (cost=0.00..12.00 rows=200 width=58) (actual time=0.202..0.203 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.194
                                ->  Parallel Seq Scan on review_2003_04 r_40  (cost=0.00..12.00 rows=200 width=58) (actual time=0.218..0.219 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.209
                                ->  Parallel Seq Scan on review_2003_05 r_41  (cost=0.00..12.00 rows=200 width=58) (actual time=0.210..0.212 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.201
                                ->  Parallel Seq Scan on review_2003_06 r_42  (cost=0.00..12.00 rows=200 width=58) (actual time=0.182..0.183 rows=10 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.174
                                ->  Parallel Seq Scan on review_2003_07 r_43  (cost=0.00..12.00 rows=200 width=58) (actual time=0.197..0.199 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.190
                                ->  Parallel Seq Scan on review_2003_08 r_44  (cost=0.00..12.00 rows=200 width=58) (actual time=0.197..0.198 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.189
                                ->  Parallel Seq Scan on review_2003_09 r_45  (cost=0.00..12.00 rows=200 width=58) (actual time=0.294..0.296 rows=10 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.286
                                ->  Parallel Seq Scan on review_2003_10 r_46  (cost=0.00..12.00 rows=200 width=58) (actual time=0.298..0.300 rows=20 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.287
                                ->  Parallel Seq Scan on review_2003_11 r_47  (cost=0.00..12.00 rows=200 width=58) (actual time=0.578..0.582 rows=38 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.561
                                ->  Parallel Seq Scan on review_2003_12 r_48  (cost=0.00..12.00 rows=200 width=58) (actual time=0.430..0.433 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.417
                                ->  Parallel Seq Scan on review_2004_01 r_49  (cost=0.00..12.00 rows=200 width=58) (actual time=0.230..0.234 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.219
                                ->  Parallel Seq Scan on review_2004_02 r_50  (cost=0.00..12.00 rows=200 width=58) (actual time=0.287..0.290 rows=22 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.277
                                ->  Parallel Seq Scan on review_2004_03 r_51  (cost=0.00..12.00 rows=200 width=58) (actual time=0.325..0.327 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.313
                                ->  Parallel Seq Scan on review_2004_04 r_52  (cost=0.00..12.00 rows=200 width=58) (actual time=0.238..0.241 rows=20 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.228
                                ->  Parallel Seq Scan on review_2004_05 r_53  (cost=0.00..12.00 rows=200 width=58) (actual time=0.235..0.238 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.224
                                ->  Parallel Seq Scan on review_2004_06 r_54  (cost=0.00..12.00 rows=200 width=58) (actual time=0.219..0.221 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.210
                                ->  Parallel Seq Scan on review_2004_07 r_55  (cost=0.00..12.00 rows=200 width=58) (actual time=0.305..0.308 rows=11 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.294
                                ->  Parallel Seq Scan on review_2004_08 r_56  (cost=0.00..12.00 rows=200 width=58) (actual time=0.305..0.308 rows=21 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.295
                                ->  Parallel Seq Scan on review_2004_09 r_57  (cost=0.00..12.00 rows=200 width=58) (actual time=0.322..0.326 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.311
                                ->  Parallel Seq Scan on review_2004_10 r_58  (cost=0.00..12.00 rows=200 width=58) (actual time=0.281..0.286 rows=49 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.272
                                ->  Parallel Seq Scan on review_2005_06 r_66  (cost=0.00..12.00 rows=200 width=58) (actual time=0.320..0.324 rows=34 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.308
                                ->  Parallel Seq Scan on review_2005_07 r_67  (cost=0.00..12.00 rows=200 width=58) (actual time=0.299..0.304 rows=40 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.288
                                ->  Parallel Seq Scan on review_2006_04 r_76  (cost=0.00..12.00 rows=200 width=58) (actual time=0.326..0.331 rows=40 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.312
                                ->  Parallel Seq Scan on review_2006_05 r_77  (cost=0.00..12.00 rows=200 width=58) (actual time=0.321..0.324 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.311
                                ->  Parallel Seq Scan on review_2006_06 r_78  (cost=0.00..12.00 rows=200 width=58) (actual time=0.344..0.347 rows=25 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.330
                                ->  Parallel Seq Scan on review_2006_07 r_79  (cost=0.00..12.00 rows=200 width=58) (actual time=0.294..0.298 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.280
                                ->  Parallel Seq Scan on review_2006_08 r_80  (cost=0.00..12.00 rows=200 width=58) (actual time=0.339..0.343 rows=28 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.326
                                ->  Parallel Seq Scan on review_2006_09 r_81  (cost=0.00..12.00 rows=200 width=58) (actual time=0.413..0.416 rows=21 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.401
                                ->  Parallel Seq Scan on review_2006_10 r_82  (cost=0.00..12.00 rows=200 width=58) (actual time=0.226..0.231 rows=46 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.213
                                ->  Parallel Seq Scan on review_2007_04 r_88  (cost=0.00..12.00 rows=200 width=58) (actual time=0.911..0.916 rows=41 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.891
                                ->  Parallel Seq Scan on review_2009_01 r_109  (cost=0.00..10.62 rows=362 width=24) (actual time=0.494..1.561 rows=616 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=1.448
                                ->  Parallel Seq Scan on review_2010_10 r_130  (cost=0.00..10.58 rows=358 width=24) (actual time=0.616..0.971 rows=609 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.876
                                ->  Parallel Seq Scan on review_2010_08 r_128  (cost=0.00..10.53 rows=353 width=24) (actual time=0.275..0.814 rows=600 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.699
                                ->  Parallel Seq Scan on review_2010_09 r_129  (cost=0.00..10.45 rows=345 width=24) (actual time=0.393..1.084 rows=586 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.997
                                ->  Parallel Seq Scan on review_2010_07 r_127  (cost=0.00..9.08 rows=308 width=24) (actual time=0.513..0.809 rows=524 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.750
                                ->  Parallel Seq Scan on review_2010_02 r_122  (cost=0.00..8.98 rows=298 width=24) (actual time=0.595..0.963 rows=506 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.909
                                ->  Parallel Seq Scan on review_2008_12 r_108  (cost=0.00..8.94 rows=294 width=24) (actual time=0.216..0.542 rows=499 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.485
                                ->  Parallel Seq Scan on review_2010_05 r_125  (cost=0.00..7.41 rows=241 width=24) (actual time=0.222..0.441 rows=410 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.387
                                ->  Parallel Seq Scan on review_2010_03 r_123  (cost=0.00..7.25 rows=225 width=24) (actual time=0.336..0.527 rows=383 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.463
                                ->  Parallel Seq Scan on review_2010_06 r_126  (cost=0.00..7.20 rows=220 width=24) (actual time=0.213..0.318 rows=374 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.270
                                ->  Parallel Seq Scan on review_2009_11 r_119  (cost=0.00..7.12 rows=212 width=24) (actual time=0.287..0.496 rows=360 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.448
                                ->  Parallel Seq Scan on review_2010_04 r_124  (cost=0.00..7.12 rows=212 width=24) (actual time=0.221..0.437 rows=360 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.391
                                ->  Parallel Seq Scan on review_2007_12 r_96  (cost=0.00..5.85 rows=185 width=24) (actual time=0.201..0.294 rows=315 loops=1)
                                      Buffers: shared read=4
                                      I/O Timings: shared read=0.252
                                ->  Parallel Seq Scan on review_2009_10 r_118  (cost=0.00..5.66 rows=166 width=24) (actual time=0.315..0.434 rows=282 loops=1)
                                      Buffers: shared read=4
                                      I/O Timings: shared read=0.379
                                ->  Parallel Seq Scan on review_2008_11 r_107  (cost=0.00..4.53 rows=153 width=24) (actual time=0.291..0.324 rows=260 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.286
                                ->  Parallel Seq Scan on review_2009_09 r_117  (cost=0.00..4.52 rows=152 width=24) (actual time=0.271..0.299 rows=259 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.268
                                ->  Parallel Seq Scan on review_2008_01 r_97  (cost=0.00..4.50 rows=150 width=24) (actual time=0.274..0.302 rows=255 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.270
                                ->  Parallel Seq Scan on review_2009_02 r_110  (cost=0.00..4.47 rows=147 width=24) (actual time=0.277..0.351 rows=250 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.319
                                ->  Parallel Seq Scan on review_2007_01 r_85  (cost=0.00..4.38 rows=138 width=24) (actual time=0.184..0.275 rows=235 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.244
                                ->  Parallel Seq Scan on review_2009_08 r_116  (cost=0.00..4.36 rows=136 width=24) (actual time=0.191..0.323 rows=232 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.290
                                ->  Parallel Seq Scan on review_2009_06 r_114  (cost=0.00..4.32 rows=132 width=24) (actual time=0.232..0.266 rows=225 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.231
                                ->  Parallel Seq Scan on review_2009_05 r_113  (cost=0.00..4.31 rows=131 width=24) (actual time=0.224..0.274 rows=223 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.224
                                ->  Parallel Seq Scan on review_2009_04 r_112  (cost=0.00..4.24 rows=124 width=24) (actual time=0.250..0.343 rows=211 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.308
                                ->  Parallel Seq Scan on review_2009_07 r_115  (cost=0.00..4.22 rows=122 width=24) (actual time=0.212..0.317 rows=207 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.282
                                ->  Parallel Seq Scan on review_2008_08 r_104  (cost=0.00..4.18 rows=118 width=24) (actual time=0.340..0.393 rows=200 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.337
                                ->  Parallel Seq Scan on review_2008_07 r_103  (cost=0.00..4.08 rows=108 width=24) (actual time=0.319..0.536 rows=183 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.496
                                ->  Parallel Seq Scan on review_2009_03 r_111  (cost=0.00..4.06 rows=106 width=24) (actual time=0.335..0.373 rows=181 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.333
                                ->  Parallel Seq Scan on review_2008_10 r_106  (cost=0.00..3.01 rows=101 width=24) (actual time=0.298..0.442 rows=171 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.407
                                ->  Parallel Seq Scan on review_2008_09 r_105  (cost=0.00..2.91 rows=91 width=24) (actual time=0.343..0.369 rows=155 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.337
                                ->  Parallel Seq Scan on review_2006_12 r_84  (cost=0.00..2.82 rows=82 width=24) (actual time=0.352..0.375 rows=140 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.344
                                ->  Parallel Seq Scan on review_2008_03 r_99  (cost=0.00..2.79 rows=79 width=24) (actual time=0.353..0.377 rows=134 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.343
                                ->  Parallel Seq Scan on review_2008_06 r_102  (cost=0.00..2.75 rows=75 width=24) (actual time=0.337..0.360 rows=127 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.326
                                ->  Parallel Seq Scan on review_2007_11 r_95  (cost=0.00..2.70 rows=70 width=24) (actual time=0.426..0.445 rows=119 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.414
                                ->  Parallel Seq Scan on review_2008_05 r_101  (cost=0.00..2.68 rows=68 width=24) (actual time=0.275..0.292 rows=116 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.264
                                ->  Parallel Seq Scan on review_2005_12 r_72  (cost=0.00..2.65 rows=65 width=24) (actual time=0.218..0.285 rows=110 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.261
                                ->  Parallel Seq Scan on review_2005_10 r_70  (cost=0.00..2.61 rows=61 width=24) (actual time=0.251..0.271 rows=103 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.246
                                ->  Parallel Seq Scan on review_2008_04 r_100  (cost=0.00..2.61 rows=61 width=24) (actual time=0.223..0.285 rows=103 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.260
                                ->  Parallel Seq Scan on review_2007_10 r_94  (cost=0.00..2.60 rows=60 width=24) (actual time=0.320..0.340 rows=102 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.313
                                ->  Parallel Seq Scan on review_2008_02 r_98  (cost=0.00..2.59 rows=59 width=24) (actual time=0.359..0.421 rows=100 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.396
                                ->  Parallel Seq Scan on review_2004_12 r_60  (cost=0.00..1.48 rows=48 width=24) (actual time=0.701..0.710 rows=82 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.685
                                ->  Parallel Seq Scan on review_2006_11 r_83  (cost=0.00..1.48 rows=48 width=24) (actual time=0.550..0.559 rows=82 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.532
                                ->  Parallel Seq Scan on review_2005_11 r_71  (cost=0.00..1.46 rows=46 width=24) (actual time=0.545..0.554 rows=78 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.527
                                ->  Parallel Seq Scan on review_2005_01 r_61  (cost=0.00..1.43 rows=43 width=24) (actual time=0.331..0.340 rows=73 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.312
                                ->  Parallel Seq Scan on review_2007_08 r_92  (cost=0.00..1.43 rows=43 width=24) (actual time=0.411..0.419 rows=73 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.390
                                ->  Parallel Seq Scan on review_2007_05 r_89  (cost=0.00..1.42 rows=42 width=24) (actual time=0.386..0.394 rows=72 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.373
                                ->  Parallel Seq Scan on review_2007_06 r_90  (cost=0.00..1.42 rows=42 width=24) (actual time=0.331..0.339 rows=72 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.317
                                ->  Parallel Seq Scan on review_2005_08 r_68  (cost=0.00..1.41 rows=41 width=24) (actual time=0.416..0.425 rows=70 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.404
                                ->  Parallel Seq Scan on review_2007_03 r_87  (cost=0.00..1.40 rows=40 width=24) (actual time=0.299..0.308 rows=68 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.287
                                ->  Parallel Seq Scan on review_2006_01 r_73  (cost=0.00..1.39 rows=39 width=24) (actual time=0.479..0.487 rows=66 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.466
                                ->  Parallel Seq Scan on review_2007_02 r_86  (cost=0.00..1.38 rows=38 width=24) (actual time=0.361..0.369 rows=65 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.348
                                ->  Parallel Seq Scan on review_2007_07 r_91  (cost=0.00..1.38 rows=38 width=24) (actual time=0.362..0.370 rows=64 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.344
                                ->  Parallel Seq Scan on review_2005_02 r_62  (cost=0.00..1.35 rows=35 width=24) (actual time=0.626..0.633 rows=59 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.607
                                ->  Parallel Seq Scan on review_2005_03 r_63  (cost=0.00..1.34 rows=34 width=24) (actual time=0.852..0.856 rows=58 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.835
                                ->  Parallel Seq Scan on review_2004_11 r_59  (cost=0.00..1.34 rows=34 width=24) (actual time=2.915..2.922 rows=57 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=2.894
                                ->  Parallel Seq Scan on review_2006_02 r_74  (cost=0.00..1.33 rows=33 width=24) (actual time=0.995..1.002 rows=56 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.974
                                ->  Parallel Seq Scan on review_2006_03 r_75  (cost=0.00..1.33 rows=33 width=24) (actual time=1.422..1.428 rows=56 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=1.403
                                ->  Parallel Seq Scan on review_2005_05 r_65  (cost=0.00..1.32 rows=32 width=24) (actual time=1.267..1.274 rows=55 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=1.245
                                ->  Parallel Seq Scan on review_2005_09 r_69  (cost=0.00..1.32 rows=32 width=24) (actual time=0.290..0.294 rows=54 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.277
                                ->  Parallel Seq Scan on review_2023_09 r_285  (cost=0.00..1.31 rows=31 width=24) (actual time=0.007..0.013 rows=53 loops=1)
                                      Buffers: shared hit=1
                                ->  Parallel Seq Scan on review_2005_04 r_64  (cost=0.00..1.31 rows=31 width=24) (actual time=0.333..0.338 rows=52 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.316
                                ->  Parallel Seq Scan on review_2007_09 r_93  (cost=0.00..1.31 rows=31 width=24) (actual time=7.098..7.103 rows=52 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=7.062
                          ->  Parallel Hash  (cost=25143.97..25143.97 rows=5939 width=11) (actual time=221.647..221.647 rows=5050 loops=3)
                                Buckets: 16384  Batches: 1  Memory Usage: 896kB
                                Buffers: shared hit=96 read=20408
                                I/O Timings: shared read=23.481
                                ->  Parallel Seq Scan on product p  (cost=0.00..25143.97 rows=5939 width=11) (actual time=195.882..220.105 rows=5050 loops=3)
                                      Filter: (seller_id = 16)
                                      Rows Removed by Filter: 291908
                                      Buffers: shared hit=96 read=20408
                                      I/O Timings: shared read=23.481
Planning:
  Buffers: shared hit=40 read=1
  I/O Timings: shared read=0.067
Planning Time: 7.834 ms
JIT:
  Functions: 1752
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 62.248 ms, Inlining 0.000 ms, Optimization 37.690 ms, Emission 553.831 ms, Total 653.769 ms
Execution Time: 874.228 ms
```

### Q6 динамика отзывов продавца (партиции + B-tree) — фаза after
Buffers: Buffers: shared hit=47 read=54654 written=1208
```
Finalize GroupAggregate  (cost=102644.93..111852.25 rows=67712 width=44) (actual time=678.431..686.270 rows=155 loops=1)
  Group Key: ((date_trunc('month'::text, r.review_ts))::date)
  Buffers: shared hit=47 read=54654 written=1208
  I/O Timings: shared read=114.845 write=5.382
  ->  Gather Merge  (cost=102644.93..109933.75 rows=56426 width=44) (actual time=678.397..686.085 rows=158 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=47 read=54654 written=1208
        I/O Timings: shared read=114.845 write=5.382
        ->  Partial GroupAggregate  (cost=101644.91..102420.76 rows=28213 width=44) (actual time=630.333..636.768 rows=53 loops=3)
              Group Key: ((date_trunc('month'::text, r.review_ts))::date)
              Buffers: shared hit=47 read=54654 written=1208
              I/O Timings: shared read=114.845 write=5.382
              ->  Sort  (cost=101644.91..101715.44 rows=28213 width=9) (actual time=630.220..632.121 rows=44880 loops=3)
                    Sort Key: ((date_trunc('month'::text, r.review_ts))::date)
                    Sort Method: quicksort  Memory: 3241kB
                    Buffers: shared hit=47 read=54654 written=1208
                    I/O Timings: shared read=114.845 write=5.382
                    Worker 0:  Sort Method: quicksort  Memory: 3415kB
                    Worker 1:  Sort Method: quicksort  Memory: 3213kB
                    ->  Parallel Hash Join  (cost=20397.77..99559.39 rows=28213 width=9) (actual time=226.487..624.135 rows=44880 loops=3)
                          Hash Cond: ((r.parent_asin)::text = (p.parent_asin)::text)
                          Buffers: shared hit=31 read=54654 written=1208
                          I/O Timings: shared read=114.845 write=5.382
                          ->  Parallel Append  (cost=0.00..74796.58 rows=1609124 width=24) (actual time=0.077..244.115 rows=1287295 loops=3)
                                Buffers: shared read=44034 written=1053
                                I/O Timings: shared read=99.658 write=4.178
                                ->  Seq Scan on review_2000_01 r_1  (cost=0.00..0.00 rows=1 width=58) (actual time=0.038..0.038 rows=0 loops=1)
                                ->  Seq Scan on review_2000_02 r_2  (cost=0.00..0.00 rows=1 width=58) (actual time=0.004..0.004 rows=0 loops=1)
                                ->  Seq Scan on review_2000_04 r_4  (cost=0.00..0.00 rows=1 width=58) (actual time=0.014..0.014 rows=0 loops=1)
                                ->  Seq Scan on review_2000_06 r_6  (cost=0.00..0.00 rows=1 width=58) (actual time=0.003..0.003 rows=0 loops=1)
                                ->  Seq Scan on review_2001_09 r_21  (cost=0.00..0.00 rows=1 width=58) (actual time=0.004..0.004 rows=0 loops=1)
                                ->  Parallel Seq Scan on review_2020_01 r_241  (cost=0.00..1493.10 rows=50910 width=24) (actual time=0.037..12.238 rows=86547 loops=1)
                                      Buffers: shared read=984
                                      I/O Timings: shared read=3.308
                                ->  Parallel Seq Scan on review_2019_12 r_240  (cost=0.00..1303.25 rows=44425 width=24) (actual time=0.080..11.357 rows=75523 loops=1)
                                      Buffers: shared read=859
                                      I/O Timings: shared read=3.166
                                ->  Parallel Seq Scan on review_2019_01 r_229  (cost=0.00..1245.68 rows=42468 width=24) (actual time=0.050..11.333 rows=72196 loops=1)
                                      Buffers: shared read=821 written=1
                                      I/O Timings: shared read=3.043 write=0.064
                                ->  Parallel Seq Scan on review_2022_12 r_276  (cost=0.00..1230.74 rows=41974 width=24) (actual time=0.042..11.573 rows=71356 loops=1)
                                      Buffers: shared read=811
                                      I/O Timings: shared read=2.967
                                ->  Parallel Seq Scan on review_2023_01 r_277  (cost=0.00..1206.49 rows=41149 width=24) (actual time=0.047..9.071 rows=69954 loops=1)
                                      Buffers: shared read=795
                                      I/O Timings: shared read=2.553
                                ->  Parallel Seq Scan on review_2017_01 r_205  (cost=0.00..1057.37 rows=36037 width=24) (actual time=0.042..7.752 rows=61263 loops=1)
                                      Buffers: shared read=697 written=1
                                      I/O Timings: shared read=2.257 write=0.030
                                ->  Parallel Seq Scan on review_2018_12 r_228  (cost=0.00..1044.12 rows=35612 width=24) (actual time=0.046..7.146 rows=60541 loops=1)
                                      Buffers: shared read=688 written=1
                                      I/O Timings: shared read=2.002 write=0.011
                                ->  Parallel Seq Scan on review_2016_12 r_204  (cost=0.00..1007.29 rows=34329 width=24) (actual time=0.040..6.587 rows=58359 loops=1)
                                      Buffers: shared read=664
                                      I/O Timings: shared read=1.962
                                ->  Parallel Seq Scan on review_2022_11 r_275  (cost=0.00..973.92 rows=33192 width=24) (actual time=0.040..6.433 rows=56426 loops=1)
                                      Buffers: shared read=642 written=36
                                      I/O Timings: shared read=1.655 write=0.240
                                ->  Parallel Seq Scan on review_2018_01 r_217  (cost=0.00..961.92 rows=32792 width=24) (actual time=0.043..6.331 rows=55746 loops=1)
                                      Buffers: shared read=634 written=32
                                      I/O Timings: shared read=1.583 write=0.135
                                ->  Parallel Seq Scan on review_2021_01 r_253  (cost=0.00..925.44 rows=31544 width=24) (actual time=0.030..8.629 rows=53624 loops=1)
                                      Buffers: shared read=610 written=4
                                      I/O Timings: shared read=1.815 write=0.047
                                ->  Parallel Seq Scan on review_2020_12 r_252  (cost=0.00..874.11 rows=29811 width=24) (actual time=0.037..5.331 rows=50678 loops=1)
                                      Buffers: shared read=576
                                      I/O Timings: shared read=1.463
                                ->  Parallel Seq Scan on review_2023_03 r_279  (cost=0.00..870.88 rows=29688 width=24) (actual time=0.034..5.346 rows=50470 loops=1)
                                      Buffers: shared read=574 written=2
                                      I/O Timings: shared read=1.366 write=0.052
                                ->  Parallel Seq Scan on review_2016_01 r_193  (cost=0.00..869.46 rows=29646 width=24) (actual time=0.046..8.357 rows=50398 loops=1)
                                      Buffers: shared read=573 written=3
                                      I/O Timings: shared read=1.874 write=0.027
                                ->  Parallel Seq Scan on review_2020_02 r_242  (cost=0.00..828.55 rows=28255 width=24) (actual time=0.032..5.021 rows=48033 loops=1)
                                      Buffers: shared read=546 written=2
                                      I/O Timings: shared read=1.331 write=0.015
                                ->  Parallel Seq Scan on review_2019_07 r_235  (cost=0.00..801.20 rows=27320 width=24) (actual time=0.044..5.305 rows=46444 loops=1)
                                      Buffers: shared read=528 written=1
                                      I/O Timings: shared read=1.311 write=0.007
                                ->  Parallel Seq Scan on review_2015_01 r_181  (cost=0.00..767.55 rows=26155 width=24) (actual time=0.036..7.036 rows=44463 loops=1)
                                      Buffers: shared read=506
                                      I/O Timings: shared read=1.514
                                ->  Parallel Seq Scan on review_2022_01 r_265  (cost=0.00..749.35 rows=25535 width=24) (actual time=0.033..4.452 rows=43410 loops=1)
                                      Buffers: shared read=494 written=2
                                      I/O Timings: shared read=1.109 write=0.018
                                ->  Parallel Seq Scan on review_2022_10 r_274  (cost=0.00..748.16 rows=25516 width=24) (actual time=0.033..9.197 rows=43378 loops=1)
                                      Buffers: shared read=493 written=91
                                      I/O Timings: shared read=1.096 write=0.460
                                ->  Parallel Seq Scan on review_2017_12 r_216  (cost=0.00..746.64 rows=25464 width=24) (actual time=0.041..8.458 rows=43288 loops=1)
                                      Buffers: shared read=492 written=149
                                      I/O Timings: shared read=0.741 write=0.488
                                ->  Parallel Seq Scan on review_2023_02 r_278  (cost=0.00..737.29 rows=25129 width=24) (actual time=0.037..5.131 rows=42720 loops=1)
                                      Buffers: shared read=486 written=60
                                      I/O Timings: shared read=1.315 write=0.166
                                ->  Parallel Seq Scan on review_2015_12 r_192  (cost=0.00..711.42 rows=24242 width=24) (actual time=0.037..4.687 rows=41211 loops=1)
                                      Buffers: shared read=469 written=23
                                      I/O Timings: shared read=1.225 write=0.068
                                ->  Parallel Seq Scan on review_2014_12 r_180  (cost=0.00..704.01 rows=24001 width=24) (actual time=0.036..4.633 rows=40802 loops=1)
                                      Buffers: shared read=464 written=8
                                      I/O Timings: shared read=1.353 write=0.046
                                ->  Parallel Seq Scan on review_2021_12 r_264  (cost=0.00..687.23 rows=23423 width=24) (actual time=0.038..4.399 rows=39819 loops=1)
                                      Buffers: shared read=453 written=3
                                      I/O Timings: shared read=1.279 write=0.028
                                ->  Parallel Seq Scan on review_2021_04 r_256  (cost=0.00..670.56 rows=22856 width=24) (actual time=0.037..5.574 rows=38855 loops=1)
                                      Buffers: shared read=442 written=2
                                      I/O Timings: shared read=1.434 write=0.010
                                ->  Parallel Seq Scan on review_2019_06 r_234  (cost=0.00..668.78 rows=22778 width=24) (actual time=0.031..4.190 rows=38722 loops=1)
                                      Buffers: shared read=441 written=5
                                      I/O Timings: shared read=1.201 write=0.036
                                ->  Parallel Seq Scan on review_2021_03 r_255  (cost=0.00..666.15 rows=22715 width=24) (actual time=0.032..4.206 rows=38616 loops=1)
                                      Buffers: shared read=439 written=2
                                      I/O Timings: shared read=1.243 write=0.021
                                ->  Parallel Seq Scan on review_2019_08 r_236  (cost=0.00..657.00 rows=22400 width=24) (actual time=0.059..5.164 rows=38080 loops=1)
                                      Buffers: shared read=433 written=38
                                      I/O Timings: shared read=1.263 write=0.105
                                ->  Parallel Seq Scan on review_2019_02 r_230  (cost=0.00..644.89 rows=21989 width=24) (actual time=0.037..4.270 rows=37382 loops=1)
                                      Buffers: shared read=425 written=116
                                      I/O Timings: shared read=0.831 write=0.305
                                ->  Parallel Seq Scan on review_2019_03 r_231  (cost=0.00..636.94 rows=21694 width=24) (actual time=0.037..4.262 rows=36880 loops=1)
                                      Buffers: shared read=420 written=108
                                      I/O Timings: shared read=0.764 write=0.306
                                ->  Parallel Seq Scan on review_2020_07 r_247  (cost=0.00..633.90 rows=21590 width=24) (actual time=0.033..4.054 rows=36703 loops=1)
                                      Buffers: shared read=418 written=21
                                      I/O Timings: shared read=0.872 write=0.113
                                ->  Parallel Seq Scan on review_2020_08 r_248  (cost=0.00..629.82 rows=21482 width=24) (actual time=0.027..3.798 rows=36520 loops=1)
                                      Buffers: shared read=415
                                      I/O Timings: shared read=0.910
                                ->  Parallel Seq Scan on review_2019_11 r_239  (cost=0.00..623.53 rows=21253 width=24) (actual time=0.029..3.649 rows=36130 loops=1)
                                      Buffers: shared read=411
                                      I/O Timings: shared read=0.874
                                ->  Parallel Seq Scan on review_2018_03 r_219  (cost=0.00..610.00 rows=20800 width=24) (actual time=0.028..3.648 rows=35360 loops=1)
                                      Buffers: shared read=402
                                      I/O Timings: shared read=0.893
                                ->  Parallel Seq Scan on review_2021_02 r_254  (cost=0.00..605.39 rows=20639 width=24) (actual time=0.027..3.529 rows=35087 loops=1)
                                      Buffers: shared read=399
                                      I/O Timings: shared read=0.834
                                ->  Parallel Seq Scan on review_2019_05 r_233  (cost=0.00..599.36 rows=20436 width=24) (actual time=0.032..3.741 rows=34741 loops=1)
                                      Buffers: shared read=395
                                      I/O Timings: shared read=0.931
                                ->  Parallel Seq Scan on review_2020_05 r_245  (cost=0.00..596.34 rows=20334 width=24) (actual time=0.027..3.520 rows=34567 loops=1)
                                      Buffers: shared read=393
                                      I/O Timings: shared read=0.820
                                ->  Parallel Seq Scan on review_2016_02 r_194  (cost=0.00..594.75 rows=20275 width=24) (actual time=0.040..3.601 rows=34468 loops=1)
                                      Buffers: shared read=392
                                      I/O Timings: shared read=0.865
                                ->  Parallel Seq Scan on review_2018_02 r_218  (cost=0.00..588.74 rows=20074 width=24) (actual time=0.040..3.868 rows=34125 loops=1)
                                      Buffers: shared read=388
                                      I/O Timings: shared read=0.878
                                ->  Parallel Seq Scan on review_2019_10 r_238  (cost=0.00..579.64 rows=19764 width=24) (actual time=0.050..4.441 rows=33599 loops=1)
                                      Buffers: shared read=382
                                      I/O Timings: shared read=0.974
                                ->  Parallel Seq Scan on review_2020_10 r_250  (cost=0.00..579.62 rows=19762 width=24) (actual time=0.040..5.150 rows=33596 loops=1)
                                      Buffers: shared read=382
                                      I/O Timings: shared read=1.002
                                ->  Parallel Seq Scan on review_2020_06 r_246  (cost=0.00..573.37 rows=19537 width=24) (actual time=0.036..5.519 rows=33213 loops=1)
                                      Buffers: shared read=378
                                      I/O Timings: shared read=1.113
                                ->  Parallel Seq Scan on review_2019_04 r_232  (cost=0.00..571.94 rows=19494 width=24) (actual time=0.035..3.344 rows=33140 loops=1)
                                      Buffers: shared read=377
                                      I/O Timings: shared read=0.805
                                ->  Parallel Seq Scan on review_2018_04 r_220  (cost=0.00..571.78 rows=19478 width=24) (actual time=0.050..4.735 rows=33112 loops=1)
                                      Buffers: shared read=377
                                      I/O Timings: shared read=0.874
                                ->  Parallel Seq Scan on review_2022_08 r_272  (cost=0.00..559.58 rows=19058 width=24) (actual time=0.032..3.630 rows=32398 loops=1)
                                      Buffers: shared read=369
                                      I/O Timings: shared read=0.915
                                ->  Parallel Seq Scan on review_2021_05 r_257  (cost=0.00..555.05 rows=18905 width=24) (actual time=0.037..3.050 rows=32139 loops=1)
                                      Buffers: shared read=366
                                      I/O Timings: shared read=0.591
                                ->  Parallel Seq Scan on review_2020_03 r_243  (cost=0.00..552.30 rows=18830 width=24) (actual time=0.031..3.076 rows=32011 loops=1)
                                      Buffers: shared read=364
                                      I/O Timings: shared read=0.573
                                ->  Parallel Seq Scan on review_2017_02 r_206  (cost=0.00..550.83 rows=18783 width=24) (actual time=0.030..3.444 rows=31931 loops=1)
                                      Buffers: shared read=363
                                      I/O Timings: shared read=0.914
                                ->  Parallel Seq Scan on review_2019_09 r_237  (cost=0.00..550.64 rows=18764 width=24) (actual time=0.029..4.298 rows=31899 loops=1)
                                      Buffers: shared read=363
                                      I/O Timings: shared read=0.936
                                ->  Parallel Seq Scan on review_2020_09 r_249  (cost=0.00..549.24 rows=18724 width=24) (actual time=0.036..3.224 rows=31830 loops=1)
                                      Buffers: shared read=362
                                      I/O Timings: shared read=0.833
                                ->  Parallel Seq Scan on review_2021_07 r_259  (cost=0.00..544.52 rows=18552 width=24) (actual time=0.035..4.359 rows=31539 loops=1)
                                      Buffers: shared read=359
                                      I/O Timings: shared read=1.007
                                ->  Parallel Seq Scan on review_2020_11 r_251  (cost=0.00..532.24 rows=18124 width=24) (actual time=0.031..3.288 rows=30811 loops=1)
                                      Buffers: shared read=351
                                      I/O Timings: shared read=0.833
                                ->  Parallel Seq Scan on review_2021_06 r_258  (cost=0.00..523.45 rows=17845 width=24) (actual time=0.032..3.053 rows=30336 loops=1)
                                      Buffers: shared read=345
                                      I/O Timings: shared read=0.729
                                ->  Parallel Seq Scan on review_2017_03 r_207  (cost=0.00..522.05 rows=17805 width=24) (actual time=0.040..3.169 rows=30268 loops=1)
                                      Buffers: shared read=344
                                      I/O Timings: shared read=0.828
                                ->  Parallel Seq Scan on review_2016_03 r_195  (cost=0.00..520.52 rows=17752 width=24) (actual time=0.030..3.169 rows=30179 loops=1)
                                      Buffers: shared read=343
                                      I/O Timings: shared read=0.797
                                ->  Parallel Seq Scan on review_2015_02 r_182  (cost=0.00..517.19 rows=17619 width=24) (actual time=0.027..3.305 rows=29952 loops=1)
                                      Buffers: shared read=341
                                      I/O Timings: shared read=0.914
                                ->  Parallel Seq Scan on review_2018_07 r_223  (cost=0.00..517.10 rows=17610 width=24) (actual time=0.053..3.269 rows=29937 loops=1)
                                      Buffers: shared read=341
                                      I/O Timings: shared read=0.803
                                ->  Parallel Seq Scan on review_2018_11 r_227  (cost=0.00..509.68 rows=17368 width=24) (actual time=0.042..3.131 rows=29525 loops=1)
                                      Buffers: shared read=336
                                      I/O Timings: shared read=0.706
                                ->  Parallel Seq Scan on review_2020_04 r_244  (cost=0.00..504.95 rows=17195 width=24) (actual time=0.043..3.157 rows=29232 loops=1)
                                      Buffers: shared read=333
                                      I/O Timings: shared read=0.663
                                ->  Parallel Seq Scan on review_2022_09 r_273  (cost=0.00..497.28 rows=16928 width=24) (actual time=0.043..3.304 rows=28778 loops=1)
                                      Buffers: shared read=328
                                      I/O Timings: shared read=0.794
                                ->  Parallel Seq Scan on review_2016_08 r_200  (cost=0.00..492.74 rows=16774 width=24) (actual time=0.026..0.981 rows=9505 loops=3)
                                      Buffers: shared read=325
                                      I/O Timings: shared read=0.632
                                ->  Parallel Seq Scan on review_2018_10 r_226  (cost=0.00..485.64 rows=16564 width=24) (actual time=0.023..1.411 rows=14080 loops=2)
                                      Buffers: shared read=320
                                      I/O Timings: shared read=0.528
                                ->  Parallel Seq Scan on review_2018_06 r_222  (cost=0.00..485.17 rows=16517 width=24) (actual time=0.024..2.944 rows=28079 loops=1)
                                      Buffers: shared read=320
                                      I/O Timings: shared read=0.568
                                ->  Parallel Seq Scan on review_2022_07 r_271  (cost=0.00..482.45 rows=16445 width=24) (actual time=0.028..3.126 rows=27956 loops=1)
                                      Buffers: shared read=318
                                      I/O Timings: shared read=0.841
                                ->  Parallel Seq Scan on review_2018_08 r_224  (cost=0.00..482.35 rows=16435 width=24) (actual time=0.017..2.777 rows=27939 loops=1)
                                      Buffers: shared read=318
                                      I/O Timings: shared read=0.460
                                ->  Parallel Seq Scan on review_2015_11 r_191  (cost=0.00..479.25 rows=16325 width=24) (actual time=0.024..2.623 rows=27752 loops=1)
                                      Buffers: shared read=316
                                      I/O Timings: shared read=0.413
                                ->  Parallel Seq Scan on review_2021_08 r_260  (cost=0.00..468.63 rows=15963 width=24) (actual time=0.022..2.954 rows=27137 loops=1)
                                      Buffers: shared read=309
                                      I/O Timings: shared read=0.431
                                ->  Parallel Seq Scan on review_2018_05 r_221  (cost=0.00..468.58 rows=15958 width=24) (actual time=0.026..3.981 rows=27129 loops=1)
                                      Buffers: shared read=309
                                      I/O Timings: shared read=0.481
                                ->  Parallel Seq Scan on review_2016_07 r_199  (cost=0.00..467.32 rows=15932 width=24) (actual time=0.021..2.811 rows=27085 loops=1)
                                      Buffers: shared read=308
                                      I/O Timings: shared read=0.417
                                ->  Parallel Seq Scan on review_2016_11 r_203  (cost=0.00..465.79 rows=15879 width=24) (actual time=0.024..2.531 rows=26995 loops=1)
                                      Buffers: shared read=307
                                      I/O Timings: shared read=0.402
                                ->  Parallel Seq Scan on review_2022_04 r_268  (cost=0.00..455.17 rows=15517 width=24) (actual time=0.024..3.012 rows=26379 loops=1)
                                      Buffers: shared read=300
                                      I/O Timings: shared read=0.457
                                ->  Parallel Seq Scan on review_2022_03 r_267  (cost=0.00..451.81 rows=15381 width=24) (actual time=0.018..3.692 rows=26148 loops=1)
                                      Buffers: shared read=298
                                      I/O Timings: shared read=0.479
                                ->  Parallel Seq Scan on review_2017_04 r_208  (cost=0.00..450.49 rows=15349 width=24) (actual time=0.016..2.442 rows=26093 loops=1)
                                      Buffers: shared read=297
                                      I/O Timings: shared read=0.431
                                ->  Parallel Seq Scan on review_2015_03 r_183  (cost=0.00..448.88 rows=15288 width=24) (actual time=0.023..2.425 rows=25990 loops=1)
                                      Buffers: shared read=296
                                      I/O Timings: shared read=0.445
                                ->  Parallel Seq Scan on review_2016_09 r_201  (cost=0.00..446.07 rows=15207 width=24) (actual time=0.019..2.459 rows=25852 loops=1)
                                      Buffers: shared read=294
                                      I/O Timings: shared read=0.415
                                ->  Parallel Seq Scan on review_2017_11 r_215  (cost=0.00..443.05 rows=15105 width=24) (actual time=0.023..2.381 rows=25678 loops=1)
                                      Buffers: shared read=292
                                      I/O Timings: shared read=0.383
                                ->  Parallel Seq Scan on review_2016_10 r_202  (cost=0.00..441.59 rows=15059 width=24) (actual time=0.018..2.538 rows=25601 loops=1)
                                      Buffers: shared read=291
                                      I/O Timings: shared read=0.424
                                ->  Parallel Seq Scan on review_2016_05 r_197  (cost=0.00..438.39 rows=14939 width=24) (actual time=0.017..2.374 rows=25396 loops=1)
                                      Buffers: shared read=289
                                      I/O Timings: shared read=0.421
                                ->  Parallel Seq Scan on review_2017_08 r_212  (cost=0.00..433.76 rows=14776 width=24) (actual time=0.017..2.420 rows=25120 loops=1)
                                      Buffers: shared read=286
                                      I/O Timings: shared read=0.468
                                ->  Parallel Seq Scan on review_2016_04 r_196  (cost=0.00..432.14 rows=14714 width=24) (actual time=0.019..2.417 rows=25013 loops=1)
                                      Buffers: shared read=285
                                      I/O Timings: shared read=0.407
                                ->  Parallel Seq Scan on review_2016_06 r_198  (cost=0.00..429.48 rows=14648 width=24) (actual time=0.035..2.491 rows=24902 loops=1)
                                      Buffers: shared read=283 written=1
                                      I/O Timings: shared read=0.425 write=0.022
                                ->  Parallel Seq Scan on review_2022_02 r_266  (cost=0.00..429.29 rows=14629 width=24) (actual time=0.020..2.626 rows=24870 loops=1)
                                      Buffers: shared read=283 written=72
                                      I/O Timings: shared read=0.399 write=0.191
                                ->  Parallel Seq Scan on review_2015_10 r_190  (cost=0.00..426.30 rows=14530 width=24) (actual time=0.026..2.491 rows=24701 loops=1)
                                      Buffers: shared read=281 written=61
                                      I/O Timings: shared read=0.385 write=0.143
                                ->  Parallel Seq Scan on review_2017_07 r_211  (cost=0.00..421.42 rows=14342 width=24) (actual time=0.022..3.100 rows=24381 loops=1)
                                      Buffers: shared read=278 written=2
                                      I/O Timings: shared read=0.469 write=0.033
                                ->  Parallel Seq Scan on review_2015_08 r_188  (cost=0.00..415.64 rows=14164 width=24) (actual time=0.026..3.491 rows=24079 loops=1)
                                      Buffers: shared read=274 written=5
                                      I/O Timings: shared read=0.470 write=0.035
                                ->  Parallel Seq Scan on review_2017_10 r_214  (cost=0.00..413.92 rows=14092 width=24) (actual time=0.019..2.565 rows=23957 loops=1)
                                      Buffers: shared read=273 written=7
                                      I/O Timings: shared read=0.401 write=0.032
                                ->  Parallel Seq Scan on review_2017_05 r_209  (cost=0.00..409.71 rows=13971 width=24) (actual time=0.021..2.249 rows=23751 loops=1)
                                      Buffers: shared read=270 written=6
                                      I/O Timings: shared read=0.351 write=0.023
                                ->  Parallel Seq Scan on review_2022_05 r_269  (cost=0.00..409.68 rows=13968 width=24) (actual time=0.025..2.547 rows=23746 loops=1)
                                      Buffers: shared read=270 written=6
                                      I/O Timings: shared read=0.381 write=0.025
                                ->  Parallel Seq Scan on review_2021_09 r_261  (cost=0.00..405.09 rows=13809 width=24) (actual time=0.023..2.603 rows=23476 loops=1)
                                      Buffers: shared read=267 written=22
                                      I/O Timings: shared read=0.359 write=0.060
                                ->  Parallel Seq Scan on review_2018_09 r_225  (cost=0.00..403.56 rows=13756 width=24) (actual time=3.453..6.573 rows=23386 loops=1)
                                      Buffers: shared read=266 written=102
                                      I/O Timings: shared read=0.362 write=0.372
                                ->  Parallel Seq Scan on review_2021_10 r_262  (cost=0.00..403.41 rows=13741 width=24) (actual time=0.018..3.001 rows=23360 loops=1)
                                      Buffers: shared read=266 written=11
                                      I/O Timings: shared read=0.397 write=0.065
                                ->  Parallel Seq Scan on review_2015_07 r_187  (cost=0.00..401.76 rows=13676 width=24) (actual time=0.020..3.359 rows=23249 loops=1)
                                      Buffers: shared read=265 written=1
                                      I/O Timings: shared read=0.436 write=0.010
                                ->  Parallel Seq Scan on review_2021_11 r_263  (cost=0.00..399.10 rows=13610 width=24) (actual time=0.019..3.292 rows=23137 loops=1)
                                      Buffers: shared read=263
                                      I/O Timings: shared read=0.437
                                ->  Parallel Seq Scan on review_2017_09 r_213  (cost=0.00..399.08 rows=13608 width=24) (actual time=0.020..3.383 rows=23134 loops=1)
                                      Buffers: shared read=263 written=1
                                      I/O Timings: shared read=0.441 write=0.020
                                ->  Parallel Seq Scan on review_2017_06 r_210  (cost=0.00..392.67 rows=13367 width=24) (actual time=0.022..3.339 rows=22724 loops=1)
                                      Buffers: shared read=259 written=1
                                      I/O Timings: shared read=0.422 write=0.008
                                ->  Parallel Seq Scan on review_2022_06 r_270  (cost=0.00..389.98 rows=13298 width=24) (actual time=0.020..3.374 rows=22606 loops=1)
                                      Buffers: shared read=257 written=2
                                      I/O Timings: shared read=0.412 write=0.016
                                ->  Parallel Seq Scan on review_2015_09 r_189  (cost=0.00..385.08 rows=13108 width=24) (actual time=0.021..3.142 rows=22284 loops=1)
                                      Buffers: shared read=254
                                      I/O Timings: shared read=0.397
                                ->  Parallel Seq Scan on review_2015_04 r_184  (cost=0.00..382.36 rows=13036 width=24) (actual time=0.015..2.830 rows=22161 loops=1)
                                      Buffers: shared read=252 written=1
                                      I/O Timings: shared read=0.386 write=0.006
                                ->  Parallel Seq Scan on review_2023_04 r_280  (cost=0.00..373.10 rows=12710 width=24) (actual time=0.017..2.060 rows=21607 loops=1)
                                      Buffers: shared read=246 written=2
                                      I/O Timings: shared read=0.342 write=0.012
                                ->  Parallel Seq Scan on review_2015_06 r_186  (cost=0.00..362.37 rows=12337 width=24) (actual time=0.019..2.089 rows=20973 loops=1)
                                      Buffers: shared read=239 written=2
                                      I/O Timings: shared read=0.333 write=0.010
                                ->  Parallel Seq Scan on review_2014_01 r_169  (cost=0.00..356.46 rows=12146 width=24) (actual time=0.017..2.374 rows=20649 loops=1)
                                      Buffers: shared read=235 written=34
                                      I/O Timings: shared read=0.336 write=0.234
                                ->  Parallel Seq Scan on review_2015_05 r_185  (cost=0.00..345.78 rows=11778 width=24) (actual time=0.019..1.966 rows=20023 loops=1)
                                      Buffers: shared read=228
                                      I/O Timings: shared read=0.358
                                ->  Parallel Seq Scan on review_2014_11 r_179  (cost=0.00..342.68 rows=11668 width=24) (actual time=0.024..2.017 rows=19835 loops=1)
                                      Buffers: shared read=226
                                      I/O Timings: shared read=0.353
                                ->  Parallel Seq Scan on review_2014_10 r_178  (cost=0.00..318.25 rows=10825 width=24) (actual time=0.024..2.257 rows=18403 loops=1)
                                      Buffers: shared read=210
                                      I/O Timings: shared read=0.382
                                ->  Parallel Seq Scan on review_2013_12 r_168  (cost=0.00..306.31 rows=10431 width=24) (actual time=0.039..1.821 rows=17732 loops=1)
                                      Buffers: shared read=202
                                      I/O Timings: shared read=0.287
                                ->  Parallel Seq Scan on review_2014_08 r_176  (cost=0.00..295.73 rows=10073 width=24) (actual time=0.021..1.778 rows=17124 loops=1)
                                      Buffers: shared read=195
                                      I/O Timings: shared read=0.270
                                ->  Parallel Seq Scan on review_2014_09 r_177  (cost=0.00..284.99 rows=9699 width=24) (actual time=0.015..1.703 rows=16488 loops=1)
                                      Buffers: shared read=188
                                      I/O Timings: shared read=0.374
                                ->  Parallel Seq Scan on review_2014_07 r_175  (cost=0.00..269.88 rows=9188 width=24) (actual time=0.014..1.476 rows=15619 loops=1)
                                      Buffers: shared read=178
                                      I/O Timings: shared read=0.250
                                ->  Parallel Seq Scan on review_2013_01 r_157  (cost=0.00..226.10 rows=7710 width=24) (actual time=0.014..1.256 rows=13107 loops=1)
                                      Buffers: shared read=149 written=1
                                      I/O Timings: shared read=0.213 write=0.020
                                ->  Parallel Seq Scan on review_2012_12 r_156  (cost=0.00..207.66 rows=7066 width=24) (actual time=0.021..1.153 rows=12012 loops=1)
                                      Buffers: shared read=137
                                      I/O Timings: shared read=0.191
                                ->  Parallel Seq Scan on review_2014_02 r_170  (cost=0.00..191.14 rows=6514 width=24) (actual time=0.024..1.231 rows=11074 loops=1)
                                      Buffers: shared read=126
                                      I/O Timings: shared read=0.204
                                ->  Parallel Seq Scan on review_2014_03 r_171  (cost=0.00..175.92 rows=5992 width=24) (actual time=0.014..1.118 rows=10187 loops=1)
                                      Buffers: shared read=116
                                      I/O Timings: shared read=0.197
                                ->  Parallel Seq Scan on review_2014_06 r_174  (cost=0.00..157.32 rows=5332 width=24) (actual time=0.014..0.889 rows=9065 loops=1)
                                      Buffers: shared read=104
                                      I/O Timings: shared read=0.147
                                ->  Parallel Seq Scan on review_2014_05 r_173  (cost=0.00..155.84 rows=5284 width=24) (actual time=0.015..0.876 rows=8982 loops=1)
                                      Buffers: shared read=103
                                      I/O Timings: shared read=0.152
                                ->  Parallel Seq Scan on review_2014_04 r_172  (cost=0.00..151.75 rows=5175 width=24) (actual time=0.014..0.875 rows=8798 loops=1)
                                      Buffers: shared read=100
                                      I/O Timings: shared read=0.161
                                ->  Parallel Seq Scan on review_2013_11 r_167  (cost=0.00..149.75 rows=5075 width=24) (actual time=0.015..0.819 rows=8628 loops=1)
                                      Buffers: shared read=99
                                      I/O Timings: shared read=0.142
                                ->  Parallel Seq Scan on review_2013_10 r_166  (cost=0.00..125.85 rows=4285 width=24) (actual time=0.021..0.758 rows=7284 loops=1)
                                      Buffers: shared read=83
                                      I/O Timings: shared read=0.144
                                ->  Parallel Seq Scan on review_2013_02 r_158  (cost=0.00..122.79 rows=4179 width=24) (actual time=0.022..0.733 rows=7105 loops=1)
                                      Buffers: shared read=81
                                      I/O Timings: shared read=0.115
                                ->  Parallel Seq Scan on review_2013_08 r_164  (cost=0.00..119.81 rows=4081 width=24) (actual time=0.009..0.689 rows=6937 loops=1)
                                      Buffers: shared read=79
                                      I/O Timings: shared read=0.116
                                ->  Parallel Seq Scan on review_2013_03 r_159  (cost=0.00..110.67 rows=3767 width=24) (actual time=0.012..0.627 rows=6404 loops=1)
                                      Buffers: shared read=73
                                      I/O Timings: shared read=0.116
                                ->  Parallel Seq Scan on review_2013_07 r_163  (cost=0.00..110.34 rows=3734 width=24) (actual time=0.014..0.618 rows=6348 loops=1)
                                      Buffers: shared read=73
                                      I/O Timings: shared read=0.111
                                ->  Parallel Seq Scan on review_2013_09 r_165  (cost=0.00..103.08 rows=3508 width=24) (actual time=0.015..0.612 rows=5963 loops=1)
                                      Buffers: shared read=68 written=1
                                      I/O Timings: shared read=0.118 write=0.023
                                ->  Parallel Seq Scan on review_2013_04 r_160  (cost=0.00..102.78 rows=3478 width=24) (actual time=0.014..0.610 rows=5912 loops=1)
                                      Buffers: shared read=68
                                      I/O Timings: shared read=0.136
                                ->  Parallel Seq Scan on review_2013_05 r_161  (cost=0.00..95.61 rows=3261 width=24) (actual time=0.009..0.571 rows=5544 loops=1)
                                      Buffers: shared read=63
                                      I/O Timings: shared read=0.120
                                ->  Parallel Seq Scan on review_2013_06 r_162  (cost=0.00..92.10 rows=3110 width=24) (actual time=0.015..0.561 rows=5287 loops=1)
                                      Buffers: shared read=61
                                      I/O Timings: shared read=0.114
                                ->  Parallel Seq Scan on review_2012_11 r_155  (cost=0.00..69.63 rows=2363 width=24) (actual time=0.019..0.456 rows=4017 loops=1)
                                      Buffers: shared read=46
                                      I/O Timings: shared read=0.089
                                ->  Parallel Seq Scan on review_2023_05 r_281  (cost=0.00..64.85 rows=2185 width=24) (actual time=0.016..0.516 rows=3714 loops=1)
                                      Buffers: shared read=43
                                      I/O Timings: shared read=0.072
                                ->  Parallel Seq Scan on review_2011_12 r_144  (cost=0.00..55.91 rows=1891 width=24) (actual time=0.012..0.477 rows=3215 loops=1)
                                      Buffers: shared read=37 written=1
                                      I/O Timings: shared read=0.066 write=0.019
                                ->  Parallel Seq Scan on review_2012_01 r_145  (cost=0.00..53.06 rows=1806 width=24) (actual time=0.007..0.322 rows=3071 loops=1)
                                      Buffers: shared read=35
                                      I/O Timings: shared read=0.054
                                ->  Parallel Seq Scan on review_2012_10 r_154  (cost=0.00..43.94 rows=1494 width=24) (actual time=0.010..0.290 rows=2540 loops=1)
                                      Buffers: shared read=29
                                      I/O Timings: shared read=0.051
                                ->  Parallel Seq Scan on review_2012_09 r_153  (cost=0.00..36.34 rows=1234 width=24) (actual time=0.022..0.249 rows=2097 loops=1)
                                      Buffers: shared read=24
                                      I/O Timings: shared read=0.034
                                ->  Parallel Seq Scan on review_2012_08 r_152  (cost=0.00..35.96 rows=1196 width=24) (actual time=0.009..0.497 rows=2033 loops=1)
                                      Buffers: shared read=24
                                      I/O Timings: shared read=0.048
                                ->  Parallel Seq Scan on review_2010_12 r_132  (cost=0.00..34.55 rows=1155 width=24) (actual time=0.006..0.179 rows=1964 loops=1)
                                      Buffers: shared read=23
                                      I/O Timings: shared read=0.030
                                ->  Parallel Seq Scan on review_2011_01 r_133  (cost=0.00..34.52 rows=1152 width=24) (actual time=0.009..0.192 rows=1959 loops=1)
                                      Buffers: shared read=23
                                      I/O Timings: shared read=0.030
                                ->  Parallel Seq Scan on review_2012_07 r_151  (cost=0.00..30.15 rows=1015 width=24) (actual time=0.006..0.158 rows=1726 loops=1)
                                      Buffers: shared read=20
                                      I/O Timings: shared read=0.027
                                ->  Parallel Seq Scan on review_2012_03 r_147  (cost=0.00..27.28 rows=928 width=24) (actual time=0.008..0.146 rows=1578 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.024
                                ->  Parallel Seq Scan on review_2011_11 r_143  (cost=0.00..27.19 rows=919 width=24) (actual time=0.017..0.163 rows=1563 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.025
                                ->  Parallel Seq Scan on review_2012_06 r_150  (cost=0.00..27.12 rows=912 width=24) (actual time=0.022..0.171 rows=1551 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.026
                                ->  Parallel Seq Scan on review_2012_05 r_149  (cost=0.00..27.03 rows=903 width=24) (actual time=0.008..0.148 rows=1535 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.025
                                ->  Parallel Seq Scan on review_2011_09 r_141  (cost=0.00..27.01 rows=901 width=24) (actual time=0.006..0.145 rows=1531 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.024
                                ->  Parallel Seq Scan on review_2012_02 r_146  (cost=0.00..26.98 rows=898 width=24) (actual time=0.011..0.154 rows=1527 loops=1)
                                      Buffers: shared read=18
                                      I/O Timings: shared read=0.024
                                ->  Parallel Seq Scan on review_2012_04 r_148  (cost=0.00..25.67 rows=867 width=24) (actual time=0.009..0.194 rows=1474 loops=1)
                                      Buffers: shared read=17
                                      I/O Timings: shared read=0.026
                                ->  Parallel Seq Scan on review_2023_06 r_282  (cost=0.00..25.62 rows=862 width=24) (actual time=0.019..0.154 rows=1466 loops=1)
                                      Buffers: shared read=17
                                      I/O Timings: shared read=0.025
                                ->  Parallel Seq Scan on review_2011_10 r_142  (cost=0.00..25.57 rows=857 width=24) (actual time=0.006..0.138 rows=1457 loops=1)
                                      Buffers: shared read=17
                                      I/O Timings: shared read=0.023
                                ->  Parallel Seq Scan on review_2011_08 r_140  (cost=0.00..22.39 rows=739 width=24) (actual time=0.007..0.122 rows=1257 loops=1)
                                      Buffers: shared read=15
                                      I/O Timings: shared read=0.021
                                ->  Parallel Seq Scan on review_2011_07 r_139  (cost=0.00..20.74 rows=674 width=24) (actual time=0.007..0.118 rows=1145 loops=1)
                                      Buffers: shared read=14
                                      I/O Timings: shared read=0.021
                                ->  Parallel Seq Scan on review_2023_07 r_283  (cost=0.00..19.22 rows=622 width=24) (actual time=0.008..0.109 rows=1058 loops=1)
                                      Buffers: shared read=13
                                      I/O Timings: shared read=0.020
                                ->  Parallel Seq Scan on review_2011_05 r_137  (cost=0.00..17.98 rows=598 width=24) (actual time=0.008..0.123 rows=1017 loops=1)
                                      Buffers: shared read=12
                                      I/O Timings: shared read=0.022
                                ->  Parallel Seq Scan on review_2011_03 r_135  (cost=0.00..16.68 rows=568 width=24) (actual time=0.012..0.113 rows=966 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.020
                                ->  Parallel Seq Scan on review_2011_02 r_134  (cost=0.00..16.29 rows=529 width=24) (actual time=0.007..0.131 rows=899 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.020
                                ->  Parallel Seq Scan on review_2011_06 r_138  (cost=0.00..16.26 rows=526 width=24) (actual time=0.007..0.106 rows=894 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.020
                                ->  Parallel Seq Scan on review_2011_04 r_136  (cost=0.00..16.22 rows=522 width=24) (actual time=0.006..0.104 rows=887 loops=1)
                                      Buffers: shared read=11
                                      I/O Timings: shared read=0.018
                                ->  Parallel Seq Scan on review_2010_11 r_131  (cost=0.00..15.12 rows=512 width=24) (actual time=0.007..0.099 rows=871 loops=1)
                                      Buffers: shared read=10
                                      I/O Timings: shared read=0.017
                                ->  Parallel Seq Scan on review_2010_01 r_121  (cost=0.00..14.74 rows=474 width=24) (actual time=0.008..0.093 rows=806 loops=1)
                                      Buffers: shared read=10
                                      I/O Timings: shared read=0.016
                                ->  Parallel Seq Scan on review_2023_08 r_284  (cost=0.00..13.52 rows=452 width=24) (actual time=0.008..0.092 rows=768 loops=1)
                                      Buffers: shared read=9
                                      I/O Timings: shared read=0.016
                                ->  Parallel Seq Scan on review_2009_12 r_120  (cost=0.00..13.38 rows=438 width=24) (actual time=0.008..0.094 rows=745 loops=1)
                                      Buffers: shared read=9
                                      I/O Timings: shared read=0.014
                                ->  Parallel Seq Scan on review_2009_01 r_109  (cost=0.00..10.62 rows=362 width=24) (actual time=0.009..0.075 rows=616 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.011
                                ->  Parallel Seq Scan on review_2010_10 r_130  (cost=0.00..10.58 rows=358 width=24) (actual time=0.007..0.077 rows=609 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.012
                                ->  Parallel Seq Scan on review_2010_08 r_128  (cost=0.00..10.53 rows=353 width=24) (actual time=0.010..0.082 rows=600 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.017
                                ->  Parallel Seq Scan on review_2010_09 r_129  (cost=0.00..10.45 rows=345 width=24) (actual time=0.007..0.076 rows=586 loops=1)
                                      Buffers: shared read=7
                                      I/O Timings: shared read=0.012
                                ->  Parallel Seq Scan on review_2010_07 r_127  (cost=0.00..9.08 rows=308 width=24) (actual time=0.007..0.064 rows=524 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.010
                                ->  Parallel Seq Scan on review_2010_02 r_122  (cost=0.00..8.98 rows=298 width=24) (actual time=0.007..0.064 rows=506 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.010
                                ->  Parallel Seq Scan on review_2008_12 r_108  (cost=0.00..8.94 rows=294 width=24) (actual time=0.007..0.064 rows=499 loops=1)
                                      Buffers: shared read=6
                                      I/O Timings: shared read=0.010
                                ->  Parallel Seq Scan on review_2010_05 r_125  (cost=0.00..7.41 rows=241 width=24) (actual time=0.007..0.057 rows=410 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.009
                                ->  Parallel Seq Scan on review_2010_03 r_123  (cost=0.00..7.25 rows=225 width=24) (actual time=0.007..0.052 rows=383 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2010_06 r_126  (cost=0.00..7.20 rows=220 width=24) (actual time=0.007..0.051 rows=374 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2009_11 r_119  (cost=0.00..7.12 rows=212 width=24) (actual time=0.007..0.050 rows=360 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2010_04 r_124  (cost=0.00..7.12 rows=212 width=24) (actual time=0.007..0.049 rows=360 loops=1)
                                      Buffers: shared read=5
                                      I/O Timings: shared read=0.009
                                ->  Parallel Seq Scan on review_2007_12 r_96  (cost=0.00..5.85 rows=185 width=24) (actual time=0.010..0.046 rows=315 loops=1)
                                      Buffers: shared read=4
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2009_10 r_118  (cost=0.00..5.66 rows=166 width=24) (actual time=0.018..0.057 rows=282 loops=1)
                                      Buffers: shared read=4
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2008_11 r_107  (cost=0.00..4.53 rows=153 width=24) (actual time=0.012..0.129 rows=260 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2009_09 r_117  (cost=0.00..4.52 rows=152 width=24) (actual time=0.011..0.060 rows=259 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.007
                                ->  Parallel Seq Scan on review_2008_01 r_97  (cost=0.00..4.50 rows=150 width=24) (actual time=0.011..0.056 rows=255 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.007
                                ->  Parallel Seq Scan on review_2009_02 r_110  (cost=0.00..4.47 rows=147 width=24) (actual time=0.008..0.045 rows=250 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2007_01 r_85  (cost=0.00..4.38 rows=138 width=24) (actual time=0.009..0.042 rows=235 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2009_08 r_116  (cost=0.00..4.36 rows=136 width=24) (actual time=0.008..0.042 rows=232 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2009_06 r_114  (cost=0.00..4.32 rows=132 width=24) (actual time=0.009..0.041 rows=225 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2009_05 r_113  (cost=0.00..4.31 rows=131 width=24) (actual time=0.009..0.041 rows=223 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2009_04 r_112  (cost=0.00..4.24 rows=124 width=24) (actual time=0.008..0.040 rows=211 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2009_07 r_115  (cost=0.00..4.22 rows=122 width=24) (actual time=0.008..0.039 rows=207 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2008_08 r_104  (cost=0.00..4.18 rows=118 width=24) (actual time=0.009..0.038 rows=200 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2008_07 r_103  (cost=0.00..4.08 rows=108 width=24) (actual time=0.008..0.036 rows=183 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2009_03 r_111  (cost=0.00..4.06 rows=106 width=24) (actual time=0.009..0.035 rows=181 loops=1)
                                      Buffers: shared read=3
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2008_10 r_106  (cost=0.00..3.01 rows=101 width=24) (actual time=0.008..0.044 rows=171 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.014
                                ->  Parallel Seq Scan on review_2008_09 r_105  (cost=0.00..2.91 rows=91 width=24) (actual time=0.009..0.030 rows=155 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2006_12 r_84  (cost=0.00..2.82 rows=82 width=24) (actual time=0.009..0.027 rows=140 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2008_03 r_99  (cost=0.00..2.79 rows=79 width=24) (actual time=0.009..0.026 rows=134 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2008_06 r_102  (cost=0.00..2.75 rows=75 width=24) (actual time=0.009..0.026 rows=127 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2007_11 r_95  (cost=0.00..2.70 rows=70 width=24) (actual time=0.009..0.025 rows=119 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2008_05 r_101  (cost=0.00..2.68 rows=68 width=24) (actual time=0.010..0.024 rows=116 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2005_12 r_72  (cost=0.00..2.65 rows=65 width=24) (actual time=0.008..0.023 rows=110 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2005_10 r_70  (cost=0.00..2.61 rows=61 width=24) (actual time=0.012..0.027 rows=103 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.007
                                ->  Parallel Seq Scan on review_2008_04 r_100  (cost=0.00..2.61 rows=61 width=24) (actual time=0.008..0.023 rows=103 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2007_10 r_94  (cost=0.00..2.60 rows=60 width=24) (actual time=0.009..0.024 rows=102 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2008_02 r_98  (cost=0.00..2.59 rows=59 width=24) (actual time=0.010..0.025 rows=100 loops=1)
                                      Buffers: shared read=2
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2004_12 r_60  (cost=0.00..1.48 rows=48 width=24) (actual time=0.010..0.042 rows=82 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2006_11 r_83  (cost=0.00..1.48 rows=48 width=24) (actual time=0.008..0.017 rows=82 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2005_11 r_71  (cost=0.00..1.46 rows=46 width=24) (actual time=0.009..0.017 rows=78 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2005_01 r_61  (cost=0.00..1.43 rows=43 width=24) (actual time=0.011..0.019 rows=73 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2007_08 r_92  (cost=0.00..1.43 rows=43 width=24) (actual time=0.008..0.017 rows=73 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2007_05 r_89  (cost=0.00..1.42 rows=42 width=24) (actual time=0.008..0.016 rows=72 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2007_06 r_90  (cost=0.00..1.42 rows=42 width=24) (actual time=0.008..0.016 rows=72 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2005_08 r_68  (cost=0.00..1.41 rows=41 width=24) (actual time=0.012..0.019 rows=70 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2007_03 r_87  (cost=0.00..1.40 rows=40 width=24) (actual time=0.007..0.015 rows=68 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2006_01 r_73  (cost=0.00..1.39 rows=39 width=24) (actual time=0.008..0.015 rows=66 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2007_02 r_86  (cost=0.00..1.38 rows=38 width=24) (actual time=0.009..0.016 rows=65 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2007_07 r_91  (cost=0.00..1.38 rows=38 width=24) (actual time=0.009..0.016 rows=64 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2005_02 r_62  (cost=0.00..1.35 rows=35 width=24) (actual time=0.011..0.017 rows=59 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2005_03 r_63  (cost=0.00..1.34 rows=34 width=24) (actual time=0.010..0.016 rows=58 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2004_11 r_59  (cost=0.00..1.34 rows=34 width=24) (actual time=0.011..0.017 rows=57 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2006_02 r_74  (cost=0.00..1.33 rows=33 width=24) (actual time=0.008..0.015 rows=56 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2006_03 r_75  (cost=0.00..1.33 rows=33 width=24) (actual time=0.009..0.015 rows=56 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2005_05 r_65  (cost=0.00..1.32 rows=32 width=24) (actual time=0.010..0.016 rows=55 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2005_09 r_69  (cost=0.00..1.32 rows=32 width=24) (actual time=0.007..0.013 rows=54 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2023_09 r_285  (cost=0.00..1.31 rows=31 width=24) (actual time=0.009..0.015 rows=53 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2005_04 r_64  (cost=0.00..1.31 rows=31 width=24) (actual time=0.024..0.031 rows=52 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.017
                                ->  Parallel Seq Scan on review_2007_09 r_93  (cost=0.00..1.31 rows=31 width=24) (actual time=0.008..0.014 rows=52 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2004_10 r_58  (cost=0.00..1.29 rows=29 width=24) (actual time=0.011..0.017 rows=49 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2006_10 r_82  (cost=0.00..1.27 rows=27 width=24) (actual time=0.009..0.014 rows=46 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2007_04 r_88  (cost=0.00..1.24 rows=24 width=24) (actual time=0.009..0.014 rows=41 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2005_07 r_67  (cost=0.00..1.24 rows=24 width=24) (actual time=0.011..0.015 rows=40 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2006_04 r_76  (cost=0.00..1.24 rows=24 width=24) (actual time=0.008..0.012 rows=40 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2003_11 r_47  (cost=0.00..1.22 rows=22 width=24) (actual time=0.012..0.016 rows=38 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.007
                                ->  Parallel Seq Scan on review_2005_06 r_66  (cost=0.00..1.20 rows=20 width=24) (actual time=0.011..0.017 rows=34 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2004_01 r_49  (cost=0.00..1.17 rows=17 width=24) (actual time=0.010..0.014 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2004_09 r_57  (cost=0.00..1.17 rows=17 width=24) (actual time=0.010..0.014 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2006_07 r_79  (cost=0.00..1.17 rows=17 width=24) (actual time=0.008..0.011 rows=29 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2006_08 r_80  (cost=0.00..1.16 rows=16 width=24) (actual time=0.008..0.011 rows=28 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2006_06 r_78  (cost=0.00..1.15 rows=15 width=24) (actual time=0.008..0.011 rows=25 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2003_01 r_37  (cost=0.00..1.13 rows=13 width=24) (actual time=0.007..0.010 rows=22 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2004_02 r_50  (cost=0.00..1.13 rows=13 width=24) (actual time=0.010..0.012 rows=22 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2004_08 r_56  (cost=0.00..1.12 rows=12 width=24) (actual time=0.011..0.013 rows=21 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2006_09 r_81  (cost=0.00..1.12 rows=12 width=24) (actual time=0.008..0.010 rows=21 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2003_10 r_46  (cost=0.00..1.12 rows=12 width=24) (actual time=0.010..0.012 rows=20 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.005
                                ->  Parallel Seq Scan on review_2004_04 r_52  (cost=0.00..1.12 rows=12 width=24) (actual time=0.011..0.013 rows=20 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2002_06 r_30  (cost=0.00..1.11 rows=11 width=24) (actual time=0.007..0.009 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2004_03 r_51  (cost=0.00..1.11 rows=11 width=24) (actual time=0.011..0.013 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2006_05 r_77  (cost=0.00..1.11 rows=11 width=24) (actual time=0.009..0.011 rows=19 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.004
                                ->  Parallel Seq Scan on review_2001_01 r_13  (cost=0.00..1.11 rows=11 width=24) (actual time=0.007..0.009 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_12 r_36  (cost=0.00..1.11 rows=11 width=24) (actual time=0.007..0.009 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_12 r_48  (cost=0.00..1.11 rows=11 width=24) (actual time=0.012..0.015 rows=18 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.008
                                ->  Parallel Seq Scan on review_2000_10 r_10  (cost=0.00..1.09 rows=9 width=24) (actual time=0.007..0.009 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_01 r_25  (cost=0.00..1.09 rows=9 width=24) (actual time=0.007..0.009 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_05 r_41  (cost=0.00..1.09 rows=9 width=24) (actual time=0.007..0.010 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2004_05 r_53  (cost=0.00..1.09 rows=9 width=24) (actual time=0.011..0.013 rows=15 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2001_12 r_24  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.009 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_10 r_34  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.009 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_11 r_35  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.008 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2004_06 r_54  (cost=0.00..1.08 rows=8 width=24) (actual time=0.011..0.013 rows=14 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                                ->  Parallel Seq Scan on review_2001_11 r_23  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.009 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_07 r_43  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.008 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_08 r_44  (cost=0.00..1.08 rows=8 width=24) (actual time=0.007..0.009 rows=13 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2003_02 r_38  (cost=0.00..1.07 rows=7 width=24) (actual time=0.007..0.008 rows=12 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_05 r_29  (cost=0.00..1.06 rows=6 width=24) (actual time=0.008..0.009 rows=11 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2004_07 r_55  (cost=0.00..1.06 rows=6 width=24) (actual time=0.018..0.019 rows=11 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.014
                                ->  Parallel Seq Scan on review_2003_06 r_42  (cost=0.00..1.06 rows=6 width=24) (actual time=0.007..0.008 rows=10 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2003_09 r_45  (cost=0.00..1.06 rows=6 width=24) (actual time=0.007..0.009 rows=10 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2002_02 r_26  (cost=0.00..1.05 rows=5 width=24) (actual time=0.006..0.007 rows=9 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_09 r_33  (cost=0.00..1.05 rows=5 width=24) (actual time=0.007..0.008 rows=9 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_07 r_31  (cost=0.00..1.05 rows=5 width=24) (actual time=0.006..0.007 rows=8 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_03 r_15  (cost=0.00..1.04 rows=4 width=24) (actual time=0.006..0.007 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_04 r_28  (cost=0.00..1.04 rows=4 width=24) (actual time=0.006..0.007 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_03 r_39  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=7 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2000_12 r_12  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2001_04 r_16  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_05 r_17  (cost=0.00..1.04 rows=4 width=24) (actual time=0.006..0.007 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_06 r_18  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_10 r_22  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2002_03 r_27  (cost=0.00..1.04 rows=4 width=24) (actual time=0.007..0.008 rows=6 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2000_09 r_9  (cost=0.00..1.03 rows=3 width=24) (actual time=0.006..0.007 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_02 r_14  (cost=0.00..1.03 rows=3 width=24) (actual time=0.007..0.007 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_08 r_20  (cost=0.00..1.03 rows=3 width=24) (actual time=0.006..0.007 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2003_04 r_40  (cost=0.00..1.03 rows=3 width=24) (actual time=0.007..0.008 rows=5 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2000_08 r_8  (cost=0.00..1.02 rows=2 width=24) (actual time=0.007..0.008 rows=4 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2000_11 r_11  (cost=0.00..1.02 rows=2 width=24) (actual time=0.008..0.008 rows=4 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.002
                                ->  Parallel Seq Scan on review_2001_07 r_19  (cost=0.00..1.01 rows=1 width=24) (actual time=0.008..0.008 rows=2 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2002_08 r_32  (cost=0.00..1.01 rows=1 width=24) (actual time=0.008..0.008 rows=2 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2000_03 r_3  (cost=0.00..1.01 rows=1 width=24) (actual time=0.008..0.008 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2000_05 r_5  (cost=0.00..1.01 rows=1 width=24) (actual time=0.008..0.008 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.003
                                ->  Parallel Seq Scan on review_2000_07 r_7  (cost=0.00..1.01 rows=1 width=24) (actual time=0.044..0.044 rows=1 loops=1)
                                      Buffers: shared read=1
                                      I/O Timings: shared read=0.006
                          ->  Parallel Hash  (cost=20316.42..20316.42 rows=6508 width=11) (actual time=224.912..224.914 rows=5050 loops=3)
                                Buckets: 16384  Batches: 1  Memory Usage: 928kB
                                Buffers: shared hit=3 read=10620 written=155
                                I/O Timings: shared read=15.187 write=1.205
                                ->  Parallel Bitmap Heap Scan on product p  (cost=193.48..20316.42 rows=6508 width=11) (actual time=197.557..208.319 rows=5050 loops=3)
                                      Recheck Cond: (seller_id = 16)
                                      Heap Blocks: exact=10603
                                      Buffers: shared hit=3 read=10620 written=155
                                      I/O Timings: shared read=15.187 write=1.205
                                      ->  Bitmap Index Scan on idx_product_seller  (cost=0.00..189.57 rows=15620 width=0) (actual time=3.028..3.028 rows=15149 loops=1)
                                            Index Cond: (seller_id = 16)
                                            Buffers: shared hit=3 read=15
                                            I/O Timings: shared read=0.047
Planning:
  Buffers: shared hit=4719 read=1
  I/O Timings: shared read=0.008
Planning Time: 13.364 ms
JIT:
  Functions: 1755
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 60.966 ms, Inlining 0.000 ms, Optimization 41.478 ms, Emission 548.402 ms, Total 650.846 ms
Execution Time: 697.461 ms
```

### Q7 полнотекстовый поиск названия (GIN) — фаза before
Buffers: Buffers: shared hit=231 read=777
```
Limit  (cost=1000.00..108223.22 rows=20 width=116) (actual time=36.093..146.912 rows=20 loops=1)
  Buffers: shared hit=231 read=777
  I/O Timings: shared read=1.615
  ->  Gather  (cost=1000.00..118945.54 rows=22 width=116) (actual time=33.431..144.240 rows=20 loops=1)
        Workers Planned: 2
        Workers Launched: 2
        Buffers: shared hit=231 read=777
        I/O Timings: shared read=1.615
        ->  Parallel Seq Scan on product  (cost=0.00..117943.34 rows=9 width=116) (actual time=17.905..125.574 rows=17 loops=3)
              Filter: (to_tsvector('simple'::regconfig, title) @@ '''plush'' & ''dinosaur'''::tsquery)
              Rows Removed by Filter: 10937
              Buffers: shared hit=231 read=777
              I/O Timings: shared read=1.615
Planning:
  Buffers: shared hit=10 read=23 dirtied=1
  I/O Timings: shared read=4.126
Planning Time: 4.925 ms
JIT:
  Functions: 13
  Options: Inlining false, Optimization false, Expressions true, Deforming true
  Timing: Generation 0.755 ms, Inlining 0.000 ms, Optimization 0.760 ms, Emission 10.068 ms, Total 11.582 ms
Execution Time: 147.255 ms
```

### Q7 полнотекстовый поиск названия (GIN) — фаза after
Buffers: Buffers: shared hit=25 read=20
```
Limit  (cost=32.15..108.55 rows=20 width=117) (actual time=1.353..1.408 rows=20 loops=1)
  Buffers: shared hit=25 read=20
  I/O Timings: shared read=0.049
  ->  Bitmap Heap Scan on product  (cost=32.15..1544.87 rows=396 width=117) (actual time=1.351..1.405 rows=20 loops=1)
        Recheck Cond: (to_tsvector('simple'::regconfig, title) @@ '''plush'' & ''dinosaur'''::tsquery)
        Heap Blocks: exact=20
        Buffers: shared hit=25 read=20
        I/O Timings: shared read=0.049
        ->  Bitmap Index Scan on idx_product_title_gin  (cost=0.00..32.05 rows=396 width=0) (actual time=1.216..1.216 rows=902 loops=1)
              Index Cond: (to_tsvector('simple'::regconfig, title) @@ '''plush'' & ''dinosaur'''::tsquery)
              Buffers: shared hit=25
Planning:
  Buffers: shared hit=65 read=4
  I/O Timings: shared read=0.038
Planning Time: 0.511 ms
Execution Time: 1.434 ms
```

### Q1 ТОП-5 по прибыли (CTE+JOIN платежей) — фаза before
Buffers: Buffers: shared hit=153 read=2540
```
Limit  (cost=7849.42..7849.44 rows=5 width=49) (actual time=110.705..110.714 rows=5 loops=1)
  Buffers: shared hit=153 read=2540
  I/O Timings: shared read=16.748
  ->  Sort  (cost=7849.42..7861.92 rows=5000 width=49) (actual time=110.703..110.711 rows=5 loops=1)
        Sort Key: f.net_profit DESC
        Sort Method: top-N heapsort  Memory: 25kB
        Buffers: shared hit=153 read=2540
        I/O Timings: shared read=16.748
        ->  Hash Left Join  (cost=5164.30..7766.38 rows=5000 width=49) (actual time=80.807..108.844 rows=5000 loops=1)
              Hash Cond: (f.seller_id = d.seller_id)
              Buffers: shared hit=150 read=2540
              I/O Timings: shared read=16.748
              ->  Hash Join  (cost=916.65..3505.59 rows=5000 width=25) (actual time=10.018..36.653 rows=5000 loops=1)
                    Hash Cond: (s.seller_id = f.seller_id)
                    Buffers: shared hit=148 read=1240
                    I/O Timings: shared read=7.198
                    ->  Seq Scan on seller s  (cost=0.00..2144.32 rows=105232 width=18) (actual time=0.020..13.438 rows=105232 loops=1)
                          Buffers: shared read=1092
                          I/O Timings: shared read=4.980
                    ->  Hash  (cost=854.15..854.15 rows=5000 width=15) (actual time=9.975..9.978 rows=5000 loops=1)
                          Buckets: 8192  Batches: 1  Memory Usage: 313kB
                          Buffers: shared hit=148 read=148
                          I/O Timings: shared read=2.218
                          ->  Hash Join  (cost=398.02..854.15 rows=5000 width=15) (actual time=5.403..9.094 rows=5000 loops=1)
                                Hash Cond: (f.year = (max(financials.year)))
                                Buffers: shared hit=148 read=148
                                I/O Timings: shared read=2.218
                                ->  Seq Scan on financials f  (cost=0.00..348.00 rows=20000 width=19) (actual time=0.662..2.107 rows=20000 loops=1)
                                      Buffers: shared hit=147 read=1
                                      I/O Timings: shared read=0.654
                                ->  Hash  (cost=398.01..398.01 rows=1 width=4) (actual time=4.723..4.725 rows=1 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                      Buffers: shared hit=1 read=147
                                      I/O Timings: shared read=1.564
                                      ->  Aggregate  (cost=398.00..398.01 rows=1 width=4) (actual time=4.712..4.713 rows=1 loops=1)
                                            Buffers: shared hit=1 read=147
                                            I/O Timings: shared read=1.564
                                            ->  Seq Scan on financials  (cost=0.00..348.00 rows=20000 width=4) (actual time=0.006..3.146 rows=20000 loops=1)
                                                  Buffers: shared hit=1 read=147
                                                  I/O Timings: shared read=1.564
              ->  Hash  (cost=4185.15..4185.15 rows=5000 width=40) (actual time=70.769..70.772 rows=5000 loops=1)
                    Buckets: 8192  Batches: 1  Memory Usage: 298kB
                    Buffers: shared hit=2 read=1300
                    I/O Timings: shared read=9.550
                    ->  Subquery Scan on d  (cost=4072.65..4185.15 rows=5000 width=40) (actual time=67.151..69.740 rows=5000 loops=1)
                          Buffers: shared hit=2 read=1300
                          I/O Timings: shared read=9.550
                          ->  HashAggregate  (cost=4072.65..4135.15 rows=5000 width=40) (actual time=67.149..69.102 rows=5000 loops=1)
                                Group Key: lc.seller_id
                                Batches: 1  Memory Usage: 2001kB
                                Buffers: shared hit=2 read=1300
                                I/O Timings: shared read=9.550
                                ->  Hash Join  (cost=239.59..3334.54 rows=147622 width=18) (actual time=4.687..48.182 rows=144504 loops=1)
                                      Hash Cond: (p.contract_id = lc.contract_id)
                                      Buffers: shared hit=2 read=1300
                                      I/O Timings: shared read=9.550
                                      ->  Seq Scan on payment p  (cost=0.00..2707.22 rows=147622 width=18) (actual time=1.013..18.494 rows=144504 loops=1)
                                            Buffers: shared hit=1 read=1230
                                            I/O Timings: shared read=7.762
                                      ->  Hash  (cost=145.93..145.93 rows=7493 width=16) (actual time=3.531..3.531 rows=7493 loops=1)
                                            Buckets: 8192  Batches: 1  Memory Usage: 416kB
                                            Buffers: shared hit=1 read=70
                                            I/O Timings: shared read=1.788
                                            ->  Seq Scan on loan_contract lc  (cost=0.00..145.93 rows=7493 width=16) (actual time=0.905..2.565 rows=7493 loops=1)
                                                  Buffers: shared hit=1 read=70
                                                  I/O Timings: shared read=1.788
Planning:
  Buffers: shared hit=190 read=52 dirtied=2
  I/O Timings: shared read=13.864
Planning Time: 15.841 ms
Execution Time: 110.839 ms
```

### Q1 ТОП-5 по прибыли (CTE+JOIN платежей) — фаза after
Buffers: Buffers: shared hit=1380 read=1310
```
Limit  (cost=7794.46..7794.47 rows=5 width=49) (actual time=77.509..77.517 rows=5 loops=1)
  Buffers: shared hit=1380 read=1310
  I/O Timings: shared read=1.979
  ->  Sort  (cost=7794.46..7806.96 rows=5000 width=49) (actual time=77.507..77.514 rows=5 loops=1)
        Sort Key: f.net_profit DESC
        Sort Method: top-N heapsort  Memory: 25kB
        Buffers: shared hit=1380 read=1310
        I/O Timings: shared read=1.979
        ->  Hash Left Join  (cost=5109.33..7711.41 rows=5000 width=49) (actual time=58.341..76.354 rows=5000 loops=1)
              Hash Cond: (f.seller_id = d.seller_id)
              Buffers: shared hit=1380 read=1310
              I/O Timings: shared read=1.979
              ->  Hash Join  (cost=916.65..3505.59 rows=5000 width=25) (actual time=6.122..23.275 rows=5000 loops=1)
                    Hash Cond: (s.seller_id = f.seller_id)
                    Buffers: shared hit=148 read=1240
                    I/O Timings: shared read=1.882
                    ->  Seq Scan on seller s  (cost=0.00..2144.32 rows=105232 width=18) (actual time=0.008..7.551 rows=105232 loops=1)
                          Buffers: shared read=1092
                          I/O Timings: shared read=1.684
                    ->  Hash  (cost=854.15..854.15 rows=5000 width=15) (actual time=6.104..6.107 rows=5000 loops=1)
                          Buckets: 8192  Batches: 1  Memory Usage: 313kB
                          Buffers: shared hit=148 read=148
                          I/O Timings: shared read=0.198
                          ->  Hash Join  (cost=398.02..854.15 rows=5000 width=15) (actual time=2.461..5.511 rows=5000 loops=1)
                                Hash Cond: (f.year = (max(financials.year)))
                                Buffers: shared hit=148 read=148
                                I/O Timings: shared read=0.198
                                ->  Seq Scan on financials f  (cost=0.00..348.00 rows=20000 width=19) (actual time=0.004..1.054 rows=20000 loops=1)
                                      Buffers: shared hit=147 read=1
                                      I/O Timings: shared read=0.002
                                ->  Hash  (cost=398.01..398.01 rows=1 width=4) (actual time=2.451..2.452 rows=1 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                      Buffers: shared hit=1 read=147
                                      I/O Timings: shared read=0.196
                                      ->  Aggregate  (cost=398.00..398.01 rows=1 width=4) (actual time=2.447..2.448 rows=1 loops=1)
                                            Buffers: shared hit=1 read=147
                                            I/O Timings: shared read=0.196
                                            ->  Seq Scan on financials  (cost=0.00..348.00 rows=20000 width=4) (actual time=0.001..1.362 rows=20000 loops=1)
                                                  Buffers: shared hit=1 read=147
                                                  I/O Timings: shared read=0.196
              ->  Hash  (cost=4130.19..4130.19 rows=5000 width=40) (actual time=52.207..52.209 rows=5000 loops=1)
                    Buckets: 8192  Batches: 1  Memory Usage: 298kB
                    Buffers: shared hit=1232 read=70
                    I/O Timings: shared read=0.097
                    ->  Subquery Scan on d  (cost=4017.69..4130.19 rows=5000 width=40) (actual time=50.193..51.657 rows=5000 loops=1)
                          Buffers: shared hit=1232 read=70
                          I/O Timings: shared read=0.097
                          ->  HashAggregate  (cost=4017.69..4080.19 rows=5000 width=40) (actual time=50.192..51.272 rows=5000 loops=1)
                                Group Key: lc.seller_id
                                Batches: 1  Memory Usage: 2001kB
                                Buffers: shared hit=1232 read=70
                                I/O Timings: shared read=0.097
                                ->  Hash Join  (cost=239.59..3295.17 rows=144504 width=18) (actual time=1.370..33.391 rows=144504 loops=1)
                                      Hash Cond: (p.contract_id = lc.contract_id)
                                      Buffers: shared hit=1232 read=70
                                      I/O Timings: shared read=0.097
                                      ->  Seq Scan on payment p  (cost=0.00..2676.04 rows=144504 width=18) (actual time=0.005..8.971 rows=144504 loops=1)
                                            Buffers: shared hit=1231
                                      ->  Hash  (cost=145.93..145.93 rows=7493 width=16) (actual time=1.358..1.358 rows=7493 loops=1)
                                            Buckets: 8192  Batches: 1  Memory Usage: 416kB
                                            Buffers: shared hit=1 read=70
                                            I/O Timings: shared read=0.097
                                            ->  Seq Scan on loan_contract lc  (cost=0.00..145.93 rows=7493 width=16) (actual time=0.008..0.624 rows=7493 loops=1)
                                                  Buffers: shared hit=1 read=70
                                                  I/O Timings: shared read=0.097
Planning:
  Buffers: shared hit=128 read=35
  I/O Timings: shared read=0.138
Planning Time: 0.891 ms
Execution Time: 77.601 ms
```

### Q2 залог < 80% (оконные функции) — фаза before
Buffers: Buffers: shared hit=71 read=94
```
Limit  (cost=1909.95..1910.00 rows=19 width=80) (actual time=26.458..26.467 rows=50 loops=1)
  Buffers: shared hit=71 read=94
  I/O Timings: shared read=1.792
  ->  Sort  (cost=1909.95..1910.00 rows=19 width=80) (actual time=26.456..26.461 rows=50 loops=1)
        Sort Key: t.coverage_pct
        Sort Method: top-N heapsort  Memory: 31kB
        Buffers: shared hit=71 read=94
        I/O Timings: shared read=1.792
        ->  Subquery Scan on t  (cost=1233.77..1909.55 rows=19 width=80) (actual time=9.578..26.040 rows=1837 loops=1)
              Filter: ((t.rn = 1) AND (t.pledged_total < (0.8 * t.amount)))
              Rows Removed by Filter: 5656
              Buffers: shared hit=71 read=94
              I/O Timings: shared read=1.792
              ->  WindowAgg  (cost=1233.77..1712.45 rows=11263 width=96) (actual time=9.572..24.327 rows=7493 loops=1)
                    Filter: ((row_number() OVER (?)) <= 1)
                    Rows Removed by Filter: 3770
                    Buffers: shared hit=71 read=94
                    I/O Timings: shared read=1.792
                    ->  WindowAgg  (cost=1233.77..1459.03 rows=11263 width=40) (actual time=9.525..13.610 rows=11263 loops=1)
                          Run Condition: (row_number() OVER (?) <= 1)
                          Buffers: shared hit=71 read=94
                          I/O Timings: shared read=1.792
                          ->  Sort  (cost=1233.77..1261.93 rows=11263 width=32) (actual time=9.516..10.088 rows=11263 loops=1)
                                Sort Key: lc.contract_id, c.collateral_id
                                Sort Method: quicksort  Memory: 1054kB
                                Buffers: shared hit=71 read=94
                                I/O Timings: shared read=1.792
                                ->  Hash Join  (cost=239.59..475.81 rows=11263 width=32) (actual time=2.554..7.228 rows=11263 loops=1)
                                      Hash Cond: (c.contract_id = lc.contract_id)
                                      Buffers: shared hit=71 read=94
                                      I/O Timings: shared read=1.792
                                      ->  Seq Scan on collateral c  (cost=0.00..206.63 rows=11263 width=24) (actual time=0.686..2.662 rows=11263 loops=1)
                                            Buffers: shared read=94
                                            I/O Timings: shared read=1.792
                                      ->  Hash  (cost=145.93..145.93 rows=7493 width=16) (actual time=1.854..1.855 rows=7493 loops=1)
                                            Buckets: 8192  Batches: 1  Memory Usage: 421kB
                                            Buffers: shared hit=71
                                            ->  Seq Scan on loan_contract lc  (cost=0.00..145.93 rows=7493 width=16) (actual time=0.007..0.791 rows=7493 loops=1)
                                                  Buffers: shared hit=71
Planning:
  Buffers: shared hit=72 read=9
  I/O Timings: shared read=3.444
Planning Time: 4.100 ms
Execution Time: 26.649 ms
```

### Q2 залог < 80% (оконные функции) — фаза after
Buffers: Buffers: shared hit=171 read=46
```
Limit  (cost=1851.34..1851.39 rows=19 width=80) (actual time=24.904..24.913 rows=50 loops=1)
  Buffers: shared hit=171 read=46
  I/O Timings: shared read=1.261
  ->  Sort  (cost=1851.34..1851.39 rows=19 width=80) (actual time=24.902..24.907 rows=50 loops=1)
        Sort Key: t.coverage_pct
        Sort Method: top-N heapsort  Memory: 31kB
        Buffers: shared hit=171 read=46
        I/O Timings: shared read=1.261
        ->  Subquery Scan on t  (cost=0.69..1850.94 rows=19 width=80) (actual time=0.064..24.436 rows=1837 loops=1)
              Filter: ((t.rn = 1) AND (t.pledged_total < (0.8 * t.amount)))
              Rows Removed by Filter: 5656
              Buffers: shared hit=171 read=46
              I/O Timings: shared read=1.261
              ->  WindowAgg  (cost=0.69..1653.83 rows=11263 width=96) (actual time=0.059..22.687 rows=7493 loops=1)
                    Filter: ((row_number() OVER (?)) <= 1)
                    Rows Removed by Filter: 3770
                    Buffers: shared hit=171 read=46
                    I/O Timings: shared read=1.261
                    ->  WindowAgg  (cost=0.69..1400.41 rows=11263 width=40) (actual time=0.040..11.381 rows=11263 loops=1)
                          Run Condition: (row_number() OVER (?) <= 1)
                          Buffers: shared hit=171 read=46
                          I/O Timings: shared read=1.261
                          ->  Incremental Sort  (cost=0.69..1203.31 rows=11263 width=32) (actual time=0.037..7.775 rows=11263 loops=1)
                                Sort Key: lc.contract_id, c.collateral_id
                                Presorted Key: lc.contract_id
                                Full-sort Groups: 349  Sort Method: quicksort  Average Memory: 26kB  Peak Memory: 26kB
                                Buffers: shared hit=171 read=46
                                I/O Timings: shared read=1.261
                                ->  Merge Join  (cost=0.57..828.43 rows=11263 width=32) (actual time=0.014..5.441 rows=11263 loops=1)
                                      Merge Cond: (lc.contract_id = c.contract_id)
                                      Buffers: shared hit=171 read=46
                                      I/O Timings: shared read=1.261
                                      ->  Index Scan using loan_contract_pkey on loan_contract lc  (cost=0.28..278.68 rows=7493 width=16) (actual time=0.006..2.016 rows=7493 loops=1)
                                            Buffers: shared hit=74 read=19
                                            I/O Timings: shared read=1.205
                                      ->  Index Scan using idx_collateral_contract on collateral c  (cost=0.29..390.23 rows=11263 width=24) (actual time=0.006..1.285 rows=11263 loops=1)
                                            Buffers: shared hit=97 read=27
                                            I/O Timings: shared read=0.056
Planning:
  Buffers: shared hit=85 read=7
  I/O Timings: shared read=0.020
Planning Time: 0.477 ms
Execution Time: 25.004 ms
```
