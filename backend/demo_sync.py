"""
The sync chain, run against the mock CMMS with nothing saved:
fetch over HTTP -> map to our schema -> score each asset.
"""
import time

from .adapter_faciliworks import build_asset_map, fetch_all_fw, map_work_order

MOCK_KEY = "demo"


def run_demo_sync(base_url: str) -> dict:
    steps = []
    clock = time.perf_counter()

    def step(name, detail):
        nonlocal clock
        now = time.perf_counter()
        steps.append({"name": name, "detail": detail, "ms": round((now - clock) * 1000)})
        clock = now

    assets, cms, pms = (fetch_all_fw(f"v1/{kind}", MOCK_KEY, base_url, trusted=True)
                        for kind in ("assets", "cm", "pm"))
    step("Fetch from CMMS", f"{len(assets)} assets, {len(cms)} corrective and {len(pms)} preventive records")

    asset_map = build_asset_map(assets)
    names = {asset_map.get(a.get("equipmentMasterID")): a.get("description") for a in assets}
    mapped = [map_work_order(w, asset_map, kind) for kind, records in (("Corrective", cms), ("Preventive", pms))
              for w in records]
    rows = list({r["work_order_id"]: r for r in mapped if r}.values())
    step("Map to work orders", f"{len(rows)} work orders, {len(mapped) - len(rows)} skipped or duplicate")

    import pandas as pd
    from .predictive_analytics import optimize_pm_schedules, predict_asset_failures

    frame = pd.DataFrame(rows)
    predictions = predict_asset_failures(frame)
    step("Score failure risk", f"{len(predictions)} assets scored")
    suggestions = optimize_pm_schedules(frame)
    step("Review PM schedules", f"{len(suggestions)} schedule suggestions")

    counts = predictions["risk_level"].value_counts()
    return {
        "steps": steps,
        "risk": {level: int(counts.get(level, 0)) for level in ("CRITICAL", "HIGH", "MEDIUM", "LOW")},
        "top": [{"asset_id": names.get(r["asset_id"]) or r["asset_id"], "risk_level": r["risk_level"],
                 "probability": float(r["failure_probability"])}
                for r in predictions.head(5).to_dict("records")],
        "saved": False,
    }
