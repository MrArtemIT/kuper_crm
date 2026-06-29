from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Kuper CRM (base_url общий, креды теперь per-account в accounts.csv)
    kuper_base_url: str = "https://crm-gw.sbermarket.ru"

    # UTM-метки по умолчанию (utm_source переопределяется per-account = kuper_username)
    utm_medium: str = "cpa"
    utm_campaign: str = ""
    utm_term: str = ""
    utm_content: str = ""

    # Пути
    accounts_csv: str = "accounts.csv"
    db_path: str = "data/sent.db"
    cities_path: str = "cities.txt"

    # Интервал опроса hh.ru (секунды)
    poll_interval_seconds: int = 300


settings = Settings()
