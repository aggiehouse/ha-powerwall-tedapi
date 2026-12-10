"""Experimental read-only Powerwall 2 thermal telemetry."""
from __future__ import annotations

import json
import math
from typing import Any

FAN_SIGNALS = {
    "fan_duty": "THC_LOG_PW_2_0_FanDuty",
    "fan_feedback": "THC_LOG_PW_2_0_FanFeedback",
    "fan2_duty": "THC_LOG_PW_2_0_Fan2Duty",
    "fan2_feedback": "THC_LOG_PW_2_0_Fan2Feedback",
    "fan_current": "THC_LOG_PW_2_0_FanCurrent",
}
CELL_SIGNALS = {
    "cell_temp_min": "POD_MinCellTemp",
    "cell_temp_max": "POD_MaxCellTemp",
}


def numeric(value: Any) -> float | None:
    """Preserve zero and reject invalid readings."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value) if math.isfinite(value) else None


def extract_thermal(payload: dict) -> dict[str, dict[str, float | None]]:
    """Use the library's strict package-to-module pairing."""
    from pypowerwall.tedapi import (  # noqa: PLC0415
        _msa_family,
        _msa_signals,
        _pw2_msa_module_pairing,
    )

    msa = payload.get("components", {}).get("msa") or []
    thc = payload.get("esCan", {}).get("bus", {}).get("THC") or []
    serials = [t["packageSerialNumber"] for t in thc
               if t.get("packageSerialNumber") and not t.get("MIA")]
    pairs = _pw2_msa_module_pairing(msa, serials)
    controllers = {c["serialNumber"]: c for c in msa
                   if c.get("serialNumber") and _msa_family(c) == "THC"}
    pods = {c["serialNumber"]: c for c in msa
            if c.get("serialNumber") and _msa_family(c) == "POD"}
    result = {}
    for serial in serials:
        fan = _msa_signals(controllers.get(serial, {}), "THC_")
        module = pairs.get(serial, {}).get("serialNumber")
        cell = _msa_signals(pods.get(module, {}), "POD_")
        result[serial] = {
            **{key: numeric(fan.get(signal)) for key, signal in FAN_SIGNALS.items()},
            **{key: numeric(cell.get(signal)) for key, signal in CELL_SIGNALS.items()},
        }
    return result


def read_thermal(pw: Any) -> dict[str, dict[str, float | None]]:
    """Request seven extra signals on the extensible legacy query only."""
    from pypowerwall.tedapi import TEDAPIApiVersion, QueryRole, tedapi_pb2  # noqa: PLC0415

    ted = getattr(pw, "tedapi", None)
    if ted is None or ted.tedapi_api_version != TEDAPIApiVersion.V2024_06:
        return {}
    request = tedapi_pb2.Message()
    request.ParseFromString(ted._build_request(QueryRole.DEVICE_CONTROLLER_FULL))
    variables = json.loads(request.message.payload.send.b.value)
    variables["msaSignals"] = list(dict.fromkeys([
        *variables["msaSignals"], *FAN_SIGNALS.values(), *CELL_SIGNALS.values(),
    ]))
    request.message.payload.send.b.value = json.dumps(variables)
    response = ted._post_tedapi(request.SerializeToString())
    if response is None:
        return {}
    payload = ted._decode_json(ted._parse_response(response))
    return extract_thermal(payload) if isinstance(payload, dict) else {}
