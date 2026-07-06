from __future__ import annotations

"""B2B Wallet pass product catalog.

Static definitions only: no AWS, no pass JSON building. Pass JSON assembly
lives in app.b2b_pass so the catalog stays a pure lookup table.
"""

from dataclasses import dataclass
from enum import Enum


# Wallet truncates long values on the card face; caps keep every zone legible
# on a 4.7" screen. Back fields scroll, so they stay generous.
LOCATION_VALUE_MAX = {"header": 14, "primary": 40, "secondary": 28, "auxiliary": 28, "back": 1000}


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


# Business verticals ship Spanish-first copy; the two romantic products keep
# the legacy English branding of the original DatePass.
# Header labels stay short: Wallet renders them next to the logo and truncates
# aggressively on smaller devices.
_PILATES_MEMBER_FIELDS = (
    FieldSpec("member_name", "MIEMBRO", "primary", required=True),
    FieldSpec("tier", "PLAN", "secondary"),
    FieldSpec("next_class", "PRÓXIMA CLASE", "secondary"),
    FieldSpec("expires", "VENCE", "auxiliary"),
    FieldSpec("member_since", "DESDE", "auxiliary"),
    FieldSpec("benefits", "BENEFICIOS", "back"),
    FieldSpec("terms", "TÉRMINOS", "back"),
)

_GYM_MEMBER_FIELDS = (
    FieldSpec("member_name", "MIEMBRO", "primary", required=True),
    FieldSpec("tier", "PLAN", "secondary"),
    FieldSpec("checkins", "CHECK-INS", "secondary"),
    FieldSpec("expires", "VENCE", "auxiliary"),
    FieldSpec("member_since", "DESDE", "auxiliary"),
    FieldSpec("benefits", "BENEFICIOS", "back"),
    FieldSpec("terms", "TÉRMINOS", "back"),
)

_CLASS_PACK_FIELDS = (
    FieldSpec("member_name", "MIEMBRO", "primary", required=True),
    FieldSpec("remaining", "CLASES", "header", required=True),
    FieldSpec("pack_size", "PAQUETE", "secondary"),
    FieldSpec("next_class", "PRÓXIMA CLASE", "secondary"),
    FieldSpec("expires", "VENCE", "auxiliary"),
    FieldSpec("terms", "TÉRMINOS", "back"),
)

_SESSION_PACK_FIELDS = (
    FieldSpec("member_name", "CLIENTE", "primary", required=True),
    FieldSpec("remaining", "SESIONES", "header", required=True),
    FieldSpec("treatment", "TRATAMIENTO", "secondary"),
    FieldSpec("next_appointment", "PRÓXIMA CITA", "secondary"),
    FieldSpec("expires", "VENCE", "auxiliary"),
    FieldSpec("benefits", "BENEFICIOS", "back"),
    FieldSpec("terms", "TÉRMINOS", "back"),
)

