from decimal import Decimal
from io import BytesIO
from uuid import uuid4

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError, transaction
from PIL import Image

from apps.catalog.models import MainPromotion
from apps.catalog.validators import validate_promotion_link

pytestmark = pytest.mark.django_db


def banner_image():
    content = BytesIO()
    Image.new("RGB", (16, 9), color="#16213E").save(content, format="PNG")
    return SimpleUploadedFile(
        f"banner-{uuid4().hex}.png", content.getvalue(), content_type="image/png"
    )


@pytest.fixture
def promotion_factory(variant_factory, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path

    def create(*, variant=None, **kwargs):
        return MainPromotion.objects.create(
            variant=variant
            or variant_factory(
                price="28500.00",
                compare_at_price=Decimal("32000.00"),
                product_name="Lenovo LOQ 15 Gaming",
            ),
            name=kwargs.pop("name", "Potencia sin límites"),
            caption=kwargs.pop("caption", "Trabaja, crea y juega con la laptop perfecta para ti."),
            image=kwargs.pop("image", banner_image()),
            **kwargs,
        )

    return create


def test_carousel_returns_complete_banner_and_real_variant_prices(api, promotion_factory):
    promotion = promotion_factory(
        image_alt="Laptop para gaming",
        badge_text="MÁS VENDIDO",
        shipping_text="Todo Honduras",
        primary_button_text="Ver laptops",
        primary_button_url="/products?category=laptops",
        secondary_button_text="Todas las ofertas",
        secondary_button_url="/offers",
    )
    response = api.get("/api/v1/main-promotions/")
    assert response.status_code == 200 and response.json()["count"] == 1
    data = response.json()["results"][0]
    assert data["id"] == str(promotion.pk)
    assert data["name"] == promotion.name and data["caption"] == promotion.caption
    assert data["brand"]["name"] == "SURNOVA"
    assert data["product_model"] == "Lenovo LOQ 15 Gaming"
    assert data["product_id"] == str(promotion.variant.product_id)
    assert data["variant_id"] == str(promotion.variant_id) and data["sku"] == promotion.variant.sku
    assert data["regular_price"] == "32000.00" and data["promotional_price"] == "28500.00"
    assert data["discount_percentage"] == "10.94" and data["savings"] == "3500.00"
    assert data["currency"] == "HNL" and data["category"]["slug"] == "ropa"
    assert data["image"].startswith("http://testserver/media/promotions/")
    assert data["image_alt"] == promotion.image_alt
    for field in (
        "badge_text",
        "shipping_text",
        "primary_button_text",
        "primary_button_url",
        "secondary_button_text",
        "secondary_button_url",
    ):
        assert data[field] == getattr(promotion, field)
    assert api.get(f"/api/v1/main-promotions/{promotion.pk}/").json() == data

    variant = promotion.variant
    variant.price = Decimal("28000.00")
    variant.save()
    updated = api.get(f"/api/v1/main-promotions/{promotion.pk}/").json()
    assert updated["promotional_price"] == "28000.00" and updated["discount_percentage"] == "12.50"


def test_carousel_order_and_pagination(api, promotion_factory):
    last = promotion_factory(sort_order=20)
    first = promotion_factory(sort_order=0)
    middle = promotion_factory(sort_order=5)
    promotion_factory(is_active=False, sort_order=0)
    response = api.get("/api/v1/main-promotions/")
    assert [row["id"] for row in response.json()["results"]] == [
        str(first.pk),
        str(middle.pk),
        str(last.pk),
    ]
    page = api.get("/api/v1/main-promotions/?page_size=1")
    assert page.json()["count"] == 3 and len(page.json()["results"]) == 1
    assert page.json()["next"]


@pytest.mark.parametrize("target", ["promotion", "variant", "product", "category", "brand"])
def test_inactive_catalog_entities_hide_promotions(api, promotion_factory, target):
    promotion = promotion_factory()
    variant = promotion.variant
    obj = {
        "promotion": promotion,
        "variant": variant,
        "product": variant.product,
        "category": variant.product.category,
        "brand": variant.product.brand,
    }[target]
    obj.is_active = False
    obj.save()
    assert api.get("/api/v1/main-promotions/").json()["count"] == 0
    assert api.get(f"/api/v1/main-promotions/{promotion.pk}/").status_code == 404


def test_missing_compare_price_and_optional_brand(api, promotion_factory, variant_factory):
    variant = variant_factory(price="150.00")
    variant.product.brand = None
    variant.product.save()
    promotion = promotion_factory(variant=variant)
    data = api.get(f"/api/v1/main-promotions/{promotion.pk}/").json()
    assert data["regular_price"] == data["promotional_price"] == "150.00"
    assert data["savings"] == data["discount_percentage"] == "0.00"
    assert data["brand"] is None


def test_carousel_has_bounded_queries(api, promotion_factory, django_assert_num_queries):
    for _ in range(5):
        promotion_factory()
    with django_assert_num_queries(2):
        response = api.get("/api/v1/main-promotions/")
    assert len(response.json()["results"]) == 5


def test_public_promotion_api_is_read_only(api, user, admin_user, promotion_factory):
    promotion = promotion_factory()
    for identity in (None, user, admin_user):
        api.force_authenticate(identity)
        assert api.post("/api/v1/main-promotions/", {}, format="json").status_code == 405
        assert (
            api.patch(
                f"/api/v1/main-promotions/{promotion.pk}/", {"name": "Changed"}, format="json"
            ).status_code
            == 405
        )
        assert api.delete(f"/api/v1/main-promotions/{promotion.pk}/").status_code == 405


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "//evil.example/path",
        "/\\evil.example/path",
        "data:text/html,test",
        "https://example.com/with space",
        "https://user:secret@example.com/path",
    ],
)
def test_unsafe_button_links_are_rejected(url):
    with pytest.raises(ValidationError):
        validate_promotion_link(url)


