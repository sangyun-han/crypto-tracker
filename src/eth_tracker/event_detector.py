"""통합 이벤트 감지기 - 가스비, 거래소 입출금, 스테이블코인 추적"""

import asyncio
from datetime import datetime, timezone
from collections.abc import AsyncGenerator, Callable

from web3 import AsyncWeb3
from web3.types import BlockData, LogReceipt

from .config import settings
from .constants import (
    EXCHANGE_ADDRESSES,
    STABLECOIN_CONTRACTS,
    TRANSFER_EVENT_SIGNATURE,
    GAS_PRICE_THRESHOLDS,
)
from .models import (
    WhaleTransaction,
    WhaleAlert,
    ExchangeFlowEvent,
    StablecoinTransfer,
    GasAlert,
    EventType,
    GasInfo,
    TransactionStats,
    NetworkInsight,
    BlockInfo,
)


class EventDetector:
    """통합 이벤트 감지기"""

    def __init__(
        self,
        rpc_url: str | None = None,
        whale_threshold_eth: float | None = None,
        stablecoin_threshold: float | None = None,
    ):
        self.rpc_url = rpc_url or settings.eth_rpc_url
        self.whale_threshold_eth = whale_threshold_eth or settings.whale_threshold_eth
        self.whale_threshold_wei = int(self.whale_threshold_eth * 10**18)
        self.stablecoin_threshold = stablecoin_threshold or settings.stablecoin_threshold_usd

        self.w3 = AsyncWeb3(AsyncWeb3.AsyncHTTPProvider(self.rpc_url))
        self._running = False
        self._previous_base_fee: float | None = None
        self._callbacks: list[Callable[[EventType], None]] = []

    async def is_connected(self) -> bool:
        return await self.w3.is_connected()

    async def get_latest_block_number(self) -> int:
        return await self.w3.eth.block_number

    def _get_exchange_name(self, address: str) -> str | None:
        """주소가 거래소인지 확인하고 이름 반환"""
        return EXCHANGE_ADDRESSES.get(address.lower())

    def _detect_exchange_flow(
        self, tx: dict, block_timestamp: datetime, block_number: int
    ) -> ExchangeFlowEvent | None:
        """거래소 입출금 감지"""
        from_addr = tx.get("from", "").lower()
        to_addr = (tx.get("to") or "").lower()
        value_wei = tx.get("value", 0)
        value_eth = value_wei / 10**18

        # 최소 1 ETH 이상만 추적
        if value_eth < 1:
            return None

        from_exchange = self._get_exchange_name(from_addr)
        to_exchange = self._get_exchange_name(to_addr)

        if from_exchange and not to_exchange:
            # 거래소에서 출금 (Bullish)
            return ExchangeFlowEvent(
                tx_hash=tx["hash"].hex(),
                block_number=block_number,
                timestamp=block_timestamp,
                exchange=from_exchange,
                flow_type="outflow",
                address=from_addr,
                counterparty=to_addr,
                value_eth=round(value_eth, 4),
                signal="bullish",
                message=f"{from_exchange}에서 {value_eth:.2f} ETH 출금 - 장기 보유 신호",
            )
        elif to_exchange and not from_exchange:
            # 거래소로 입금 (Bearish)
            return ExchangeFlowEvent(
                tx_hash=tx["hash"].hex(),
                block_number=block_number,
                timestamp=block_timestamp,
                exchange=to_exchange,
                flow_type="inflow",
                address=to_addr,
                counterparty=from_addr,
                value_eth=round(value_eth, 4),
                signal="bearish",
                message=f"{to_exchange}로 {value_eth:.2f} ETH 입금 - 매도 준비 가능성",
            )

        return None

    async def _detect_stablecoin_transfers(
        self, block_number: int, block_timestamp: datetime
    ) -> list[StablecoinTransfer]:
        """스테이블코인 대규모 전송 감지"""
        transfers: list[StablecoinTransfer] = []

        # 스테이블코인 컨트랙트들의 Transfer 이벤트 조회
        contract_addresses = list(STABLECOIN_CONTRACTS.keys())

        try:
            logs: list[LogReceipt] = await self.w3.eth.get_logs(
                {
                    "fromBlock": block_number,
                    "toBlock": block_number,
                    "address": [self.w3.to_checksum_address(addr) for addr in contract_addresses],
                    "topics": [TRANSFER_EVENT_SIGNATURE],
                }
            )

            for log in logs:
                contract_addr = log["address"].lower()
                token_info = STABLECOIN_CONTRACTS.get(contract_addr)

                if not token_info or len(log["topics"]) < 3:
                    continue

                # Transfer 이벤트 파싱: Transfer(from, to, value)
                from_addr = "0x" + log["topics"][1].hex()[-40:]
                to_addr = "0x" + log["topics"][2].hex()[-40:]
                value_raw = int(log["data"].hex(), 16)
                value = value_raw / (10 ** token_info["decimals"])

                # 기준 이상만 추적
                if value < self.stablecoin_threshold:
                    continue

                from_exchange = self._get_exchange_name(from_addr)
                to_exchange = self._get_exchange_name(to_addr)

                # 시그널 판단
                if to_exchange and not from_exchange:
                    signal = "selling_pressure"
                    msg = f"{token_info['symbol']} {value:,.0f} → {to_exchange} 입금 - 매도 압력"
                elif from_exchange and not to_exchange:
                    signal = "buying_pressure"
                    msg = f"{token_info['symbol']} {value:,.0f} ← {from_exchange} 출금 - 매수 준비"
                else:
                    signal = "neutral"
                    msg = f"{token_info['symbol']} {value:,.0f} 대규모 이동"

                transfers.append(
                    StablecoinTransfer(
                        tx_hash=log["transactionHash"].hex(),
                        block_number=block_number,
                        timestamp=block_timestamp,
                        token_symbol=token_info["symbol"],
                        token_name=token_info["name"],
                        from_address=from_addr,
                        to_address=to_addr,
                        value=round(value, 2),
                        from_exchange=from_exchange,
                        to_exchange=to_exchange,
                        signal=signal,
                        message=msg,
                    )
                )

        except Exception as e:
            print(f"스테이블코인 이벤트 조회 오류: {e}")

        return transfers

    def _detect_gas_alert(
        self, block: BlockData, block_timestamp: datetime
    ) -> GasAlert | None:
        """가스비 이상 감지"""
        base_fee = block.get("baseFeePerGas")
        if not base_fee:
            return None

        current_fee_gwei = base_fee / 10**9
        thresholds = GAS_PRICE_THRESHOLDS

        alert_type = None
        message = ""
        recommendation = ""

        # 급등 감지
        if self._previous_base_fee:
            change_percent = (
                (current_fee_gwei - self._previous_base_fee) / self._previous_base_fee
            ) * 100

            if change_percent >= thresholds["spike_percent"]:
                alert_type = "spike"
                message = f"가스비 급등: {self._previous_base_fee:.1f} → {current_fee_gwei:.1f} gwei (+{change_percent:.0f}%)"
                recommendation = "트랜잭션 지연 권장, 급한 거래가 아니면 대기"
            elif change_percent <= -thresholds["spike_percent"]:
                alert_type = "drop"
                message = f"가스비 급락: {self._previous_base_fee:.1f} → {current_fee_gwei:.1f} gwei ({change_percent:.0f}%)"
                recommendation = "트랜잭션 실행 적기"
        else:
            change_percent = None

        # 절대값 기준 감지
        if not alert_type:
            if current_fee_gwei >= thresholds["high_absolute"]:
                alert_type = "high"
                message = f"가스비 높음: {current_fee_gwei:.1f} gwei"
                recommendation = "긴급하지 않은 트랜잭션 보류 권장"
            elif current_fee_gwei <= thresholds["low_absolute"]:
                alert_type = "low"
                message = f"가스비 저렴: {current_fee_gwei:.1f} gwei"
                recommendation = "트랜잭션 실행 최적 타이밍"

        prev_fee = self._previous_base_fee
        self._previous_base_fee = current_fee_gwei

        if alert_type:
            return GasAlert(
                block_number=block["number"],
                timestamp=block_timestamp,
                current_base_fee_gwei=round(current_fee_gwei, 2),
                previous_base_fee_gwei=round(prev_fee, 2) if prev_fee else None,
                change_percent=round(change_percent, 1) if change_percent else None,
                alert_type=alert_type,
                message=message,
                recommendation=recommendation,
            )

        return None

    def _detect_whale_transaction(
        self, tx: dict, block_timestamp: datetime, block_number: int
    ) -> WhaleTransaction | None:
        """고래 트랜잭션 감지"""
        if isinstance(tx, bytes):
            return None

        value_wei = tx.get("value", 0)
        if value_wei < self.whale_threshold_wei:
            return None

        gas_price = tx.get("gasPrice", 0) or tx.get("maxFeePerGas", 0)

        return WhaleTransaction(
            tx_hash=tx["hash"].hex(),
            block_number=block_number,
            from_address=tx["from"],
            to_address=tx.get("to"),
            value_eth=value_wei / 10**18,
            value_wei=value_wei,
            gas_price_gwei=gas_price / 10**9 if gas_price else 0,
            timestamp=block_timestamp,
        )

    async def analyze_block(self, block_number: int) -> dict:
        """블록 종합 분석"""
        block: BlockData = await self.w3.eth.get_block(
            block_number, full_transactions=True
        )
        block_timestamp = datetime.fromtimestamp(block["timestamp"], tz=timezone.utc)
        transactions = block.get("transactions", [])

        # 결과 수집
        whale_txs: list[WhaleTransaction] = []
        exchange_events: list[ExchangeFlowEvent] = []
        gas_alert: GasAlert | None = None

        # 트랜잭션 통계
        total_value_wei = 0
        gas_prices: list[float] = []
        contract_creations = 0
        contract_calls = 0
        simple_transfers = 0

        for tx in transactions:
            if isinstance(tx, bytes):
                continue

            value_wei = tx.get("value", 0)
            total_value_wei += value_wei

            gas_price = tx.get("gasPrice", 0) or tx.get("maxFeePerGas", 0)
            if gas_price:
                gas_prices.append(gas_price / 10**9)

            to_address = tx.get("to")
            input_data = tx.get("input", b"")

            if to_address is None:
                contract_creations += 1
            elif input_data and len(input_data) > 2:
                contract_calls += 1
            else:
                simple_transfers += 1

            # 고래 감지
            whale_tx = self._detect_whale_transaction(tx, block_timestamp, block_number)
            if whale_tx:
                whale_txs.append(whale_tx)

            # 거래소 입출금 감지
            exchange_event = self._detect_exchange_flow(tx, block_timestamp, block_number)
            if exchange_event:
                exchange_events.append(exchange_event)

        # 가스 알림 감지
        gas_alert = self._detect_gas_alert(block, block_timestamp)

        # 스테이블코인 전송 감지
        stablecoin_transfers = await self._detect_stablecoin_transfers(
            block_number, block_timestamp
        )

        # GasInfo 생성
        gas_used = block.get("gasUsed", 0)
        gas_limit = block.get("gasLimit", 1)
        base_fee = block.get("baseFeePerGas")

        gas_info = GasInfo(
            base_fee_gwei=base_fee / 10**9 if base_fee else None,
            gas_used=gas_used,
            gas_limit=gas_limit,
            gas_utilization_percent=round((gas_used / gas_limit) * 100, 2) if gas_limit else 0,
            avg_gas_price_gwei=round(sum(gas_prices) / len(gas_prices), 4) if gas_prices else 0,
            min_gas_price_gwei=round(min(gas_prices), 4) if gas_prices else 0,
            max_gas_price_gwei=round(max(gas_prices), 4) if gas_prices else 0,
        )

        # TransactionStats 생성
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

        # NetworkInsight 생성
        network_insight = self._generate_network_insight(gas_info, tx_stats)

        whale_total = sum(tx.value_eth for tx in whale_txs)

        block_info = BlockInfo(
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

        return {
            "block_info": block_info,
            "events": {
                "whale_transactions": whale_txs,
                "exchange_flows": exchange_events,
                "stablecoin_transfers": stablecoin_transfers,
                "gas_alert": gas_alert,
            },
            "summary": {
                "whale_count": len(whale_txs),
                "exchange_inflows": len([e for e in exchange_events if e.flow_type == "inflow"]),
                "exchange_outflows": len([e for e in exchange_events if e.flow_type == "outflow"]),
                "stablecoin_transfers": len(stablecoin_transfers),
                "has_gas_alert": gas_alert is not None,
            },
        }

    def _generate_network_insight(
        self, gas_info: GasInfo, tx_stats: TransactionStats
    ) -> NetworkInsight:
        """네트워크 상태 인사이트 생성"""
        if gas_info.gas_utilization_percent >= 90:
            congestion = "high"
        elif gas_info.gas_utilization_percent >= 50:
            congestion = "medium"
        else:
            congestion = "low"

        base_fee = gas_info.base_fee_gwei or 0
        if base_fee >= 50:
            fee_trend = "expensive"
        elif base_fee >= 15:
            fee_trend = "normal"
        else:
            fee_trend = "cheap"

        summaries = []
        if tx_stats.contract_creations > 0:
            summaries.append(f"신규 컨트랙트 {tx_stats.contract_creations}개 배포")
        if tx_stats.contract_calls > tx_stats.simple_transfers:
            summaries.append("스마트 컨트랙트 활동 활발")
        if congestion == "high":
            summaries.append("네트워크 혼잡")
        if fee_trend == "cheap":
            summaries.append("가스비 저렴 - 거래 적기")
        elif fee_trend == "expensive":
            summaries.append("가스비 높음 - 주의")

        return NetworkInsight(
            congestion_level=congestion,
            fee_trend=fee_trend,
            activity_summary=" / ".join(summaries) if summaries else "정상 운영 중",
        )

    async def monitor(self) -> AsyncGenerator[EventType, None]:
        """실시간 모니터링"""
        self._running = True
        last_block = await self.get_latest_block_number()

        print(f"이벤트 모니터링 시작 - 블록 #{last_block}")
        print(f"고래 기준: {self.whale_threshold_eth} ETH")
        print(f"스테이블코인 기준: ${self.stablecoin_threshold:,}")

        while self._running:
            try:
                current_block = await self.get_latest_block_number()

                while last_block < current_block:
                    last_block += 1
                    result = await self.analyze_block(last_block)
                    events = result["events"]
                    timestamp = result["block_info"].timestamp

                    # 고래 이벤트
                    for whale_tx in events["whale_transactions"]:
                        if whale_tx.to_address is None:
                            alert_type = "contract_creation"
                            msg = f"고래가 컨트랙트 생성: {whale_tx.value_eth:.2f} ETH"
                        else:
                            alert_type = "large_transfer"
                            msg = f"고래 이동: {whale_tx.value_eth:.2f} ETH"

                        yield EventType(
                            event_category="whale",
                            event_data=WhaleAlert(
                                transaction=whale_tx,
                                alert_type=alert_type,
                                message=msg,
                            ),
                            priority="high" if whale_tx.value_eth >= 1000 else "medium",
                            timestamp=timestamp,
                        )

                    # 거래소 이벤트
                    for exchange_event in events["exchange_flows"]:
                        priority = "high" if exchange_event.value_eth >= 100 else "medium"
                        yield EventType(
                            event_category="exchange",
                            event_data=exchange_event,
                            priority=priority,
                            timestamp=timestamp,
                        )

                    # 스테이블코인 이벤트
                    for stable_event in events["stablecoin_transfers"]:
                        priority = "high" if stable_event.value >= 10_000_000 else "medium"
                        yield EventType(
                            event_category="stablecoin",
                            event_data=stable_event,
                            priority=priority,
                            timestamp=timestamp,
                        )

                    # 가스 알림
                    if events["gas_alert"]:
                        yield EventType(
                            event_category="gas",
                            event_data=events["gas_alert"],
                            priority="medium",
                            timestamp=timestamp,
                        )

                await asyncio.sleep(settings.polling_interval)

            except Exception as e:
                print(f"모니터링 오류: {e}")
                await asyncio.sleep(5)

    def stop(self):
        self._running = False
