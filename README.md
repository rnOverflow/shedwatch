# Shedwatch

Overload a service on purpose, then compare four ways of deciding what to drop.

**Status: design stage. There is no code or result yet.**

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

## Plan

Python, with a live dashboard. A simulated service with limited capacity, hit by a traffic spike and
by a slow backend, comparing:

1. No protection
2. A plain concurrency limit
3. A limit that gives play priority over prefetch
4. Four priority levels

| Part | Origin |
|---|---|
| The problem, prioritised limiting, the four priority levels, the two failure modes | Netflix's post |
| The simulation, the side-by-side comparison, the dashboard | This project |

This is an independent learning project. It is not affiliated with Netflix and does not use or
measure their systems.

## References

1. [Enhancing Netflix Reliability with Service-Level Prioritized Load Shedding](https://netflixtechblog.com/enhancing-netflix-reliability-with-service-level-prioritized-load-shedding-e735e6ce8f7d) (2024), the source above
2. [Keeping Netflix Reliable Using Prioritized Load Shedding](https://netflixtechblog.com/keeping-netflix-reliable-using-prioritized-load-shedding-6cc827b02f94) (2020), the earlier gateway-level version
3. [Netflix/concurrency-limits](https://github.com/Netflix/concurrency-limits), the open source limiter library the post builds on
