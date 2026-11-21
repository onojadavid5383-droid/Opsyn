# ============================================================
# OPSYN — app/modules/infrastructure/retirement.py   (chunk 6.2, DC-3: retire)
# The legacy registry (infrastructure_sites / _nodes / _routes, infra_ports, infra_subscribers, the legacy monitoring
# configs and alert rules) is read-only history. The live network (net_assets / net_cables / net_ports) is the one
# record of the network. Migration 0138 refuses writes in the database; these routes refuse them first, with 410 and
# where to go instead. A route naming a record still looks the record up for the caller's tenant first, so another
# tenant's id stays "not found".
# ============================================================

from fastapi import HTTPException, status

WHERE = {
    "sites":       "Record sites as live network assets (POPs, cabinets) on the network map.",
    "nodes":       "Record equipment as live network assets on the network map.",
    "routes":      "Record cables as live network cables on the network map.",
    "ports":       "Ports are recorded on live network assets; capacity is on each asset's Capacity section.",
    "monitoring":  "Capacity monitoring of the live network is planned with the virtual cabinet (section 5).",
    "alert-rules": "Capacity alert rules for the live network are planned with the virtual cabinet (section 5).",
}


def retired(what: str) -> HTTPException:
    return HTTPException(status.HTTP_410_GONE, {
        "code": "LEGACY_RETIRED",
        "message": f"The legacy {what.replace('-', ' ')} register is retired and read-only. {WHERE[what]}",
    })
