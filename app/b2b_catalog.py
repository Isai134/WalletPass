from __future__ import annotations

"""B2B Wallet pass product catalog.

Static definitions only: no AWS, no pass JSON building. Pass JSON assembly
lives in app.b2b_pass so the catalog stays a pure lookup table.
"""

from dataclasses import dataclass
from enum import Enum


class PassStyle(str, Enum):
    boarding_pass = "boardingPass"
    event_ticket = "eventTicket"
    store_card = "storeCard"
    coupon = "coupon"
    generic = "generic"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    location: str  # header | primary | secondary | auxiliary | back
    required: bool = False


@dataclass(frozen=True)
class ColorScheme:
    background: str
    foreground: str
    label: str


@dataclass(frozen=True)
class PassProduct:
    product_id: str
    vertical: str
    display_name: str
    description: str
    pass_style: PassStyle
    default_colors: ColorScheme
    field_schema: tuple[FieldSpec, ...]
    default_terms: str
    supports_barcode: bool = True
    supports_expiration: bool = False
    supports_photo_assets: bool = False


_MEMBER_FIELDS = (
    FieldSpec("member_name", "MEMBER", "primary", required=True),
    FieldSpec("tier", "PLAN", "secondary"),
    FieldSpec("member_since", "SINCE", "secondary"),
    FieldSpec("expires", "EXPIRES", "auxiliary"),
    FieldSpec("terms", "TERMS", "back"),
)

_PACK_FIELDS = (
    FieldSpec("member_name", "MEMBER", "primary", required=True),
    FieldSpec("remaining", "CLASSES LEFT", "header", required=True),
    FieldSpec("pack_size", "PACK", "secondary"),
    FieldSpec("expires", "EXPIRES", "auxiliary"),
    FieldSpec("terms", "TERMS", "back"),
)

_TICKET_FIELDS = (
    FieldSpec("event_name", "EVENT", "primary", required=True),
    FieldSpec("attendee_name", "ATTENDEE", "secondary", required=True),
    FieldSpec("event_date", "DATE", "secondary"),
    FieldSpec("venue", "VENUE", "auxiliary"),
    FieldSpec("seat", "SEAT", "auxiliary"),
    FieldSpec("terms", "TERMS", "back"),
)


