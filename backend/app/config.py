from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    erpnext_base_url: str = "http://localhost:8081"
    erpnext_api_key: str = ""
    erpnext_api_secret: str = ""
    database_url: str = (
        "postgresql+psycopg://ai_employee:ai_employee_pass@localhost:5433/ai_employee"
    )


settings = Settings()