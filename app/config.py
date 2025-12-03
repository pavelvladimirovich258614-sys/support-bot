from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import SecretStr
from typing import Optional


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8")

    bot_token: SecretStr
    admin_ids: str
    db_path: str

    _cached_admin_ids: Optional[list[int]] = None

    def get_admin_ids(self) -> list[int]:
        """Кэшированный список ID администраторов"""
        if self._cached_admin_ids is None:
            self._cached_admin_ids = [int(i.strip()) for i in self.admin_ids.split(',') if i.strip()]
        return self._cached_admin_ids


settings = Settings()