PRODUCTS: tuple[PassProduct, ...] = (
    PassProduct(
        product_id="datepass_invitation",
        vertical="romantic",
        display_name="DatePass Invitation",
        description="Romantic date invitation styled as a boarding pass.",
        pass_style=PassStyle.boarding_pass,
        default_colors=ColorScheme("rgb(24, 27, 35)", "rgb(255, 255, 255)", "rgb(255, 202, 190)"),
        field_schema=(
            FieldSpec("recipient_name", "PASSENGER", "secondary", required=True),
            FieldSpec("event_date", "DEPARTURE", "secondary", required=True),
            FieldSpec("place", "PLACE", "back", required=True),
            FieldSpec("message", "MESSAGE", "back"),
        ),
        default_terms="A private invitation. Share it only with its intended passenger.",
        supports_expiration=False,
    ),
    PassProduct(
        product_id="datepass_completed",
        vertical="romantic",
        display_name="DatePass Completed",
        description="Commemorative memory pass for a completed date.",
        pass_style=PassStyle.event_ticket,
        default_colors=ColorScheme("rgb(48, 31, 76)", "rgb(255, 255, 255)", "rgb(230, 202, 255)"),
        field_schema=(
            FieldSpec("title", "DATEPASS", "primary", required=True),
            FieldSpec("couple", "FOR", "secondary", required=True),
            FieldSpec("event_date", "DATE", "secondary"),
            FieldSpec("place", "PLACE", "auxiliary"),
            FieldSpec("story", "MEMORY", "back"),
        ),
        default_terms="A private commemorative pass saved as an Apple Wallet memory.",
        supports_photo_assets=True,
    ),
    PassProduct(
        product_id="pilates_membership",
        vertical="pilates",
        display_name="Pilates Membership",
        description="Recurring pilates studio membership card.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(43, 45, 66)", "rgb(255, 255, 255)", "rgb(190, 227, 219)"),
        field_schema=_MEMBER_FIELDS,
        default_terms="Membership is personal and non-transferable. Present this pass at check-in.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="pilates_class_pack",
        vertical="pilates",
        display_name="Pilates Class Pack",
        description="Prepaid pack of pilates classes with remaining-class balance.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(43, 45, 66)", "rgb(255, 255, 255)", "rgb(190, 227, 219)"),
        field_schema=_PACK_FIELDS,
        default_terms="Classes expire on the date shown. Present this pass at check-in.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="gym_membership",
        vertical="gym",
        display_name="Gym Membership",
        description="Gym or fitness club membership card.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(20, 33, 61)", "rgb(255, 255, 255)", "rgb(252, 163, 17)"),
        field_schema=_MEMBER_FIELDS,
        default_terms="Membership is personal and non-transferable. Present this pass at check-in.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="gym_day_pass",
        vertical="gym",
        display_name="Gym Day Pass",
        description="Single-visit gym access pass.",
        pass_style=PassStyle.event_ticket,
        default_colors=ColorScheme("rgb(20, 33, 61)", "rgb(255, 255, 255)", "rgb(252, 163, 17)"),
        field_schema=(
            FieldSpec("member_name", "GUEST", "primary", required=True),
            FieldSpec("event_date", "VALID ON", "secondary", required=True),
            FieldSpec("venue", "LOCATION", "auxiliary"),
            FieldSpec("terms", "TERMS", "back"),
        ),
        default_terms="Valid for a single visit on the date shown.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="wellness_package",
        vertical="wellness",
        display_name="Wellness Package",
        description="Spa, beauty or wellness studio package with session balance.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(72, 61, 63)", "rgb(255, 250, 245)", "rgb(255, 205, 178)"),
        field_schema=_PACK_FIELDS,
        default_terms="Sessions expire on the date shown. Book ahead to guarantee availability.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="event_ticket",
        vertical="events",
        display_name="Event Ticket",
        description="Admission ticket for a scheduled event.",
        pass_style=PassStyle.event_ticket,
        default_colors=ColorScheme("rgb(16, 24, 32)", "rgb(255, 255, 255)", "rgb(148, 210, 189)"),
        field_schema=_TICKET_FIELDS,
        default_terms="Ticket admits one. Doors may close after the event starts.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="coupon",
        vertical="loyalty",
        display_name="Coupon",
        description="Single-use or limited-time discount coupon.",
        pass_style=PassStyle.coupon,
        default_colors=ColorScheme("rgb(88, 24, 69)", "rgb(255, 255, 255)", "rgb(255, 195, 160)"),
        field_schema=(
            FieldSpec("offer", "OFFER", "primary", required=True),
            FieldSpec("member_name", "FOR", "secondary"),
            FieldSpec("expires", "EXPIRES", "auxiliary"),
            FieldSpec("terms", "TERMS", "back"),
        ),
        default_terms="One redemption per customer unless stated otherwise.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="loyalty_card",
        vertical="loyalty",
        display_name="Loyalty Card",
        description="Points or stamps loyalty card.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(27, 38, 44)", "rgb(255, 255, 255)", "rgb(178, 235, 242)"),
        field_schema=(
            FieldSpec("member_name", "MEMBER", "primary", required=True),
            FieldSpec("balance", "POINTS", "header", required=True),
            FieldSpec("tier", "TIER", "secondary"),
            FieldSpec("terms", "TERMS", "back"),
        ),
        default_terms="Points have no cash value and may expire per program rules.",
    ),
)

_PRODUCT_INDEX = {product.product_id: product for product in PRODUCTS}


class UnknownProductError(ValueError):
    pass


def get_product(product_id: str) -> PassProduct:
    """Strict lookup: unknown products raise instead of silently falling back."""
    product = _PRODUCT_INDEX.get((product_id or "").strip())
    if product is None:
        raise UnknownProductError(f"Unknown product_id: {product_id!r}")
    return product


def product_options() -> list[dict[str, str]]:
    return [
        {
            "product_id": product.product_id,
            "vertical": product.vertical,
            "display_name": product.display_name,
            "description": product.description,
            "pass_style": product.pass_style.value,
        }
        for product in PRODUCTS
    ]
