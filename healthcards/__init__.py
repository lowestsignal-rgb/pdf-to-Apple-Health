"""Lab health cards: MyChart PDF -> SMART Health Card (.smart-health-card).

A modular web app + CLI. Upload a MyChart lab PDF, get its values out
(embedded text first, a vision model only for scanned/photo pages), review
and correct them by hand, then sign SMART Health Cards with your own
issuer key and download the .smart-health-card files for Apple Health.

Nothing is signed until a human reviews the extracted values.
"""

__version__ = "0.1.0"
