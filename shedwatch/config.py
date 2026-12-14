"""Fixed settings. Limits and thresholds do not change after the first measured run."""

SLOTS = 20
DEADLINE = 1.0  # seconds from scheduled arrival
KINDS = ("play", "browse", "prefetch", "telemetry")  # priority order
RATES = {"play": 50.0, "browse": 50.0, "prefetch": 70.0, "telemetry": 30.0}  # normal arrivals/s
STRATEGIES = ("none", "limit", "play-first", "levels")
SCENARIOS = ("normal", "spike", "slow-prefetch", "slow-backend")
SLOW = 0.2  # latency target in seconds
