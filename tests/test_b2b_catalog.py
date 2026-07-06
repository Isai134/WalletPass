import pytest

from app.b2b_catalog import PRODUCTS, PassStyle, UnknownProductError, get_product, product_options

EXPECTED_STYLES = {
    "datepass_invitation": PassStyle.boarding_pass,
    "datepass_completed": PassStyle.event_ticket,
    "pilates_membership": PassStyle.store_card,
    "pilates_class_pack": PassStyle.store_card,
    "gym_membership": PassStyle.store_card,
    "gym_day_pass": PassStyle.event_ticket,
    "wellness_package": PassStyle.store_card,
    "event_ticket": PassStyle.event_ticket,
    "coupon": PassStyle.coupon,
    "loyalty_card": PassStyle.store_card,
}


def test_catalog_contains_all_required_products():
    assert {product.product_id for product in PRODUCTS} == set(EXPECTED_STYLES)


@pytest.mark.parametrize("product_id,style", sorted(EXPECTED_STYLES.items()))
def test_each_product_maps_to_expected_pass_style(product_id, style):
    assert get_product(product_id).pass_style is style


def test_unknown_product_raises_instead_of_silent_fallback():
    with pytest.raises(UnknownProductError):
        get_product("yoga_retreat")
    with pytest.raises(UnknownProductError):
        get_product("")


def test_product_options_expose_catalog_metadata():
    options = product_options()
    assert len(options) == len(PRODUCTS)
    for option in options:
        assert {"product_id", "vertical", "display_name", "description", "pass_style"} <= set(option)


def test_visible_field_zones_fit_wallet_limits():
    # Wallet shows at most ~4 combined secondary+auxiliary fields per card
    for product in PRODUCTS:
        visible = [spec for spec in product.field_schema if spec.location in {"secondary", "auxiliary"}]
        assert len(visible) <= 4, product.product_id
        headers = [spec for spec in product.field_schema if spec.location == "header"]
        assert len(headers) <= 3, product.product_id


def test_every_product_has_terms_and_colors():
    for product in PRODUCTS:
        assert product.default_terms
        assert product.default_colors.background.startswith("rgb(")
        assert product.field_schema, product.product_id
        assert any(spec.required for spec in product.field_schema), product.product_id
