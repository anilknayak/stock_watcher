"""Starter dependency maps.

Hand-written from publicly reported supplier, cloud, investor and power relationships.
They are not complete or live: check them and edit them in the UI.
Format: parent key -> [(symbol, name, category, relationship)]
"""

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
