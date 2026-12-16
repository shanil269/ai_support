"""Packaged fictional content: orders and the approved policy source IDs.

DATA_DIR points at the data folder (the repository's data/ by default; the Lambda
package will carry a copy, milestone 08). Content is read-only.
"""

import json
import os
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from app.contracts import Language, OrderLookupResponse


def data_dir() -> Path:
    configured = os.environ.get("DATA_DIR")
    return Path(configured) if configured else Path(__file__).resolve().parents[3] / "data"


def _load(relative: str) -> Any:
    return json.loads((data_dir() / relative).read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Orders:
    raw: dict[str, Any]

    def lookup(self, order_id: str, code: str, language: Language) -> OrderLookupResponse | None:
        """Both fields must match; anything else is the same generic miss."""
        for order in self.raw["orders"]:
            if order["order_id"] == order_id and order["verification_code"] == code:
                return self._approved(order, language)
        return None

    def exists(self, order_id: str) -> bool:
        return any(o["order_id"] == order_id for o in self.raw["orders"])

    def _approved(self, order: dict[str, Any], language: Language) -> OrderLookupResponse:
        update = order["last_tracking_update"]
        return OrderLookupResponse.model_validate(
            {
                "order_id": order["order_id"],
                "status": order["status"],
                "region": self.raw["regions"][order["region"]][language],
                "order_date": order["order_date"],
                "shipped_date": order["shipped_date"],
                "delivered_date": order["delivered_date"],
                "delivery_estimate": order["delivery_estimate"],
                "tracking_number": order["tracking_number"],
                "last_tracking_update": (
                    {"date": update["date"], "event": update["event"][language]} if update else None
                ),
                "items": [
                    {
                        "sku": item["sku"],
                        "name": item["name"][language],
                        "quantity": item["quantity"],
                        "unit_price_yen": item["unit_price_yen"],
                    }
                    for item in order["items"]
                ],
                "total_yen": order["total_yen"],
            }
        )


@cache
def orders() -> Orders:
    return Orders(_load("orders/orders.json"))


@cache
def source_ids(language: Language) -> frozenset[str]:
    return frozenset(p["source_id"] for p in _load(f"knowledge/policies.{language}.json"))
