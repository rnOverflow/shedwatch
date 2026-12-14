# Shedwatch results

- The service, its capacity and its delays are simulated, and play-first and levels favour play by rule.
- Seeds: 1, 2, 3. Runs done: 45 of 45.
- Each run: 10 s normal, 30 s stress, 10 s recovery.
- All figures are for the stress phase only, counted by when each request arrived.
- Each figure is the median (min-max) of the valid runs; "-" means there is none.
- Play p99 covers successful play requests only.
- A run is invalid if generator lag p99 is over 50 ms, nothing was sent, or a task raised. Invalid runs give no figures.
- Worst max lag is the largest dispatch lag in any run of that row, invalid ones included.

## spike

| strategy | play success % | browse success % | prefetch success % | telemetry success % | ok/s | play p99 ms | invalid runs | worst max lag ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 2.0 (1.7-2.6) | 2.1 (2.0-2.5) | 2.2 (2.2-2.2) | 1.7 (1.5-3.9) | 21 (21-22) | 988 (984-991) | 0 of 3 | 26 |
| limit | 38.7 (36.9-39.3) | 38.8 (36.0-39.4) | 38.2 (37.6-38.4) | 38.2 (36.2-40.4) | 370 (370-372) | 76 (75-76) | 0 of 3 | 10 |
| play-first | 96.9 (96.9-97.6) | 28.1 (27.5-29.9) | 27.8 (27.8-28.2) | 28.1 (27.4-28.4) | 306 (305-306) | 75 (74-75) | 0 of 3 | 10 |
| levels | 100.0 (100.0-100.0) | 97.9 (97.0-98.3) | 20.4 (20.4-20.8) | 3.1 (3.0-4.1) | 272 (271-272) | 75 (75-75) | 0 of 3 | 10 |
| levels (too hard) | 4.5 (4.1-4.6) | 3.5 (3.4-3.6) | 3.8 (3.7-3.8) | 3.8 (3.2-4.2) | 37 (37-37) | 77 (77-78) | 0 of 3 | 22 |

## slow-prefetch

| strategy | play success % | browse success % | prefetch success % | telemetry success % | ok/s | play p99 ms | invalid runs | worst max lag ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 1.7 (1.2-1.9) | 2.0 (1.5-2.2) | 0.9 (0.9-0.9) | 1.5 (1.4-2.5) | 3 (3-3) | 766 (736-864) | 0 of 3 | 20 |
| limit | 31.5 (31.1-33.5) | 31.4 (30.4-33.9) | 30.8 (30.7-32.0) | 33.3 (29.7-35.1) | 63 (62-66) | 75 (75-76) | 0 of 3 | 45 |
| play-first | 96.7 (96.0-96.9) | 23.1 (21.9-24.4) | 23.2 (22.8-23.3) | 24.3 (22.2-26.0) | 83 (80-84) | 75 (75-75) | 0 of 3 | 27 |
| levels | 99.0 (99.0-99.5) | 76.1 (75.3-79.6) | 18.9 (18.5-19.4) | 3.0 (1.7-4.4) | 102 (99-103) | 75 (75-76) | 0 of 3 | 47 |
| levels (too hard) | 1.4 (1.2-2.1) | 1.4 (0.9-1.6) | 1.4 (1.4-1.6) | 1.5 (1.4-2.0) | 3 (3-4) | 74 (70-76) | 0 of 3 | 24 |

## slow-backend

| strategy | play success % | browse success % | prefetch success % | telemetry success % | ok/s | play p99 ms | invalid runs | worst max lag ms |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| none | 2.8 (2.0-3.1) | 2.6 (2.3-2.7) | 2.8 (2.3-3.0) | 3.0 (2.1-3.7) | 5 (5-6) | 981 (978-991) | 0 of 3 | 20 |
| limit | 47.9 (47.2-48.8) | 48.7 (46.8-49.0) | 46.7 (46.4-47.0) | 46.5 (46.0-49.2) | 95 (94-96) | 283 (282-284) | 0 of 3 | 22 |
| play-first | 93.4 (93.2-93.6) | 20.6 (20.1-21.9) | 20.0 (19.5-20.5) | 18.7 (18.4-20.1) | 76 (75-76) | 283 (282-283) | 0 of 3 | 12 |
| levels | 96.2 (96.1-96.2) | 54.9 (53.4-56.1) | 8.1 (7.4-8.4) | 1.2 (0.5-1.6) | 80 (79-81) | 283 (283-283) | 0 of 3 | 30 |
| levels (too hard) | 1.7 (1.1-1.8) | 1.5 (1.3-1.7) | 0.9 (0.9-1.3) | 1.1 (1.1-1.3) | 2 (2-3) | 281 (280-282) | 0 of 3 | 17 |
