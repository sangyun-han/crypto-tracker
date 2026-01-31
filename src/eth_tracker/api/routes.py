"""API 라우트 정의"""

import asyncio
from contextlib import asynccontextmanager
from collections.abc import AsyncGenerator

from fastapi import FastAPI, WebSocket, WebSocketDisconnect, Query

from ..config import settings
from ..models import EventType, ExchangeFlowEvent, StablecoinTransfer, GasAlert
from ..event_detector import EventDetector


detector = EventDetector()

# 카테고리별 최근 이벤트 저장
recent_events: dict[str, list] = {
    "whale": [],
    "exchange": [],
    "stablecoin": [],
    "gas": [],
    "all": [],
}
connected_websockets: set[WebSocket] = set()
MAX_RECENT_EVENTS = 100


async def broadcast_event(event: EventType) -> None:
    """WebSocket 클라이언트들에게 이벤트 브로드캐스트"""
    category = event.event_category

    # 카테고리별 저장
    recent_events[category].append(event)
    if len(recent_events[category]) > MAX_RECENT_EVENTS:
        recent_events[category].pop(0)

    # 전체 이벤트에도 저장
    recent_events["all"].append(event)
    if len(recent_events["all"]) > MAX_RECENT_EVENTS * 4:
        recent_events["all"].pop(0)

    # WebSocket 브로드캐스트
    disconnected = set()
    for ws in connected_websockets:
        try:
            await ws.send_json(event.model_dump(mode="json"))
        except Exception:
            disconnected.add(ws)

    connected_websockets.difference_update(disconnected)


async def monitor_task() -> None:
    """백그라운드 모니터링 태스크"""
    async for event in detector.monitor():
        await broadcast_event(event)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """앱 라이프사이클 관리"""
    task = asyncio.create_task(monitor_task())
    yield
    detector.stop()
    task.cancel()
    try:
        await task
    except asyncio.CancelledError:
        pass


app = FastAPI(
    title="Ethereum Event Tracker",
    description="이더리움 고래, 거래소, 스테이블코인, 가스비 모니터링 서버",
    version="0.2.0",
    lifespan=lifespan,
)


@app.get("/")
async def root() -> dict:
    """서버 상태 확인"""
    connected = await detector.is_connected()
    return {
        "status": "running",
        "ethereum_connected": connected,
        "whale_threshold_eth": settings.whale_threshold_eth,
        "monitored_events": ["whale", "exchange", "stablecoin", "gas"],
    }


@app.get("/health")
async def health() -> dict:
    """헬스 체크"""
    return {"status": "healthy"}


# === 이벤트 조회 API ===


@app.get("/events/recent")
async def get_recent_events(
    category: str = Query(
        "all", description="이벤트 카테고리: all, whale, exchange, stablecoin, gas"
    ),
    limit: int = Query(50, ge=1, le=100),
) -> list:
    """최근 이벤트 조회"""
    if category not in recent_events:
        return []
    events = recent_events[category][-limit:]
    return [e.model_dump(mode="json") for e in reversed(events)]


@app.get("/events/whale")
async def get_whale_events(limit: int = Query(50, ge=1, le=100)) -> list:
    """고래 이벤트 조회"""
    events = recent_events["whale"][-limit:]
    return [e.model_dump(mode="json") for e in reversed(events)]


@app.get("/events/exchange")
async def get_exchange_events(
    flow_type: str | None = Query(None, description="inflow 또는 outflow"),
    limit: int = Query(50, ge=1, le=100),
) -> list:
    """거래소 입출금 이벤트 조회"""
    events = recent_events["exchange"][-limit * 2 :]  # 필터링 위해 더 가져옴

    result = []
    for e in reversed(events):
        if len(result) >= limit:
            break
        event_data = e.event_data
        if flow_type and event_data.flow_type != flow_type:
            continue
        result.append(e.model_dump(mode="json"))

    return result


@app.get("/events/stablecoin")
async def get_stablecoin_events(
    token: str | None = Query(None, description="토큰 심볼: USDT, USDC, DAI 등"),
    limit: int = Query(50, ge=1, le=100),
) -> list:
    """스테이블코인 이벤트 조회"""
    events = recent_events["stablecoin"][-limit * 2 :]

    result = []
    for e in reversed(events):
        if len(result) >= limit:
            break
        event_data = e.event_data
        if token and event_data.token_symbol.upper() != token.upper():
            continue
        result.append(e.model_dump(mode="json"))

    return result


