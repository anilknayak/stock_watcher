"""Starter dependency maps.

Hand-written from publicly reported supplier, cloud, investor and power relationships.
They are not complete or live: check them and edit them in the UI.
Format: parent key -> [(symbol, name, category, relationship)]
"""
import re

SEED_DEPENDENCIES = {
    "ANTHROPIC": [
        ("AMZN", "Amazon", "Cloud & investor", "AWS is a primary cloud and training partner; Amazon has invested"),
        ("GOOGL", "Alphabet", "Cloud & investor", "Google Cloud TPU capacity; Google has invested"),
        ("MSFT", "Microsoft", "Cloud & investor", "Azure capacity and investment announced in 2025"),
        ("NVDA", "Nvidia", "Chips", "GPUs; investment and partnership announced in 2025"),
        ("AVGO", "Broadcom", "Chips", "Co-designs Google TPUs"),
        ("TSM", "TSMC", "Chips", "Fabricates the advanced AI accelerators"),
        ("MU", "Micron", "Memory", "High-bandwidth memory for AI accelerators (indirect)"),
        ("ANET", "Arista Networks", "Networking", "Data-center networking (indirect)"),
        ("VRT", "Vertiv", "Data-center equipment", "Power and cooling systems (indirect)"),
        ("CEG", "Constellation Energy", "Energy", "Power for AI data centers (sector exposure)"),
        ("VST", "Vistra", "Energy", "Power for AI data centers (sector exposure)"),
        ("GEV", "GE Vernova", "Energy", "Turbines and grid equipment (sector exposure)"),
    ],
    "OPENAI": [
        ("MSFT", "Microsoft", "Cloud & investor", "Azure cloud partner and shareholder"),
        ("ORCL", "Oracle", "Cloud & investor", "Large data-center capacity agreement"),
        ("NVDA", "Nvidia", "Chips", "GPU supplier and announced investor"),
        ("AMD", "AMD", "Chips", "GPU supply agreement"),
        ("AVGO", "Broadcom", "Chips", "Custom accelerator partnership"),
        ("CRWV", "CoreWeave", "Cloud & investor", "GPU cloud capacity"),
        ("TSM", "TSMC", "Chips", "Fabricates the advanced AI accelerators"),
        ("VRT", "Vertiv", "Data-center equipment", "Power and cooling systems (indirect)"),
        ("CEG", "Constellation Energy", "Energy", "Power for AI data centers (sector exposure)"),
    ],
    "NVDA": [
        ("TSM", "TSMC", "Chips", "Main foundry"),
        ("MU", "Micron", "Memory", "High-bandwidth memory supplier"),
        ("ASML", "ASML", "Chip equipment", "Lithography machines used by the foundry"),
        ("VRT", "Vertiv", "Data-center equipment", "Power and cooling for GPU racks"),
        ("SMCI", "Super Micro Computer", "Servers", "Builds GPU servers"),
        ("DELL", "Dell Technologies", "Servers", "Builds GPU servers"),
    ],
}


# ---------- Suggestions ----------
# The main companies another company tends to rely on. They are offered in the UI for you to
# tick; nothing is monitored until you do. Hand-written, so check them before relying on them.

def _s(symbol: str, name: str, category: str, why: str) -> tuple[str, str, str, str]:
    return (symbol, name, category, why)


TSMC = _s("TSM", "TSMC", "Chips", "Fabricates advanced chips")
NVIDIA = _s("NVDA", "Nvidia", "Chips", "GPUs for AI computing")
BROADCOM = _s("AVGO", "Broadcom", "Chips", "Networking and custom chips")
MICRON = _s("MU", "Micron", "Memory", "Memory and storage chips")
ASML = _s("ASML", "ASML", "Chip equipment", "Lithography machines")
AMAT = _s("AMAT", "Applied Materials", "Chip equipment", "Wafer fabrication tools")
LRCX = _s("LRCX", "Lam Research", "Chip equipment", "Etch and deposition tools")
AWS = _s("AMZN", "Amazon", "Cloud", "AWS cloud capacity")
AZURE = _s("MSFT", "Microsoft", "Cloud", "Azure cloud and business software")
GCLOUD = _s("GOOGL", "Alphabet", "Cloud", "Google Cloud capacity")
ARISTA = _s("ANET", "Arista Networks", "Networking", "Data-center networking")
VERTIV = _s("VRT", "Vertiv", "Data-center equipment", "Power and cooling")
CONSTELLATION = _s("CEG", "Constellation Energy", "Energy", "Electricity for data centers")
VISTRA = _s("VST", "Vistra", "Energy", "Electricity for data centers")
NEXTERA = _s("NEE", "NextEra Energy", "Energy", "Electricity supply")
EXXON = _s("XOM", "ExxonMobil", "Energy", "Fuel and petrochemical feedstock")
UPS = _s("UPS", "United Parcel Service", "Logistics", "Parcel delivery")

AI_LAB = [NVIDIA, AWS, AZURE, GCLOUD, BROADCOM, TSMC, VERTIV, CONSTELLATION, VISTRA]
CHIP_DESIGNER = [TSMC, ASML, MICRON, _s("ARM", "Arm", "Chip design", "Processor designs"),
                 _s("SNPS", "Synopsys", "Chip design", "Chip design software"), BROADCOM]
