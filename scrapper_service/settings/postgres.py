from pydantic import Field, computed_field

from common.settings.base import BaseAppSettings


class PostgresSettings(BaseAppSettings):
    POSTGRES_USER: str = Field("postgres")
    POSTGRES_PASSWORD: str = Field("postgres")
    POSTGRES_DB: str = Field("scrapper")
    POSTGRES_HOST: str = Field("localhost")
    POSTGRES_PORT: int = Field(5432)

    @computed_field
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.POSTGRES_USER}:{self.POSTGRES_PASSWORD}@"
            f"{self.POSTGRES_HOST}:{self.POSTGRES_PORT}/{self.POSTGRES_DB}"
        )

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


postgres_settings = PostgresSettings()
