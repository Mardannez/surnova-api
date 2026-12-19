from rest_framework import serializers

from .models import Brand, Category, MainPromotion, Product, ProductImage, ProductVariant


class CategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name", "slug", "description", "image"]


class BrandSerializer(serializers.ModelSerializer):
    class Meta:
        model = Brand
        fields = ["id", "name", "slug"]


class VariantSerializer(serializers.ModelSerializer):
    availability = serializers.ChoiceField(
        choices=["Disponible", "Agotado", "Bajo pedido"], read_only=True
    )

    class Meta:
        model = ProductVariant
        fields = ["id", "sku", "name", "price", "compare_at_price", "attributes", "availability"]


class ImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductImage
        fields = ["id", "variant", "image", "alt_text", "sort_order", "is_primary"]


class ProductSerializer(serializers.ModelSerializer):
    category = CategorySerializer(read_only=True)
    brand = BrandSerializer(read_only=True)
    variants = VariantSerializer(many=True, read_only=True)
    images = ImageSerializer(many=True, read_only=True)
    price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "category",
            "brand",
            "name",
            "slug",
            "short_description",
            "description",
            "featured",
            "price",
            "variants",
            "images",
            "created_at",
        ]


class MainPromotionSerializer(serializers.ModelSerializer):
    brand = BrandSerializer(source="variant.product.brand", read_only=True)
    category = CategorySerializer(source="variant.product.category", read_only=True)
    product_id = serializers.UUIDField(source="variant.product_id", read_only=True)
    product_model = serializers.CharField(source="variant.product.name", read_only=True)
    product_slug = serializers.CharField(source="variant.product.slug", read_only=True)
    variant_id = serializers.UUIDField(read_only=True)
    variant_name = serializers.CharField(source="variant.name", read_only=True)
    sku = serializers.CharField(source="variant.sku", read_only=True)
    regular_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    promotional_price = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    discount_percentage = serializers.DecimalField(max_digits=5, decimal_places=2, read_only=True)
    savings = serializers.DecimalField(max_digits=12, decimal_places=2, read_only=True)
    currency = serializers.CharField(read_only=True, default="HNL")

    class Meta:
        model = MainPromotion
        fields = [
            "id",
            "name",
            "caption",
            "category",
            "brand",
            "product_id",
            "product_model",
            "product_slug",
            "variant_id",
            "variant_name",
            "sku",
            "regular_price",
            "promotional_price",
            "discount_percentage",
            "savings",
            "currency",
            "image",
            "image_alt",
            "badge_text",
            "primary_button_text",
            "primary_button_url",
            "secondary_button_text",
            "secondary_button_url",
            "shipping_text",
            "sort_order",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
