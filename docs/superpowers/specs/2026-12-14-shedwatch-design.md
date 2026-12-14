# Shedwatch: overload a service and see what it drops

## Intent
A week-sized portfolio project built on Netflix's "Enhancing Netflix Reliability with Service-Level
Prioritized Load Shedding" (25 June 2024). A simulated streaming service is overloaded on purpose and
four ways of deciding what to drop are compared live. Purpose (assumed, as before): portfolio and
video demo.

## Goals
- Show all request types failing together without protection, and "play" holding with it.
- Measure the four strategies under the same seeded traffic.
- Runs on the laptop with one command, no API key.

## Non-goals
- No real servers, autoscaling, client retries or network.
- Not Netflix's library, and no adaptive limit: the limit is fixed.

## Anti-goals
- Settings tuned on the results. Limits and thresholds are fixed before the first measured run.
- A load generator that slows down when the service does (that hides the overload).
- A result presented as Netflix's, or one that is true only by construction and not said to be.

## Approaches
- A. Two request types, with and without priority: quickest, short story.
- B. Four strategies compared: fits a week, shows why each step matters. **Chosen.**
- C. A server fleet with autoscaling and retries: most realistic, too heavy.

## How it works
Python 3.12 with `uv`, asyncio, FastAPI, one HTML page. No database.

**Service.** 20 worker slots (my call). A request holds a slot while it waits on a simulated backend
(seeded delay, about 50 ms). Each request has a 1 s deadline. A request that misses it counts as
failed, and the service does not know, so it still does the work.

**Traffic.** Open loop: arrivals follow a seeded schedule whatever the service is doing. If the
generator falls behind its schedule the run is marked invalid.

| Type | Meaning | Priority level | Share at normal load |
|---|---|---|---|
| play | user pressed play | CRITICAL | 25% |
| browse | page a user is looking at | DEGRADED | 25% |
| prefetch | loading ahead | BEST_EFFORT | 35% |
| telemetry | background logs | BULK | 15% |

Normal load is about 50% of capacity.

### Strategies
| Strategy | Rule |
|---|---|
| none | one first-in, first-out queue with no bound |
| limit | at most 20 requests in service; reject the rest, whatever their type |
| play-first | play is admitted if any slot is free; other types only if a slot is free beyond those reserved for play |
| levels | each level is shed from its own utilisation: BULK 60%, BEST_EFFORT 70%, DEGRADED 85%, CRITICAL only when full |

Utilisation for `levels` is the larger of slots in use and the share of recent requests over a
200 ms latency target (the post's CPU and latency measures, simplified).

Without a reservation, prefetch would fill every slot before play arrived, so `play-first` reserves
as many slots as play used at its busiest in the last second. No strategy queues except `none`.

### Scenarios
| Scenario | What changes | Why |
|---|---|---|
| spike | prefetch arrivals 12x | the incident in the post |
| slow prefetch | prefetch backend takes 0.8 s | the post's injection test; it used 2 s, but that exceeds our 1 s deadline and would fail prefetch under every strategy |
| slow backend | every backend call takes 4x | lost capacity |

A switch, "shed too hard", starts `levels` shedding at 10%, to show the post's second failure mode:
throughput falling because too much is rejected.

## Dashboard
    strategy: [none] [limit] [play-first] [levels]   [ ] shed too hard
    scenario: [normal] [spike] [slow prefetch] [slow backend]   [Reset]
    large chart: success rate per type, last 60 s, play drawn boldest
    tiles: successful requests/s, rejected/s, play p99 latency

## Report
`make report`: every strategy in every scenario, 3 seeds, each run 10 s normal, 30 s stress, 10 s
recovery. During stress it gives success rate per type, successful requests/s and play p99, with the
lowest and highest of the 3 runs. About 30 minutes.

## Measurement conditions
Results depend on timing. Other heavy containers (the `darkstore` stack) should be stopped while
measuring. The report records generator lag and refuses to print figures from invalid runs.

## Errors
If the generator or service task dies, the dashboard says so and shows no figures.

## Testing
- Each strategy's admission rule tested with a fake clock: who is admitted at a given state.
- A missed deadline counts as failed and still uses its slot until done.
- The generator sends at the scheduled rate while the service is stuck.
- Short end-to-end run per scenario: figures present, run valid.

## Left to the builder
File layout, styling, delay distribution, window lengths.

## Limits to state in the README
One process with simulated capacity and delays. Real services contend for CPU, memory and network in
ways this does not. `play-first` winning for play is expected from its rule; the point of the
measurements is what it costs the others and how it behaves in each scenario.
