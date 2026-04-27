import os

BOT_TOKEN = os.environ.get("BOT_TOKEN", "")

REMINDER_HOUR = 9
REMINDER_MINUTE = 0

DB_PATH = "ebbinghaus.db"

INTERVALS = [20, 60, 480, 1440, 4320, 10080, 20160, 129600]
