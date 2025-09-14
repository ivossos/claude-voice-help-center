from typing import Optional
from pydantic_settings import BaseSettings
import os
from dotenv import load_dotenv

load_dotenv()

class Settings(BaseSettings):
    # OpenAI Configuration
    openai_api_key: str = os.getenv("OPENAI_API_KEY", "")
    openai_model: str = "gpt-4o-realtime-preview-2024-12-17"
    
    # Server Configuration
    host: str = "0.0.0.0"
    port: int = 8000
    debug: bool = True
    
    # Real Time API Configuration
    realtime_ws_url: str = "wss://api.openai.com/v1/realtime"
    voice: str = "alloy"  # alloy, echo, fable, onyx, nova, shimmer
    
    # Agent Configuration
    max_context_length: int = 128000
    temperature: float = 0.7
    
    # External API Configurations
    cpf_api_url: Optional[str] = os.getenv("CPF_API_URL")
    cpf_api_key: Optional[str] = os.getenv("CPF_API_KEY")
    ticket_api_url: Optional[str] = os.getenv("TICKET_API_URL")
    ticket_api_key: Optional[str] = os.getenv("TICKET_API_KEY")
    
    # Call Center Configuration
    transfer_to_human_threshold: float = 0.3
    session_timeout: int = 3600  # 1 hour in seconds
    
    class Config:
        env_file = ".env"

settings = Settings()