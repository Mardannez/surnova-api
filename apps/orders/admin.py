from django.contrib import admin, messages
from django.contrib.admin.utils import quote, unquote
from django.core.exceptions import PermissionDenied
from django.db.models import F
from django.http import Http404
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.views.decorators.http import require_POST, require_safe
from rest_framework.exceptions import APIException
from unfold.admin import ModelAdmin, TabularInline

from .models import Order, OrderAddress, OrderItem, OrderStatusHistory
from .services.order_status_service import transition_order
from .services.whatsapp_confirmation import build_confirmation, shipping_address


class ReadOnlyInline(TabularInline):
    extra = 0
    can_delete = False
    classes = ["collapse"]

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields]

    def has_add_permission(self, request, obj=None):
        return False


class ItemInline(ReadOnlyInline):
    model = OrderItem
    verbose_name_plural = "Detalle histórico de productos"


class AddressInline(ReadOnlyInline):
    model = OrderAddress
    verbose_name_plural = "Direcciones registradas"


class HistoryInline(ReadOnlyInline):
    model = OrderStatusHistory
    verbose_name_plural = "Historial completo del pedido"


def status_action(new_status):
    @admin.action(description=f"Cambiar a {Order.Status(new_status).label}", permissions=["change"])
    def action(modeladmin, request, queryset):
        for order in queryset.order_by("pk"):
            try:
                transition_order(
                    order_id=order.pk,
                    new_status=new_status,
                    actor=request.user,
                    notes="Acción de Django Admin",
                )
            except APIException as exc:
                modeladmin.message_user(
                    request, f"{order.public_number}: {exc.detail}", level=messages.ERROR
                )

    action.__name__ = f"set_{new_status.lower()}"
    return action


@admin.register(Order)
class OrderAdmin(ModelAdmin):
    list_display = ["public_number", "user", "status_badge", "total", "created_at"]
    search_fields = ["public_number", "user__email", "items__sku_snapshot"]
    list_filter = ["status", "created_at"]
    inlines = [ItemInline, AddressInline, HistoryInline]
    actions = [status_action(s) for s in Order.Status.values if s != "PENDING"]
    exclude = ["idempotency_key", "request_fingerprint"]
    change_form_template = "admin/orders/order/change_form.html"
    change_list_template = "admin/orders/order/change_list.html"
    list_filter_submit = True
    list_fullwidth = True
    fieldsets = (
        ("Notas del pedido", {"fields": ("notes",)}),
        (
            "Información de auditoría",
            {"fields": ("id", "created_at", "updated_at"), "classes": ("collapse",)},
        ),
    )

    def get_queryset(self, request):
        return (
            super()
            .get_queryset(request)
            .select_related("user")
            .prefetch_related("items", "addresses", "status_history")
        )

    def get_urls(self):
        return [
            path(
                "<path:object_id>/confirm/",
                self.admin_site.admin_view(require_POST(self.confirm_order)),
                name="orders_order_confirm",
            ),
            path(
                "<path:object_id>/whatsapp-confirmation/",
                self.admin_site.admin_view(require_safe(self.whatsapp_confirmation)),
                name="orders_order_whatsapp_confirmation",
            )
        ] + super().get_urls()

    def confirm_order(self, request, object_id):
        order = self.get_object(request, unquote(object_id))
        if order is None:
            raise Http404
        if not self.has_change_permission(request, order):
            raise PermissionDenied
        try:
            transition_order(
                order_id=order.pk,
                new_status=Order.Status.CONFIRMED,
                actor=request.user,
                notes="Confirmación desde la ficha del pedido",
            )
        except APIException as exc:
            self.message_user(request, str(exc.detail), level=messages.ERROR)
        else:
            self.message_user(request, "Pedido confirmado.", level=messages.SUCCESS)
        return redirect(
            reverse(
                "admin:orders_order_change",
                args=[quote(order.pk)],
                current_app=self.admin_site.name,
            )
        )

    def whatsapp_confirmation(self, request, object_id):
        order = self.get_object(request, unquote(object_id))
        if order is None:
            if not self.has_change_permission(request):
                raise PermissionDenied
            raise Http404
        if not self.has_change_permission(request, order):
            raise PermissionDenied

        request.current_app = self.admin_site.name
        return TemplateResponse(
            request,
            "admin/orders/order/whatsapp_confirmation.html",
            {
                **self.admin_site.each_context(request),
                "opts": self.model._meta,
                "title": "Preparar confirmación por WhatsApp",
                "order": order,
                "order_url": reverse(
                    "admin:orders_order_change",
                    args=[quote(order.pk)],
                    current_app=self.admin_site.name,
                ),
                **build_confirmation(order),
            },
        )

    @admin.display(description="Estado", ordering="status")
    def status_badge(self, obj):
        tones = {
            "PENDING": "warning",
            "CONFIRMED": "info",
            "PROCESSING": "info",
            "SHIPPED": "info",
            "DELIVERED": "success",
            "CANCELLED": "danger",
            "REFUNDED": "neutral",
        }
        return format_html(
            '<span class="sn-badge sn-badge-{}">{}</span>',
            tones.get(obj.status, "neutral"),
            obj.get_status_display(),
        )

    def render_change_form(self, request, context, add=False, change=False, form_url="", obj=None):
        if obj:
            context.update(
                {
                    "show_save": False,
                    "show_save_and_continue": False,
                    "show_save_and_add_another": False,
                }
            )
            context.update(
                {
                    "surnova_order": obj,
                    "surnova_shipping_address": shipping_address(obj),
                    "surnova_order_badge": self.status_badge(obj),
                }
            )
            if not obj.discount_total:
                comparable_items = obj.items.filter(
                    variant__price=F("unit_price"),
                    variant__compare_at_price__gt=F("unit_price"),
                ).select_related("variant")
                context["reference_savings"] = sum(
                    (item.variant.compare_at_price - item.unit_price) * item.quantity
                    for item in comparable_items
                )
            if self.has_change_permission(request, obj):
                if obj.status == Order.Status.PENDING:
                    context["confirm_order_url"] = reverse(
                        "admin:orders_order_confirm",
                        args=[quote(obj.pk)],
                        current_app=self.admin_site.name,
                    )
                context["whatsapp_confirmation_url"] = reverse(
                    "admin:orders_order_whatsapp_confirmation",
                    args=[quote(obj.pk)],
                    current_app=self.admin_site.name,
                )
        return super().render_change_form(request, context, add, change, form_url, obj)

    def get_readonly_fields(self, request, obj=None):
        return [f.name for f in self.model._meta.fields if f.name not in self.exclude]

    def has_add_permission(self, request):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(OrderStatusHistory)
class HistoryAdmin(ModelAdmin):
    list_display = ["order", "previous_status", "new_status", "changed_by", "created_at"]
    search_fields = ["order__public_number"]
    list_filter = ["new_status"]
    readonly_fields = [f.name for f in OrderStatusHistory._meta.fields]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
