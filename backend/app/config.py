from functools import lru_cache
from typing import Literal
from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore',
                                      env_ignore_empty=True)  # A blank dashboard value means the default.
    app_name: str = 'Artioq'
    app_env: str = 'development'
    database_url: str = 'postgresql+psycopg://artioq:change-me@localhost:5432/artioq'
    app_secret_key: str = 'development-only-change-this-secret'
    allowed_origins: str = 'http://localhost:5173'
    enable_eval_api: bool = False
    # Isolated synthetic workspaces for evaluators. They use a simulated courier and cannot place calls.
    enable_guest_demo: bool = True
    eval_credential_key: SecretStr = SecretStr('')
    enable_voice: bool = False
    enable_voice_simulator: bool = False
    voice_window_start_hour: int = Field(default=10, ge=0, le=23)
    voice_window_end_hour: int = Field(default=18, ge=1, le=24)
    voice_response_minutes: int = Field(default=20, ge=1, le=1440)
    voice_call_limit_seconds: int = Field(default=180, ge=30, le=900)
    # Genuine calling. Every gate below defaults to the state that cannot place a call.
    voice_provider: Literal['disabled', 'sarvam'] = 'disabled'
    voice_entitlement_verified: bool = False
    voice_test_mode: bool = True
    voice_test_allowlist: SecretStr = SecretStr('')
    voice_tenant_id: str = ''
    voice_confirmation_evidence: Literal['review', 'transcript'] = 'review'
    voice_max_call_seconds: int = Field(default=60, ge=60, le=300, multiple_of=60)
    voice_max_attempts_per_episode: int = Field(default=1, ge=1, le=3)
    voice_max_concurrent_calls: int = Field(default=1, ge=1, le=4)
    voice_daily_budget_paise: int = Field(default=0, ge=0)
    voice_total_budget_paise: int = Field(default=0, ge=0)
    voice_renewal_reserve_paise: int = Field(default=15900, ge=0)
    voice_agent_paise_per_minute: int = Field(default=350, ge=1)
    voice_telephony_paise_per_30s: int = Field(default=20, ge=0)
    voice_balance_max_age_hours: int = Field(default=24, ge=1, le=168)
    public_base_url: str = ''
    sarvam_api_key: SecretStr = SecretStr('')
    sarvam_org_id: str = ''
    sarvam_workspace_id: str = ''
    sarvam_app_id: str = ''
    sarvam_app_version: int = Field(default=0, ge=0)
    sarvam_connection_id: str = ''
    sarvam_agent_phone_number: SecretStr = SecretStr('')
    sarvam_tool_auth_secret: SecretStr = SecretStr('')
    # Genuine Telegram chats with approved test accounts, on sandbox parcels made for the test.
    enable_telegram: bool = False
    telegram_bot_token: SecretStr = SecretStr('')
    telegram_bot_username: str = ''
    telegram_webhook_secret: SecretStr = SecretStr('')
    telegram_test_allowlist: SecretStr = SecretStr('')
    telegram_link_minutes: int = Field(default=30, ge=5, le=1440)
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
    # Resend a failed courier write with the same Idempotency-Key. Off until the owner approves it.
    tms_retry_writes: bool = False
    nvidia_api_key: SecretStr = SecretStr('')
    nvidia_model: str = ''
    enable_nvidia_clarification: bool = False


@lru_cache
def settings():
    value = Settings()
    if value.app_env == 'production' and (len(value.app_secret_key) < 32 or value.app_secret_key == 'development-only-change-this-secret'):
        raise RuntimeError('APP_SECRET_KEY must be configured in production')
    if value.voice_window_start_hour >= value.voice_window_end_hour:
        raise RuntimeError('Voice window start must precede window end')
    return value
