from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    erpnext_base_url: str = "http://localhost:8081"
    erpnext_api_key: str = ""
    erpnext_api_secret: str = ""
    database_url: str = "postgresql+psycopg://ai_employee:ai_employee_pass@localhost:5433/ai_employee"

    telegram_bot_token: str = ""
    telegram_webhook_secret: str = ""

    whatsapp_token: str = ""
    whatsapp_phone_number_id: str = ""
    whatsapp_verify_token: str = ""

    zoho_client_id: str = ""
    zoho_client_secret: str = ""
    zoho_refresh_token: str = ""
    zoho_organization_id: str = ""
    zoho_accounts_base: str = "https://accounts.zoho.com"
    zoho_books_api_base: str = "https://www.zohoapis.com/books/v3"


settings = Settings()
