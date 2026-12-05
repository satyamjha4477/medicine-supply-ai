"""Every business rule number in one place."""

FORECAST_WINDOW_DAYS = 28   # recent history used for the demand forecast
TARGET_COVER_DAYS = 14      # below this, a facility needs attention
DONOR_KEEP_DAYS = 21        # a donor always keeps this much for itself
MAX_DISTANCE_KM = 40        # longest allowed transfer
TRANSPORT_KM_PER_DAY = 40   # simulated transport speed
REVIEW_PERIOD_DAYS = 14     # a purchase should last until the next review
SAFETY_STOCK_DAYS = 7       # buffer for late deliveries or demand spikes
EXPIRY_ALERT_DAYS = 30      # list batches expiring within this many days
RISING_DEMAND_PERCENT = 15  # trend that counts as a demand rise
