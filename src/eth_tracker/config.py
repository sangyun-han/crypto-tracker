"""설정 관리 모듈"""

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """애플리케이션 설정"""

    # Ethereum RPC 설정
    eth_rpc_url: str = "https://ethereum-rpc.publicnode.com"
    eth_ws_url: str | None = None

    # 고래 감지 기준 (ETH 단위)
    whale_threshold_eth: float = 100.0

    # 스테이블코인 감지 기준 (USD 단위)
    stablecoin_threshold_usd: float = 1_000_000.0

    # 서버 설정
    host: str = "0.0.0.0"
    port: int = 8000

    # 모니터링 설정
    polling_interval: float = 12.0  # 블록 생성 주기 (초)

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}


settings = Settings()
