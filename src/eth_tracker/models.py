"""데이터 모델 정의"""

from datetime import datetime
from pydantic import BaseModel, computed_field


class WhaleTransaction(BaseModel):
    """고래 트랜잭션 정보"""

    tx_hash: str
    block_number: int
    from_address: str
    to_address: str | None
    value_eth: float
    value_wei: int
    gas_price_gwei: float
    timestamp: datetime


class GasInfo(BaseModel):
    """가스 관련 정보 - 트랜잭션 타이밍/비용 판단에 유용"""

    base_fee_gwei: float | None  # EIP-1559 기본 수수료
    gas_used: int  # 실제 사용된 가스
    gas_limit: int  # 블록 가스 한도
    gas_utilization_percent: float  # 가스 사용률 (네트워크 혼잡도 지표)
    avg_gas_price_gwei: float  # 평균 가스 가격
    min_gas_price_gwei: float  # 최소 가스 가격
    max_gas_price_gwei: float  # 최대 가스 가격


class TransactionStats(BaseModel):
    """트랜잭션 통계 - 블록 내 활동 요약"""

    total_transactions: int
    total_value_eth: float  # 블록 내 총 ETH 이동량
    avg_value_eth: float  # 평균 트랜잭션 금액
    contract_creations: int  # 새 컨트랙트 배포 수
    contract_calls: int  # 컨트랙트 호출 수 (스마트 컨트랙트 활동)
    simple_transfers: int  # 단순 ETH 전송 수


class NetworkInsight(BaseModel):
    """네트워크 상태 인사이트"""

    congestion_level: str  # "low", "medium", "high"
    fee_trend: str  # "cheap", "normal", "expensive"
    activity_summary: str  # 사람이 읽을 수 있는 요약


class BlockInfo(BaseModel):
    """블록 정보"""

    block_number: int
    block_hash: str
    parent_hash: str
    timestamp: datetime
    miner: str  # 블록 생성자 (검증자)

    # 세부 정보
    gas_info: GasInfo
    transaction_stats: TransactionStats
    network_insight: NetworkInsight

    # 고래 관련
    whale_transactions: list[WhaleTransaction]
    whale_total_eth: float  # 고래 트랜잭션 총 ETH

    @computed_field
    @property
    def whale_dominance_percent(self) -> float:
        """고래가 블록 내 ETH 이동량에서 차지하는 비율"""
        if self.transaction_stats.total_value_eth == 0:
            return 0.0
        return round(
            (self.whale_total_eth / self.transaction_stats.total_value_eth) * 100, 2
        )


class WhaleAlert(BaseModel):
    """고래 알림"""

    transaction: WhaleTransaction
    alert_type: str  # "large_transfer", "contract_interaction", etc.
    message: str


# === 새로운 이벤트 타입들 ===


class ExchangeFlowEvent(BaseModel):
    """거래소 입출금 이벤트"""

    tx_hash: str
    block_number: int
    timestamp: datetime
    exchange: str  # 거래소 이름
    flow_type: str  # "inflow" (입금) or "outflow" (출금)
    address: str  # 거래소 주소
    counterparty: str  # 상대방 주소
    value_eth: float
    signal: str  # "bearish" (입금=매도준비) or "bullish" (출금=보유)
    message: str


class StablecoinTransfer(BaseModel):
    """스테이블코인 대규모 전송 이벤트"""

    tx_hash: str
    block_number: int
    timestamp: datetime
    token_symbol: str  # USDT, USDC, DAI 등
    token_name: str
    from_address: str
    to_address: str
    value: float  # 토큰 단위 (USD)
    from_exchange: str | None  # 출발지가 거래소인 경우
    to_exchange: str | None  # 도착지가 거래소인 경우
    signal: str  # "buying_pressure", "selling_pressure", "neutral"
    message: str


class GasAlert(BaseModel):
    """가스비 알림 이벤트"""

    block_number: int
    timestamp: datetime
    current_base_fee_gwei: float
    previous_base_fee_gwei: float | None
    change_percent: float | None
    alert_type: str  # "spike", "high", "low", "drop"
    message: str
    recommendation: str  # 투자자를 위한 권장 사항


class EventType(BaseModel):
    """통합 이벤트 타입"""

    event_category: str  # "whale", "exchange", "stablecoin", "gas"
    event_data: WhaleAlert | ExchangeFlowEvent | StablecoinTransfer | GasAlert
    priority: str  # "high", "medium", "low"
    timestamp: datetime
