"""The integration's own brand images, and Home Assistant serving them."""

from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from PIL import Image
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.smart_tv.const import DOMAIN

BRAND = Path(__file__).parent.parent / "custom_components" / DOMAIN / "brand"

# The icons home-assistant/brands specifies, each square at exactly this size.
# Logos are optional: without one, Home Assistant shows the icon in its place.
ICONS = {
    "icon.png": 256,
    "icon@2x.png": 512,
    "dark_icon.png": 256,
    "dark_icon@2x.png": 512,
}


@pytest.mark.parametrize(("image", "side"), ICONS.items())
def test_icon_follows_the_brands_rules(image: str, side: int) -> None:
    """Each icon is a square, trimmed PNG with a transparent background."""
    with Image.open(BRAND / image) as png:
        assert png.format == "PNG"
        assert png.size == (side, side)
        rgba = png.convert("RGBA")
        assert rgba.getbbox() == (0, 0, side, side), "not trimmed"
        assert rgba.getchannel("A").getextrema()[0] == 0, "no transparent pixels"


def test_brand_holds_only_known_images() -> None:
    """Nothing in brand/ is an image Home Assistant would not look for."""
    assert {path.name for path in BRAND.iterdir()} == set(ICONS)


@pytest.mark.parametrize("image", ICONS)
async def test_home_assistant_serves_image(
    hass: HomeAssistant, hass_client: ClientSessionGenerator, image: str
) -> None:
    """Home Assistant serves each icon from brand/, not a fallback."""
    assert await async_setup_component(hass, "brands", {})
    client = await hass_client()

    response = await client.get(f"/api/brands/integration/{DOMAIN}/{image}")

    assert response.status == 200
    assert await response.read() == (BRAND / image).read_bytes()
