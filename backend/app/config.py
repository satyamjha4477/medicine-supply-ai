"""Every business rule number in one place."""

FORECAST_WINDOW_DAYS = 28    # recent history window for demand and volatility
FORECAST_ALPHA = 0.25        # level smoothing for damped Holt-linear forecast
FORECAST_BETA = 0.10         # trend smoothing for damped Holt-linear forecast
FORECAST_DAMPING = 0.85      # dampens trend so short spikes do not overshoot
TARGET_COVER_DAYS = 14       # below this, a facility needs attention
DONOR_KEEP_DAYS = 21         # a donor always keeps this much on-hand reserve
MAX_DISTANCE_KM = 40         # longest allowed transfer
TRANSPORT_KM_PER_DAY = 40    # simulated transport speed
REVIEW_PERIOD_DAYS = 14      # a purchase should last until the next review
SAFETY_STOCK_DAYS = 7        # baseline buffer when demand variance is zero
MIN_SAFETY_STOCK_DAYS = 3    # floor for variance-based safety stock
MAX_SAFETY_STOCK_DAYS = 14   # cap for variance-based safety stock
SAFETY_Z_SCORE = 1.65        # ~95% service level multiplier for demand volatility
EXPIRY_ALERT_DAYS = 30       # list batches expiring within this many days
RISING_DEMAND_PERCENT = 15   # trend that counts as a demand rise
REJECTION_COOLDOWN_DAYS = 7  # days before a rejected route may be re-proposed