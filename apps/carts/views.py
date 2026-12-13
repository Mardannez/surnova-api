from django.db import transaction
from drf_spectacular.utils import OpenApiParameter, extend_schema, extend_schema_view
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.examples import CART_EXAMPLES

from .models import Cart
from .serializers import AddItemSerializer, CartSerializer, UpdateItemSerializer
from .services import cart_service

CART_HEADER = OpenApiParameter(
    "X-Cart-Token",
    str,
    OpenApiParameter.HEADER,
    description=(
        "Token del carrito anónimo obtenido del header de respuesta. No es un JWT. "
        "Guárdalo y reenvíalo para conservar el mismo carrito. "
        "Con JWT, enviarlo permite adoptar el carrito anónimo."
    ),
)

CART_ACCESS_DESCRIPTION = (
    "Acceso público con JWT opcional. Sin JWT, utiliza X-Cart-Token para identificar "
    "el carrito del visitante; la respuesta devuelve ese header. Con Authorization: "
    "Bearer <access_token>, utiliza el carrito del cliente. Enviar ambos permite adoptar "
    "el carrito anónimo; si el cliente ya tiene otro carrito con artículos devuelve 409."
)


def cart_response(cart, status=200):
    cart = Cart.objects.prefetch_related("items__variant__product").get(pk=cart.pk)
    response = Response(CartSerializer(cart).data, status=status)
    if cart.session_key:
        response["X-Cart-Token"] = cart_service.token_for(cart)
    return response


@extend_schema(tags=["Carrito"], description=CART_ACCESS_DESCRIPTION)
@extend_schema_view(
    get=extend_schema(
        summary="[Público / JWT opcional] Consultar o iniciar carrito",
        responses=CartSerializer,
        parameters=[CART_HEADER],
    )
)
class CartView(APIView):
    permission_classes = [AllowAny]

    @transaction.atomic
    def get(self, request):
        return cart_response(
            cart_service.get_cart(user=request.user, token=request.headers.get("X-Cart-Token"))
        )


@extend_schema(tags=["Carrito"], description=CART_ACCESS_DESCRIPTION)
class CartItemsView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="[Público / JWT opcional] Agregar artículo al carrito",
        request=AddItemSerializer,
        responses={201: CartSerializer},
        parameters=[CART_HEADER],
        examples=CART_EXAMPLES,
    )
    def post(self, request):
        serializer = AddItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return cart_response(
            cart_service.add_item(
                user=request.user,
                token=request.headers.get("X-Cart-Token"),
                variant_id=data["variant"],
                quantity=data["quantity"],
            ),
            status=201,
        )


@extend_schema(tags=["Carrito"], description=CART_ACCESS_DESCRIPTION)
class CartItemView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="[Público / JWT opcional] Cambiar cantidad del artículo",
        request=UpdateItemSerializer,
        responses=CartSerializer,
        parameters=[CART_HEADER],
    )
    def patch(self, request, id):
        serializer = UpdateItemSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return cart_response(
            cart_service.update_item(
                user=request.user,
                token=request.headers.get("X-Cart-Token"),
                item_id=id,
                quantity=serializer.validated_data["quantity"],
            )
        )

    @extend_schema(
        summary="[Público / JWT opcional] Quitar artículo del carrito",
        responses=CartSerializer,
        parameters=[CART_HEADER],
    )
    def delete(self, request, id):
        return cart_response(
            cart_service.update_item(
                user=request.user,
                token=request.headers.get("X-Cart-Token"),
                item_id=id,
                delete=True,
            )
        )


@extend_schema(tags=["Carrito"], description=CART_ACCESS_DESCRIPTION)
class CartClearView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        summary="[Público / JWT opcional] Vaciar carrito",
        responses=CartSerializer,
        parameters=[CART_HEADER],
    )
    def delete(self, request):
        return cart_response(
            cart_service.clear_cart(user=request.user, token=request.headers.get("X-Cart-Token"))
        )