@app.get("/events/gas")
async def get_gas_events(limit: int = Query(50, ge=1, le=100)) -> list:
    """가스비 알림 이벤트 조회"""
    events = recent_events["gas"][-limit:]
    return [e.model_dump(mode="json") for e in reversed(events)]


# === 블록 분석 API ===


@app.get("/block/latest")
async def get_latest_block() -> dict:
    """최신 블록 종합 분석"""
    block_number = await detector.get_latest_block_number()
    result = await detector.analyze_block(block_number)
    return {
        "block_info": result["block_info"].model_dump(mode="json"),
        "events": {
            "whale_transactions": [
                tx.model_dump(mode="json")
                for tx in result["events"]["whale_transactions"]
            ],
            "exchange_flows": [
                e.model_dump(mode="json") for e in result["events"]["exchange_flows"]
            ],
            "stablecoin_transfers": [
                e.model_dump(mode="json")
                for e in result["events"]["stablecoin_transfers"]
            ],
            "gas_alert": result["events"]["gas_alert"].model_dump(mode="json")
            if result["events"]["gas_alert"]
            else None,
        },
        "summary": result["summary"],
    }


@app.get("/block/{block_number}")
async def analyze_block(block_number: int) -> dict:
    """특정 블록 종합 분석"""
    result = await detector.analyze_block(block_number)
    return {
        "block_info": result["block_info"].model_dump(mode="json"),
        "events": {
            "whale_transactions": [
                tx.model_dump(mode="json")
                for tx in result["events"]["whale_transactions"]
            ],
            "exchange_flows": [
                e.model_dump(mode="json") for e in result["events"]["exchange_flows"]
            ],
            "stablecoin_transfers": [
                e.model_dump(mode="json")
                for e in result["events"]["stablecoin_transfers"]
            ],
            "gas_alert": result["events"]["gas_alert"].model_dump(mode="json")
            if result["events"]["gas_alert"]
            else None,
        },
        "summary": result["summary"],
    }


# === 통계 API ===


@app.get("/stats/exchange")
async def get_exchange_stats() -> dict:
    """거래소 입출금 통계"""
    events = recent_events["exchange"]

    inflows: dict[str, float] = {}
    outflows: dict[str, float] = {}

    for e in events:
        event_data = e.event_data
        exchange = event_data.exchange
        value = event_data.value_eth

        if event_data.flow_type == "inflow":
            inflows[exchange] = inflows.get(exchange, 0) + value
        else:
            outflows[exchange] = outflows.get(exchange, 0) + value

    total_inflow = sum(inflows.values())
    total_outflow = sum(outflows.values())
    net_flow = total_outflow - total_inflow  # 양수면 출금 > 입금 (강세)

    return {
        "total_inflow_eth": round(total_inflow, 4),
        "total_outflow_eth": round(total_outflow, 4),
        "net_flow_eth": round(net_flow, 4),
        "signal": "bullish" if net_flow > 0 else "bearish" if net_flow < 0 else "neutral",
        "by_exchange": {
            "inflows": {k: round(v, 4) for k, v in inflows.items()},
            "outflows": {k: round(v, 4) for k, v in outflows.items()},
        },
        "event_count": len(events),
    }


@app.get("/stats/stablecoin")
async def get_stablecoin_stats() -> dict:
    """스테이블코인 통계"""
    events = recent_events["stablecoin"]

    by_token: dict[str, dict] = {}
    exchange_inflows = 0.0
    exchange_outflows = 0.0

    for e in events:
        event_data = e.event_data
        symbol = event_data.token_symbol

        if symbol not in by_token:
            by_token[symbol] = {"total_volume": 0, "to_exchange": 0, "from_exchange": 0}

        by_token[symbol]["total_volume"] += event_data.value

        if event_data.to_exchange:
            by_token[symbol]["to_exchange"] += event_data.value
            exchange_inflows += event_data.value
        if event_data.from_exchange:
            by_token[symbol]["from_exchange"] += event_data.value
            exchange_outflows += event_data.value

    return {
        "total_exchange_inflows_usd": round(exchange_inflows, 2),
        "total_exchange_outflows_usd": round(exchange_outflows, 2),
        "signal": "selling_pressure"
        if exchange_inflows > exchange_outflows
        else "buying_pressure"
        if exchange_outflows > exchange_inflows
        else "neutral",
        "by_token": {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in by_token.items()},
        "event_count": len(events),
    }


# === WebSocket ===


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    """WebSocket 연결 - 실시간 이벤트 수신"""
    await websocket.accept()
    connected_websockets.add(websocket)

    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        connected_websockets.discard(websocket)