# eventTicket shows at most 4 combined secondary+auxiliary fields on the card;
# venue moves to the back so zone/seat stay visible.
_TICKET_FIELDS = (
    FieldSpec("event_name", "EVENTO", "primary", required=True),
    FieldSpec("attendee_name", "ASISTENTE", "secondary", required=True),
    FieldSpec("event_date", "FECHA", "secondary"),
    FieldSpec("zone", "ZONA", "auxiliary"),
    FieldSpec("seat", "ASIENTO", "auxiliary"),
    FieldSpec("venue", "LUGAR", "back"),
    FieldSpec("terms", "TÉRMINOS", "back"),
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
        display_name="Membresía de Pilates",
        description="Tarjeta de membresía recurrente para estudio de pilates.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(242, 236, 228)", "rgb(59, 50, 43)", "rgb(122, 90, 60)"),
        field_schema=_PILATES_MEMBER_FIELDS,
        default_terms="La membresía es personal e intransferible. Presenta este pase en recepción.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="pilates_class_pack",
        vertical="pilates",
        display_name="Paquete de Clases de Pilates",
        description="Paquete prepagado de clases con saldo de clases restantes.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(242, 236, 228)", "rgb(59, 50, 43)", "rgb(122, 90, 60)"),
        field_schema=_CLASS_PACK_FIELDS,
        default_terms="Las clases vencen en la fecha indicada. Presenta este pase al llegar.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="gym_membership",
        vertical="gym",
        display_name="Membresía de Gimnasio",
        description="Tarjeta de membresía para gimnasio o club deportivo.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(13, 17, 23)", "rgb(255, 255, 255)", "rgb(255, 92, 53)"),
        field_schema=_GYM_MEMBER_FIELDS,
        default_terms="La membresía es personal e intransferible. Presenta este pase en recepción.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="gym_day_pass",
        vertical="gym",
        display_name="Pase de Día de Gimnasio",
        description="Acceso de una sola visita al gimnasio.",
        pass_style=PassStyle.event_ticket,
        default_colors=ColorScheme("rgb(13, 17, 23)", "rgb(255, 255, 255)", "rgb(255, 92, 53)"),
        field_schema=(
            FieldSpec("member_name", "VISITANTE", "primary", required=True),
            FieldSpec("event_date", "VÁLIDO EL", "secondary", required=True),
            FieldSpec("venue", "UBICACIÓN", "auxiliary"),
            FieldSpec("terms", "TÉRMINOS", "back"),
        ),
        default_terms="Válido para una sola visita en la fecha indicada.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="wellness_package",
        vertical="wellness",
        display_name="Paquete de Bienestar",
        description="Paquete de spa, belleza o bienestar con saldo de sesiones.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(250, 246, 243)", "rgb(74, 60, 62)", "rgb(142, 96, 80)"),
        field_schema=_SESSION_PACK_FIELDS,
        default_terms="Las sesiones vencen en la fecha indicada. Reserva con anticipación para garantizar disponibilidad.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="event_ticket",
        vertical="events",
        display_name="Boleto de Evento",
        description="Boleto de admisión para un evento programado.",
        pass_style=PassStyle.event_ticket,
        default_colors=ColorScheme("rgb(10, 14, 26)", "rgb(255, 255, 255)", "rgb(212, 175, 119)"),
        field_schema=_TICKET_FIELDS,
        default_terms="El boleto admite a una persona. El acceso puede cerrarse una vez iniciado el evento.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="coupon",
        vertical="loyalty",
        display_name="Cupón",
        description="Cupón de descuento de un solo uso o por tiempo limitado.",
        pass_style=PassStyle.coupon,
        default_colors=ColorScheme("rgb(200, 16, 46)", "rgb(255, 255, 255)", "rgb(255, 214, 165)"),
        field_schema=(
            FieldSpec("offer", "OFERTA", "primary", required=True),
            FieldSpec("member_name", "PARA", "secondary"),
            FieldSpec("expires", "VENCE", "auxiliary"),
            FieldSpec("terms", "TÉRMINOS", "back"),
        ),
        default_terms="Una redención por cliente salvo que se indique lo contrario.",
        supports_expiration=True,
    ),
    PassProduct(
        product_id="loyalty_card",
        vertical="loyalty",
        display_name="Tarjeta de Lealtad",
        description="Tarjeta de lealtad por puntos o sellos.",
        pass_style=PassStyle.store_card,
        default_colors=ColorScheme("rgb(22, 33, 46)", "rgb(255, 255, 255)", "rgb(214, 178, 106)"),
        field_schema=(
            FieldSpec("member_name", "MIEMBRO", "primary", required=True),
            FieldSpec("balance", "PUNTOS", "header", required=True),
            FieldSpec("tier", "NIVEL", "secondary"),
            FieldSpec("terms", "TÉRMINOS", "back"),
        ),
        default_terms="Los puntos no tienen valor en efectivo y pueden vencer según las reglas del programa.",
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


def product_options() -> list[dict]:
    """Catalog metadata plus the form schema the create UI needs to render real fields."""
    return [
        {
            "product_id": product.product_id,
            "vertical": product.vertical,
            "display_name": product.display_name,
            "description": product.description,
            "pass_style": product.pass_style.value,
            "supports_barcode": product.supports_barcode,
            "supports_expiration": product.supports_expiration,
            "default_terms": product.default_terms,
            "fields": [
                {
                    "key": spec.key,
                    "label": spec.label,
                    "location": spec.location,
                    "required": spec.required,
                    "max_length": LOCATION_VALUE_MAX[spec.location],
                }
                for spec in product.field_schema
            ],
        }
        for product in PRODUCTS
    ]
