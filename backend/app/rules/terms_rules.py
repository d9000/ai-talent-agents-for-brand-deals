import hashlib
import json
from typing import Any

from app.entities.deal import DealTerms


def canonical_terms(terms: DealTerms) -> dict[str, Any]:
    canonical: dict[str, Any] = {
        "deliverables": [
            {
                "kind": item.kind.value,
                "quantity": item.quantity,
                "unit_price": str(item.unit_price) if item.unit_price is not None else None,
            }
            for item in terms.deliverables
        ],
        "usage_days": terms.usage_days,
        "exclusivity_days": terms.exclusivity_days,
        "payment_terms_days": terms.payment_terms_days,
        "categories": sorted(category.strip().lower() for category in terms.categories),
        "formats": sorted(value.strip().lower() for value in terms.formats),
    }
    if terms.launch_within_days is not None:
        canonical["launch_within_days"] = terms.launch_within_days
    if terms.usage_unlimited:
        canonical["usage_unlimited"] = True
    if terms.talking_points:
        canonical["talking_points"] = sorted(
            point.strip().lower() for point in terms.talking_points
        )
    return canonical


def terms_hash(terms: DealTerms) -> str:
    canonical = json.dumps(
        canonical_terms(terms),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()
