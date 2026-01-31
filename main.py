"""Ethereum Whale Tracker - 진입점"""

import uvicorn

from src.eth_tracker.api.routes import app
from src.eth_tracker.config import settings


def main() -> None:
    """서버 실행"""
    print("=" * 50)
    print("Ethereum Whale Tracker 시작")
    print(f"RPC URL: {settings.eth_rpc_url}")
    print(f"고래 기준: {settings.whale_threshold_eth} ETH")
    print("=" * 50)

    uvicorn.run(
        app,
        host=settings.host,
        port=settings.port,
    )


if __name__ == "__main__":
    main()
