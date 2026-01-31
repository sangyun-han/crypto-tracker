"""상수 정의 - 거래소 주소, 스테이블코인 컨트랙트 등"""

# 주요 거래소 핫월렛 주소 (소문자)
EXCHANGE_ADDRESSES: dict[str, str] = {
    # Binance
    "0x28c6c06298d514db089934071355e5743bf21d60": "Binance",
    "0x21a31ee1afc51d94c2efccaa2092ad1028285549": "Binance",
    "0xdfd5293d8e347dfe59e90efd55b2956a1343963d": "Binance",
    "0x56eddb7aa87536c09ccc2793473599fd21a8b17f": "Binance",
    "0x9696f59e4d72e237be84ffd425dcad154bf96976": "Binance",
    "0xf977814e90da44bfa03b6295a0616a897441acec": "Binance",
    "0x8894e0a0c962cb723c1976a4421c95949be2d4e3": "Binance",
    # Coinbase
    "0x71660c4005ba85c37ccec55d0c4493e66fe775d3": "Coinbase",
    "0x503828976d22510aad0201ac7ec88293211d23da": "Coinbase",
    "0xddfabcdc4d8ffc6d5beaf154f18b778f892a0740": "Coinbase",
    "0x3cd751e6b0078be393132286c442345e5dc49699": "Coinbase",
    "0xb5d85cbf7cb3ee0d56b3bb207d5fc4b82f43f511": "Coinbase",
    "0xa9d1e08c7793af67e9d92fe308d5697fb81d3e43": "Coinbase",
    # Kraken
    "0x2910543af39aba0cd09dbb2d50200b3e800a63d2": "Kraken",
    "0x0a869d79a7052c7f1b55a8ebabbea3420f0d1e13": "Kraken",
    "0xe853c56864a2ebe4576a807d26fdc4a0ada51919": "Kraken",
    "0x267be1c1d684f78cb4f6a176c4911b741e4ffdc0": "Kraken",
    # OKX
    "0x6cc5f688a315f3dc28a7781717a9a798a59fda7b": "OKX",
    "0x236f9f97e0e62388479bf9e5ba4889e46b0273c3": "OKX",
    "0xa7efae728d2936e78bda97dc267687568dd593f3": "OKX",
    # Bybit
    "0xf89d7b9c864f589bbf53a82105107622b35eaa40": "Bybit",
    "0x1db92e2eebc8e0c075a02bea49a2935bcd2dfcf4": "Bybit",
    # KuCoin
    "0x2b5634c42055806a59e9107ed44d43c426e58258": "KuCoin",
    "0x689c56aef474df92d44a1b70850f808488f9769c": "KuCoin",
    # Gemini
    "0xd24400ae8bfebb18ca49be86258a3c749cf46853": "Gemini",
    "0x6fc82a5fe25a5cdb58bc74600a40a69c065263f8": "Gemini",
    # Huobi (HTX)
    "0xab5c66752a9e8167967685f1450532fb96d5d24f": "Huobi",
    "0x6748f50f686bfbca6fe8ad62b22228b87f31ff2b": "Huobi",
    "0xfdb16996831753d5331ff813c29a93c76834a0ad": "Huobi",
    # Bitfinex
    "0x876eabf441b2ee5b5b0554fd502a8e0600950cfa": "Bitfinex",
    "0x742d35cc6634c0532925a3b844bc454e4438f44e": "Bitfinex",
    # Gate.io
    "0x0d0707963952f2fba59dd06f2b425ace40b492fe": "Gate.io",
    "0x1c4b70a3968436b9a0a9cf5205c787eb81bb558c": "Gate.io",
}

# 주요 스테이블코인 컨트랙트 (소문자)
STABLECOIN_CONTRACTS: dict[str, dict] = {
    "0xdac17f958d2ee523a2206206994597c13d831ec7": {
        "symbol": "USDT",
        "name": "Tether USD",
        "decimals": 6,
    },
    "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48": {
        "symbol": "USDC",
        "name": "USD Coin",
        "decimals": 6,
    },
    "0x6b175474e89094c44da98b954eedeac495271d0f": {
        "symbol": "DAI",
        "name": "Dai Stablecoin",
        "decimals": 18,
    },
    "0x4fabb145d64652a948d72533023f6e7a623c7c53": {
        "symbol": "BUSD",
        "name": "Binance USD",
        "decimals": 18,
    },
    "0x8e870d67f660d95d5be530380d0ec0bd388289e1": {
        "symbol": "USDP",
        "name": "Pax Dollar",
        "decimals": 18,
    },
    "0x0000000000085d4780b73119b644ae5ecd22b376": {
        "symbol": "TUSD",
        "name": "TrueUSD",
        "decimals": 18,
    },
    "0x853d955acef822db058eb8505911ed77f175b99e": {
        "symbol": "FRAX",
        "name": "Frax",
        "decimals": 18,
    },
}

# ERC-20 Transfer 이벤트 시그니처
TRANSFER_EVENT_SIGNATURE = (
    "0xddf252ad1be2c89b69c2b068fc378daa952ba7f163c4a11628f55a4df523b3ef"
)

# 스테이블코인 고래 기준 (USD)
STABLECOIN_WHALE_THRESHOLD = 1_000_000  # 100만 달러

# 가스비 알림 기준 (gwei)
GAS_PRICE_THRESHOLDS = {
    "spike_percent": 50,  # 이전 블록 대비 50% 상승 시 알림
    "high_absolute": 100,  # 100 gwei 이상 시 알림
    "low_absolute": 10,  # 10 gwei 이하 시 알림 (좋은 타이밍)
}
