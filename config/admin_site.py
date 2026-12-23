from urllib.parse import unquote, urlsplit

from django.contrib.admin.apps import AdminConfig
from django.contrib.auth.decorators import login_not_required
from django.urls import Resolver404, resolve, reverse
from unfold.sites import UnfoldAdminSite


class SurnovaAdminConfig(AdminConfig):
    default_site = "config.admin_site.SurnovaAdminSite"


class SurnovaAdminSite(UnfoldAdminSite):
    @login_not_required
    def login(self, request, extra_context=None):
        response = super().login(request, extra_context)
        if request.method != "POST" or response.status_code != 302:
            return response

        # Django already checks the redirect host. Require a real Admin page as well.
        urlconf = getattr(request, "urlconf", None)
        try:
            destination = resolve(unquote(urlsplit(response.url).path), urlconf=urlconf)
        except (Resolver404, ValueError):
            destination = None
        if (
            destination is None
            or destination.namespace != self.name
            or not destination.url_name
            or destination.url_name in {"login", "logout", "autocomplete", "jsi18n", "search"}
        ):
            response["Location"] = reverse("admin:index", current_app=self.name, urlconf=urlconf)
        return response
