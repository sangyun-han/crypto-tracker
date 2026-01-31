"""고래 감지 로직"""

import asyncio
from datetime import datetime, timezone
from collections.abc import AsyncGenerator, Callable

from web3 import AsyncWeb3
from web3.types import BlockData

from .config import settings
from .models import (
    WhaleTransaction,
    BlockInfo,
    WhaleAlert,
    GasInfo,
    TransactionStats,
    NetworkInsight,
)


class WhaleDetector:
    """이더리움 고래 트랜잭션 감지기"""

    def __init__(
        self,
        rpc_url: str | None = None,
        threshold_eth: float | None = None,
    ):
        self.rpc_url = rpc_url or settings.eth_rpc_url
        self.threshold_eth = threshold_eth or settings.whale_threshold_eth
        self.threshold_wei = int(self.threshold_eth * 10**18)
        self.w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(self.rpc_url))
        self._running = False
        self._callbacks: list[Callable[[WhaleAlert], None]] = []

    async def is_connected(self) -> bool:
        """이더리움 노드 연결 확인"""
        return await self.w3.is_connected()

    async def get_latest_block_number(self) -> int:
        """최신 블록 번호 조회"""
        return await self.w3.eth.block_number

    async def analyze_block(self, block_number: int) -> BlockInfo:
        """블록 분석 및 고래 트랜잭션 추출"""
        block: BlockData = await self.w3.eth.get_block(
            block_number, full_transactions=True
        )

        whale_txs: list[WhaleTransaction] = []
        transactions = block.get("transactions", [])

        # 트랜잭션 통계 수집
        total_value_wei = 0
        gas_prices: list[float] = []
        contract_creations = 0
        contract_calls = 0
        simple_transfers = 0

        block_timestamp = datetime.fromtimestamp(block["timestamp"], tz=timezone.utc)

        for tx in transactions:
            if isinstance(tx, bytes):
                continue

            value_wei = tx.get("value", 0)
            total_value_wei += value_wei

            # 가스 가격 수집
            gas_price = tx.get("gasPrice", 0) or tx.get("maxFeePerGas", 0)
            if gas_price:
                gas_prices.append(gas_price / 10**9)

            # 트랜잭션 유형 분류
            to_address = tx.get("to")
            input_data = tx.get("input", b"")

            if to_address is None:
                contract_creations += 1
            elif input_data and len(input_data) > 2:  # 0x 이상의 데이터
                contract_calls += 1
            else:
                simple_transfers += 1

            # 고래 트랜잭션 감지
            if value_wei >= self.threshold_wei:
                whale_tx = WhaleTransaction(
                    tx_hash=tx["hash"].hex(),
                    block_number=block_number,
                    from_address=tx["from"],
                    to_address=to_address,
                    value_eth=value_wei / 10**18,
                    value_wei=value_wei,
                    gas_price_gwei=gas_price / 10**9 if gas_price else 0,
                    timestamp=block_timestamp,
                )
                whale_txs.append(whale_tx)

        # 가스 정보 계산
        gas_used = block.get("gasUsed", 0)
        gas_limit = block.get("gasLimit", 1)
        gas_utilization = (gas_used / gas_limit) * 100 if gas_limit else 0
        base_fee = block.get("baseFeePerGas")

        gas_info = GasInfo(
            base_fee_gwei=base_fee / 10**9 if base_fee else None,
            gas_used=gas_used,
            gas_limit=gas_limit,
            gas_utilization_percent=round(gas_utilization, 2),
            avg_gas_price_gwei=round(sum(gas_prices) / len(gas_prices), 4)
            if gas_prices
            else 0,
            min_gas_price_gwei=round(min(gas_prices), 4) if gas_prices else 0,
            max_gas_price_gwei=round(max(gas_prices), 4) if gas_prices else 0,
        )

        # 트랜잭션 통계
        total_value_eth = total_value_wei / 10**18
        tx_count = len(transactions)

        tx_stats = TransactionStats(
            total_transactions=tx_count,
            total_value_eth=round(total_value_eth, 4),
            avg_value_eth=round(total_value_eth / tx_count, 4) if tx_count else 0,
            contract_creations=contract_creations,
            contract_calls=contract_calls,
            simple_transfers=simple_transfers,
        )

        # 네트워크 인사이트 생성
        network_insight = self._generate_network_insight(gas_info, tx_stats)

        # 고래 총 ETH
        whale_total = sum(tx.value_eth for tx in whale_txs)

        return BlockInfo(
            block_number=block_number,
            block_hash=block["hash"].hex(),
            parent_hash=block["parentHash"].hex(),
            timestamp=block_timestamp,
            miner=block.get("miner", ""),
            gas_info=gas_info,
            transaction_stats=tx_stats,
            network_insight=network_insight,
            whale_transactions=whale_txs,
            whale_total_eth=round(whale_total, 4),
        )

    def _generate_network_insight(
        self, gas_info: GasInfo, tx_stats: TransactionStats
    ) -> NetworkInsight:
        """네트워크 상태 인사이트 생성"""
        # 혼잡도 판단 (가스 사용률 기준)
        if gas_info.gas_utilization_percent >= 90:
            congestion = "high"
        elif gas_info.gas_utilization_percent >= 50:
            congestion = "medium"
        else:
            congestion = "low"

        # 수수료 트렌드 판단 (base fee 기준, gwei)
        base_fee = gas_info.base_fee_gwei or 0
        if base_fee >= 50:
            fee_trend = "expensive"
        elif base_fee >= 15:
            fee_trend = "normal"
        else:
            fee_trend = "cheap"

        # 활동 요약 생성
        summaries = []

        if tx_stats.contract_creations > 0:
            summaries.append(f"신규 컨트랙트 {tx_stats.contract_creations}개 배포")

        if tx_stats.contract_calls > tx_stats.simple_transfers:
            summaries.append("스마트 컨트랙트 활동 활발")
        elif tx_stats.simple_transfers > 0:
            summaries.append("단순 전송 위주")

        if congestion == "high":
            summaries.append("네트워크 혼잡 - 트랜잭션 지연 가능")
        elif congestion == "low":
            summaries.append("네트워크 원활")

        if fee_trend == "expensive":
            summaries.append("가스비 높음 - 거래 시 주의")
        elif fee_trend == "cheap":
            summaries.append("가스비 저렴 - 거래 적기")

        return NetworkInsight(
            congestion_level=congestion,
            fee_trend=fee_trend,
            activity_summary=" / ".join(summaries) if summaries else "정상 운영 중",
        )

    def _create_alert(self, tx: WhaleTransaction) -> WhaleAlert:
        """트랜잭션에 대한 알림 생성"""
        if tx.to_address is None:
            alert_type = "contract_creation"
            message = f"고래가 컨트랙트 생성: {tx.value_eth:.2f} ETH"
        else:
            alert_type = "large_transfer"
            message = (
                f"고래 이동 감지: {tx.value_eth:.2f} ETH "
                f"({tx.from_address[:10]}... -> {tx.to_address[:10]}...)"
            )

        return WhaleAlert(
            transaction=tx,
            alert_type=alert_type,
            message=message,
        )

    def add_callback(self, callback: Callable[[WhaleAlert], None]) -> None:
        """알림 콜백 등록"""
        self._callbacks.append(callback)

    async def _notify(self, alert: WhaleAlert) -> None:
        """등록된 콜백들에 알림 전송"""
        for callback in self._callbacks:
            try:
                result = callback(alert)
                if asyncio.iscoroutine(result):
                    await result
            except Exception as e:
                print(f"콜백 실행 중 오류: {e}")

    async def monitor_blocks(self) -> AsyncGenerator[WhaleAlert, None]:
        """블록 모니터링 및 고래 알림 생성"""
        self._running = True
        last_block = await self.get_latest_block_number()

        print(f"모니터링 시작 - 블록 #{last_block}")
        print(f"고래 기준: {self.threshold_eth} ETH 이상")

        while self._running:
            try:
                current_block = await self.get_latest_block_number()

                while last_block < current_block:
                    last_block += 1
                    block_info = await self.analyze_block(last_block)

                    for tx in block_info.whale_transactions:
                        alert = self._create_alert(tx)
                        await self._notify(alert)
                        yield alert

                await asyncio.sleep(settings.polling_interval)

            except Exception as e:
                print(f"모니터링 오류: {e}")
                await asyncio.sleep(5)

    def stop(self) -> None:
        """모니터링 중지"""
        self._running = False
