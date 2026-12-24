from functools import lru_cache
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    app_name: str = 'Artioq'
    app_env: str = 'development'
    database_url: str = 'postgresql+psycopg://artioq:change-me@localhost:5432/artioq'
    app_secret_key: str = 'development-only-change-this-secret'
    allowed_origins: str = 'http://localhost:5173'
    enable_eval_api: bool = False
    eval_credential_key: SecretStr = SecretStr('')
    enable_voice: bool = False
    enable_automated_outreach: bool = False
    enable_outreach_simulator: bool = False
    recovery_reminder_minutes: int = Field(default=20, ge=1, le=1440)
    cron_job_token: str = ''
    postal_directory_csv: str = ''
    postal_directory_max_age_days: int = Field(default=90, ge=1)
    tms_api_key: SecretStr = SecretStr('')
    tms_tenant_id: str = ''
    tms_sync_interval_seconds: int = Field(default=0, ge=0)
    enable_tms_reconciliation: bool = False
    nvidia_api_key: SecretStr = SecretStr('')
    nvidia_model: str = ''
    enable_nvidia_clarification: bool = False


@lru_cache
def settings():
    value = Settings()
    if value.app_env == 'production' and (len(value.app_secret_key) < 32 or value.app_secret_key == 'development-only-change-this-secret'):
        raise RuntimeError('APP_SECRET_KEY must be configured in production')
    return value