def test_link_validation_and_required_button_pairs(promotion_factory):
    validate_promotion_link("/products?category=laptops")
    validate_promotion_link("https://example.com/products")
    promotion = promotion_factory()
    promotion.primary_button_text = "Ver laptops"
    with pytest.raises(ValidationError):
        promotion.save()
    promotion.primary_button_url = "/laptops"
    promotion.full_clean()
    promotion.image = ""
    with pytest.raises(ValidationError):
        promotion.save()


def test_admin_can_save_banner_and_customer_cannot(
    client, admin_user, user, variant, settings, tmp_path
):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(user)
    assert client.get("/admin/catalog/mainpromotion/").status_code == 302
    client.force_login(admin_user)
    response = client.post(
        "/admin/catalog/mainpromotion/add/",
        {
            "name": "Potencia sin límites",
            "caption": "Laptop para crear y jugar.",
            "variant": str(variant.pk),
            "image": banner_image(),
            "image_alt": "Laptop",
            "badge_text": "MÁS VENDIDO",
            "shipping_text": "Todo Honduras",
            "primary_button_text": "Ver producto",
            "primary_button_url": "/products/laptop",
            "secondary_button_text": "Ofertas",
            "secondary_button_url": "/offers",
            "sort_order": 0,
            "is_active": "on",
            "_save": "Guardar",
        },
    )
    assert response.status_code == 302
    promotion = MainPromotion.objects.get(name="Potencia sin límites")
    assert promotion.image.size > 0 and promotion.variant == variant
    assert client.get("/admin/catalog/mainpromotion/").status_code == 200
    detail = client.get(f"/admin/catalog/mainpromotion/{promotion.pk}/change/")
    assert detail.status_code == 200 and b'name="regular_price"' not in detail.content
    assert b'name="promotional_price"' not in detail.content
    user.is_staff = True
    user.save()
    client.force_login(user)
    assert (
        client.post("/admin/catalog/mainpromotion/add/", {"name": "Forbidden"}).status_code == 403
    )
    assert MainPromotion.objects.count() == 1


def test_database_prevents_missing_banner_image(promotion_factory):
    promotion = promotion_factory()
    with pytest.raises(IntegrityError), transaction.atomic():
        MainPromotion.objects.filter(pk=promotion.pk).update(image="")


def test_admin_rejects_invalid_images(client, admin_user, variant, settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path
    client.force_login(admin_user)
    response = client.post(
        "/admin/catalog/mainpromotion/add/",
        {
            "name": "Invalid",
            "caption": "Invalid image",
            "variant": str(variant.pk),
            "image": SimpleUploadedFile("fake.png", b"not an image", content_type="image/png"),
            "sort_order": 0,
            "is_active": "on",
            "_save": "Guardar",
        },
    )
    assert response.status_code == 200 and not MainPromotion.objects.exists()
