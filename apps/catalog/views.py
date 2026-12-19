import django_filters
from django.db.models import Exists, Min, OuterRef, Prefetch, Q
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.utils import OpenApiExample, extend_schema, extend_schema_view
from rest_framework import filters, mixins, viewsets
from rest_framework.permissions import AllowAny

from .models import Brand, Category, MainPromotion, Product, ProductImage, ProductVariant
from .serializers import (
    BrandSerializer,
    CategorySerializer,
    MainPromotionSerializer,
    ProductSerializer,
)


@extend_schema(tags=["Catálogo público"], auth=[])
@extend_schema_view(
    list=extend_schema(summary="[Público] Listar categorías"),
    retrieve=extend_schema(summary="[Público] Consultar categoría"),
)
class CategoryViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Category.objects.filter(is_active=True)
    serializer_class = CategorySerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"


@extend_schema(tags=["Catálogo público"], auth=[])
@extend_schema_view(list=extend_schema(summary="[Público] Listar marcas"))
class BrandViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    queryset = Brand.objects.filter(is_active=True)
    serializer_class = BrandSerializer
    permission_classes = [AllowAny]


class ProductFilter(django_filters.FilterSet):
    category = django_filters.CharFilter(field_name="category__slug")
    brand = django_filters.CharFilter(field_name="brand__slug")
    min_price = django_filters.NumberFilter(field_name="price", lookup_expr="gte")
    max_price = django_filters.NumberFilter(field_name="price", lookup_expr="lte")

    class Meta:
        model = Product
        fields = ["category", "brand", "featured"]


class ProductSearchFilter(filters.SearchFilter):
    def filter_queryset(self, request, queryset, view):
        for term in self.get_search_terms(request):
            active_sku = ProductVariant.objects.filter(
                product_id=OuterRef("pk"), is_active=True, sku__icontains=term
            )
            queryset = queryset.filter(
                Q(name__icontains=term)
                | Q(short_description__icontains=term)
                | Q(description__icontains=term)
                | Q(Exists(active_sku))
            )
        return queryset


@extend_schema(tags=["Catálogo público"], auth=[])
@extend_schema_view(
    list=extend_schema(summary="[Público] Listar y buscar productos"),
    retrieve=extend_schema(summary="[Público] Consultar producto"),
)
class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProductSerializer
    permission_classes = [AllowAny]
    lookup_field = "slug"
    filter_backends = [DjangoFilterBackend, ProductSearchFilter, filters.OrderingFilter]
    filterset_class = ProductFilter
    search_fields = ["name", "short_description", "description", "variants__sku"]
    ordering_fields = ["price", "name", "created_at"]
    ordering = ["-created_at", "id"]

    def get_queryset(self):
        return (
            Product.objects.filter(is_active=True, category__is_active=True)
            .filter(Q(brand__isnull=True) | Q(brand__is_active=True))
            .annotate(price=Min("variants__price", filter=Q(variants__is_active=True)))
            .filter(price__isnull=False)
            .select_related("category", "brand")
            .prefetch_related(
                Prefetch(
                    "variants",
                    queryset=ProductVariant.objects.filter(is_active=True).select_related(
                        "inventory"
                    ),
                ),
                Prefetch(
                    "images",
                    queryset=ProductImage.objects.filter(
                        Q(variant__isnull=True) | Q(variant__is_active=True)
                    ),
                ),
            )
        )


@extend_schema(tags=["Catálogo público"], auth=[])
@extend_schema_view(
    list=extend_schema(
        summary="[Público] Listar promociones principales del carrusel",
        description="Devuelve promociones activas ordenadas por sort_order. Los precios provienen de la variante: compare_at_price o price como precio regular, price como precio promocional. El porcentaje tiene dos decimales; el cliente puede redondearlo para mostrar una etiqueta como -11%. Solo incluye productos, categorías, marcas y variantes activos.",
    ),
    retrieve=extend_schema(
        summary="[Público] Consultar promoción principal",
        examples=[
            OpenApiExample(
                "Banner de laptop",
                response_only=True,
                value={
                    "id": "123e4567-e89b-42d3-a456-426614174000",
                    "name": "Potencia sin límites",
                    "caption": "Trabaja, crea y juega con la laptop perfecta para ti.",
                    "brand": {
                        "id": "123e4567-e89b-42d3-a456-426614174001",
                        "name": "Lenovo",
                        "slug": "lenovo",
                    },
                    "product_model": "Lenovo LOQ 15 Gaming",
                    "regular_price": "32000.00",
                    "promotional_price": "28500.00",
                    "discount_percentage": "10.94",
                    "savings": "3500.00",
                    "currency": "HNL",
                    "image": "https://example.com/media/promotions/lenovo-loq-15.webp",
                    "image_alt": "Laptop Lenovo LOQ 15 Gaming",
                    "badge_text": "MÁS VENDIDO",
                    "primary_button_text": "Ver laptops",
                    "primary_button_url": "/products?category=laptops",
                    "secondary_button_text": "Todas las ofertas",
                    "secondary_button_url": "/offers",
                    "shipping_text": "Todo Honduras",
                    "sort_order": 0,
                },
            )
        ],
    ),
)
class MainPromotionViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = MainPromotionSerializer
    permission_classes = [AllowAny]
    lookup_value_regex = (
        r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
    )

    def get_queryset(self):
        return (
            MainPromotion.objects.filter(
                is_active=True,
                variant__is_active=True,
                variant__product__is_active=True,
                variant__product__category__is_active=True,
            )
            .filter(
                Q(variant__product__brand__isnull=True) | Q(variant__product__brand__is_active=True)
            )
            .exclude(image="")
            .select_related("variant__product__category", "variant__product__brand")
        )
