from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    APP_NAME: str = "Epi Writing Assistant"
    APP_DESCRIPTION: str = "Backend for Epi Writing App"

    DATABASE_URL: str
    CHAINLIT_AUTH_SECRET: str
    VITE_API_URL: str | None = None
    VITE_CHAINLIT_API_URL: str | None = None

    class Config:
        env_file = ".env"


settings = Settings()
