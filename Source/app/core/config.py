import os

from dotenv import load_dotenv

load_dotenv()


class Settings:
    database_url: str | None = os.getenv("DATABASE_URL")
    app_name: str = os.getenv("APP_NAME", "Baibaotiengviet API")


settings = Settings()