BIG_CLOUD = [NVIDIA, BROADCOM, TSMC, ARISTA, VERTIV, CONSTELLATION, VISTRA]

# Keyed by ticker, or by upper-case name for private companies.
BY_COMPANY = {
    "XAI": AI_LAB, "MISTRAL AI": AI_LAB, "PERPLEXITY": AI_LAB,
    "NVDA": CHIP_DESIGNER, "AMD": CHIP_DESIGNER,
    "AMZN": BIG_CLOUD + [UPS], "MSFT": BIG_CLOUD, "GOOGL": BIG_CLOUD, "GOOG": BIG_CLOUD,
    "META": BIG_CLOUD, "ORCL": BIG_CLOUD,
    "AAPL": [TSMC, BROADCOM, _s("QCOM", "Qualcomm", "Chips", "Modems"), MICRON,
             _s("GLW", "Corning", "Components", "Device glass"),
             _s("CRUS", "Cirrus Logic", "Components", "Audio chips")],
    "TSLA": [NVIDIA, _s("ALB", "Albemarle", "Materials", "Lithium for batteries"),
             _s("ON", "onsemi", "Chips", "Power semiconductors"),
             _s("PCRFY", "Panasonic", "Batteries", "Battery cells"), TSMC],
}

# Keyed by Yahoo industry, then sector, for companies not listed above.
BY_INDUSTRY = {
    "semiconductors": CHIP_DESIGNER,
    "semiconductor equipment materials": [TSMC, _s("ENTG", "Entegris", "Materials", "Process materials"),
                                          _s("LIN", "Linde", "Materials", "Industrial gases")],
    "software infrastructure": [AWS, AZURE, GCLOUD, NVIDIA],
    "software application": [AWS, AZURE, GCLOUD],
    "internet content information": BIG_CLOUD,
    "internet retail": [AWS, UPS, _s("FDX", "FedEx", "Logistics", "Delivery"),
                        _s("V", "Visa", "Payments", "Card payments")],
    "consumer electronics": [TSMC, BROADCOM, MICRON],
    "auto manufacturers": [_s("APTV", "Aptiv", "Components", "Vehicle electronics"),
                           _s("NXPI", "NXP", "Chips", "Automotive chips"),
                           _s("ALB", "Albemarle", "Materials", "Lithium for batteries"),
                           _s("NUE", "Nucor", "Materials", "Steel")],
    "computer hardware": [NVIDIA, _s("AMD", "AMD", "Chips", "Processors"),
                          _s("INTC", "Intel", "Chips", "Processors"), MICRON, TSMC],
}
BY_SECTOR = {
    "technology": [TSMC, AWS, AZURE, NVIDIA],
    "communication services": [AWS, GCLOUD, ARISTA],
    "consumer cyclical": [UPS, _s("V", "Visa", "Payments", "Card payments")],
    "consumer defensive": [UPS, _s("ADM", "Archer-Daniels-Midland", "Materials", "Crop ingredients"),
                           _s("IP", "International Paper", "Materials", "Packaging")],
    "energy": [_s("SLB", "SLB", "Services", "Oilfield services"),
               _s("HAL", "Halliburton", "Services", "Oilfield services"),
               _s("BKR", "Baker Hughes", "Equipment", "Oilfield equipment")],
    "utilities": [_s("GEV", "GE Vernova", "Equipment", "Turbines and grid gear"),
                  _s("ETN", "Eaton", "Equipment", "Electrical equipment"),
                  _s("CCJ", "Cameco", "Fuel", "Uranium"), _s("EQT", "EQT", "Fuel", "Natural gas")],
    "healthcare": [_s("TMO", "Thermo Fisher", "Equipment", "Lab equipment and supplies"),
                   _s("DHR", "Danaher", "Equipment", "Life-science tools"),
                   _s("MCK", "McKesson", "Distribution", "Drug distribution")],
    "industrials": [_s("NUE", "Nucor", "Materials", "Steel"),
                    _s("HON", "Honeywell", "Components", "Controls and parts"), EXXON],
    "financial services": [AWS, AZURE, _s("SPGI", "S&P Global", "Data", "Market data and ratings")],
    "basic materials": [EXXON, NEXTERA, _s("UNP", "Union Pacific", "Logistics", "Rail freight")],
    "real estate": [NEXTERA, _s("HD", "Home Depot", "Supplies", "Building materials")],
}


def _normal(text: str) -> str:
    return " ".join(re.findall(r"[a-z]+", text.lower()))


def suggestions(key: str, sector: str = "", industry: str = "") -> list[dict]:
    """Suggested dependencies for a company, most specific list first."""
    found = [link[:4] for link in SEED_DEPENDENCIES.get(key, [])] or (
        BY_COMPANY.get(key) or BY_INDUSTRY.get(_normal(industry))
        or BY_SECTOR.get(_normal(sector)) or [])
    return [{"symbol": symbol, "name": name, "category": category, "relationship": why}
            for symbol, name, category, why in found if symbol != key]
