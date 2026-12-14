# Shedwatch

Overload a service on purpose, then compare four ways of deciding what to drop.

This is a small simulation: one Python process, a service with 20 worker slots, seeded traffic, a live
dashboard and a measured comparison. All results below come from the simulation.

## Problem statement

> When a service is overloaded and treats every request the same, the requests people are waiting on
> fail along with background work. Can a service drop the right work first, and keep doing so under
> a traffic spike or a slow backend?

This wording is this project's own framing of the problem below.

## Where it comes from

Netflix Technology Blog,
[Enhancing Netflix Reliability with Service-Level Prioritized Load Shedding](https://netflixtechblog.com/enhancing-netflix-reliability-with-service-level-prioritized-load-shedding-e735e6ce8f7d),
25 June 2024, by Anirudh Mendiratta, Kevin Wang, Joey Lynch, Javier Fernandez-Ivern and
Benjamin Fedorka.

On the problem in their playback service, the post says its old limiter
"would reduce the availability of both user-initiated and prefetch requests equally".

## What Netflix did, in brief

- **Two request types.** Pressing play is user-initiated. Loading ahead while someone browses is
  prefetch, and losing it only makes playback slightly slower to start.
- **Priority inside one service.** User-initiated requests are guaranteed capacity and prefetch gets
  what is left over.
- **What happened.** After an outage, prefetch traffic from Android devices spiked 12×. They report
  prefetch availability falling as low as 20% while user-initiated stayed above 99.4%.
- **Going further.** A library with four priority levels, shedding on CPU use or on latency, and two
  ways it can go wrong: no shedding at all, and shedding so hard that throughput collapses.

These figures are Netflix's, from their systems. They are not results of this project.

## Run it

Needs [uv](https://docs.astral.sh/uv/). No API key, no database.

| Command | What it does |
|---|---|
| `make up` | Live dashboard on http://127.0.0.1:8002 |
| `make test` | Test suite |
| `make report` | The full measurement, about 40 minutes. **Overwrites `results.md` and `results.json`** after every run, so stopping it early leaves partial files |

In a demo, switching from `none` + spike back to normal keeps a large backlog, and the chart stays
near 0% for minutes. Press **Reset**.

## What is simulated

- A request holds one of **20 slots** while it waits on a simulated backend: 30 to 70 ms, seeded.
- Each request has a **1 s deadline**. A late one counts as failed, but the service does not know, so
  it still does the work.
- Traffic is **open loop**: arrivals follow a seeded schedule however slow the service is. At normal
  load that is 200 requests/s:

| Type | Meaning | Priority level | Requests/s |
|---|---|---|---|
| play | user pressed play | CRITICAL | 50 |
| browse | page a user is looking at | DEGRADED | 50 |
| prefetch | loading ahead | BEST_EFFORT | 70 |
| telemetry | background logs | BULK | 30 |

### Four strategies

Only `none` queues. The other three run a request at once or reject it, and each of those three
rejects when all 20 slots are busy.

| Strategy | Rule |
|---|---|
| `none` | One first-in, first-out queue with no bound |
| `limit` | Reject when all 20 slots are busy, whatever the type |
| `play-first` | As `limit`, but other types must leave slots free for play: as many as play held at its busiest in the last second, less those it holds now |
| `levels` | Each type has a utilisation threshold: telemetry 60%, prefetch 70%, browse 85%. Play is rejected only when full |

For `levels`, utilisation is the larger of two shares: slots in use, and requests completed in the last
second that took over 200 ms. It is a simplified stand-in for the post's CPU and latency signals.

A switch, **shed too hard** (`levels (too hard)` below), sets every threshold, play's included, to 10%.

In these runs `levels` in effect sheds on slot use; the latency share decided outcomes only in
`levels (too hard)`. That share also measures how slow the backend is, not how overloaded the service
is.

### Three stress scenarios

| Scenario | What changes |
|---|---|
| spike | Prefetch arrivals 12x (840/s), the size of the spike in the post |
| slow prefetch | The prefetch backend takes 0.8 s. The post's test used 2 s, which exceeds our 1 s deadline and would fail every prefetch under every strategy |
| slow backend | Every backend call takes 4x as long |

The dashboard also has a `normal` scenario. It draws success rate per type over the last 60 s, with
successful requests/s, rejected/s and play p99.

## Results

Every strategy in every stress scenario, seeds 1, 2 and 3; each run is 10 s normal, 30 s stress, 10 s
recovery. All 45 runs were valid (the load generator kept to its schedule). Figures are the **median of
3 runs** for requests that arrived **during the stress phase**. Recovery is not reported.

Success % is the share of requests that finished within the deadline. `ok/s` is successful requests
per second, all types together. Play p99 covers successful play requests only.
Ranges and generator lag are in [results.md](results.md); every run is in [results.json](results.json).

### Spike

| strategy | play % | browse % | prefetch % | telemetry % | ok/s | play p99 ms |
|---|--:|--:|--:|--:|--:|--:|
| none | 2.0 | 2.1 | 2.2 | 1.7 | 21 | 988 |
| limit | 38.7 | 38.8 | 38.2 | 38.2 | 370 | 76 |
| play-first | 96.9 | 28.1 | 27.8 | 28.1 | 306 | 75 |
| levels | 100.0 | 97.9 | 20.4 | 3.1 | 272 | 75 |
| levels (too hard) | 4.5 | 3.5 | 3.8 | 3.8 | 37 | 77 |

### Slow prefetch

| strategy | play % | browse % | prefetch % | telemetry % | ok/s | play p99 ms |
|---|--:|--:|--:|--:|--:|--:|
| none | 1.7 | 2.0 | 0.9 | 1.5 | 3 | 766 |
| limit | 31.5 | 31.4 | 30.8 | 33.3 | 63 | 75 |
| play-first | 96.7 | 23.1 | 23.2 | 24.3 | 83 | 75 |
| levels | 99.0 | 76.1 | 18.9 | 3.0 | 102 | 75 |
| levels (too hard) | 1.4 | 1.4 | 1.4 | 1.5 | 3 | 74 |

### Slow backend

| strategy | play % | browse % | prefetch % | telemetry % | ok/s | play p99 ms |
|---|--:|--:|--:|--:|--:|--:|
| none | 2.8 | 2.6 | 2.8 | 3.0 | 5 | 981 |
| limit | 47.9 | 48.7 | 46.7 | 46.5 | 95 | 283 |
| play-first | 93.4 | 20.6 | 20.0 | 18.7 | 76 | 283 |
| levels | 96.2 | 54.9 | 8.1 | 1.2 | 80 | 283 |
| levels (too hard) | 1.7 | 1.5 | 0.9 | 1.1 | 2 | 281 |

## Reading the numbers

**What they show**

- Without protection, every type fails together: each is at 3% or lower in all three scenarios. The queue
  grows, and the service spends its slots on requests that are already late.
- A plain limit keeps the service working but treats every type alike, so play gets 31.5% to 47.9%.
- `play-first` and `levels` keep play at 93.4% or higher.

**Who pays for protecting play**

| Compared with `limit` | Gains | Loses |
|---|---|---|
| `play-first`, spike | play 38.7 → 96.9% | browse 38.8 → 28.1%, prefetch 38.2 → 27.8%, telemetry 38.2 → 28.1% |
| `levels`, spike | play 38.7 → 100.0%, browse 38.8 → 97.9% | prefetch 38.2 → 20.4%, telemetry 38.2 → 3.1% |
| `play-first`, slow backend | play 47.9 → 93.4% | browse 48.7 → 20.6%, prefetch 46.7 → 20.0%, telemetry 46.5 → 18.7% |
| `levels`, slow backend | play 47.9 → 96.2%, browse 48.7 → 54.9% | prefetch 46.7 → 8.1%, telemetry 46.5 → 1.2% |

**Protecting play can also cost total work.**

| ok/s | `limit` | `play-first` | `levels` |
|---|--:|--:|--:|
| spike | 370 | 306 | 272 |
| slow backend | 95 | 76 | 80 |
| slow prefetch | 63 | 83 | 102 |

In the spike and the slow backend, the plain limit completes the most requests. The other two keep
slots back or reject low priority early, so some slots can sit idle while requests are turned away.
Slow prefetch reverses the order: each prefetch admitted holds a slot for 0.8 s, so turning more of
them away leaves room for many short requests.

**What follows from the rules, so is not a discovery**

- `play-first` and `levels` favour play because that is their rule. The measurement is of what it costs
  and how it holds up in each scenario.
- `levels (too hard)` collapses (2 to 37 ok/s) by construction. In the spike, the cause is slot use:
  10% of 20 slots is 2 slots. In the slow backend and slow prefetch, the latency share passes 10%
  whatever the load, because the backend itself takes over 200 ms for some calls. While it is at 10%
  or more, every request is rejected, play included, even with all slots free. It **imitates** the
  post's second failure mode, throughput falling because too much is rejected. It did not find it.
- `none` collapses because late requests still use slots, which is how the simulation is built.
- Play p99 is near 75 ms (283 ms with the slow backend) for every strategy that does not queue: it is
  close to the backend delay by construction. Under `none` it counts only the few requests that beat
  the deadline, so it says little there.

## Limits

- **One process, simulated capacity and delays.** Real services contend for CPU, memory and network in
  ways this does not. There are no real servers, network or autoscaling.
- **Fixed limit.** 20 slots and fixed thresholds, with no adaptive limit. This is not Netflix's library.
- **No client retries**, so the extra load they add under overload is missing.
- **Three seeds, one machine.** Arrivals and delays are seeded, but timing is not, so a rerun will not
  give identical figures.
- **Validity is judged on the whole run.** A run is rejected if generator lag p99 exceeds 50 ms, so a
  brief stall affecting under 1% of requests still passes. In these runs the largest single lag was
  47 ms.
- **The live dashboard is looser than the report.** It applies the lag rule to the 60 s on the chart.
  Just after a full minute of spike traffic, a generator stall under about 3 s can still be shown as
  valid, and could look like service failures. The tables above do not come from the dashboard.

## Netflix's results and this project

The figures under "What Netflix did" are theirs, measured on their systems. The tables here are from a
toy model with its own settings. They do not confirm or reproduce Netflix's figures, even where a
number looks similar.

`play-first` is this project's approximation, not Netflix's limiter. Netflix's partitioned concurrency
limiter guarantees user-initiated requests their share of a soft limit. Here the 20 slots are hard
capacity, and the reservation for play is guessed from the play admitted over the last second. Do not
compare its 93% to 97% play success with Netflix's "above 99.4%".

| Part | Origin |
|---|---|
| The problem, the idea of prioritised limiting, the four priority levels, the two failure modes | Netflix's post |
| The `play-first` and `levels` rules as coded here, the simulation, the side-by-side comparison, the dashboard | This project |

This is an independent learning project. It is not affiliated with Netflix and does not use or
measure their systems.

## References

1. [Enhancing Netflix Reliability with Service-Level Prioritized Load Shedding](https://netflixtechblog.com/enhancing-netflix-reliability-with-service-level-prioritized-load-shedding-e735e6ce8f7d) (2024), the source above
2. [Keeping Netflix Reliable Using Prioritized Load Shedding](https://netflixtechblog.com/keeping-netflix-reliable-using-prioritized-load-shedding-6cc827b02f94) (2020), the earlier gateway-level version
3. [Netflix/concurrency-limits](https://github.com/Netflix/concurrency-limits), the open source limiter library the post builds on
