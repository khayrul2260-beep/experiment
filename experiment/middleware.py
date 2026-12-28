
from django.shortcuts import render

class Custom405Middleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)

        if response.status_code == 405:
            allow_header = response.get("Allow")

            response = render(
                request,
                "errors/405.html",
                status=405,
            )

            if allow_header:
                response["Allow"] = allow_header

        return response


from django.conf import settings

class MaintenanceModeMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        maintenance_mode = getattr(
            settings,
            "MAINTENANCE_MODE",
            False,
        )

        if maintenance_mode:
            is_admin = (
                request.path.startswith("/admin/")
                or request.path.startswith("/static/")
                or request.path.startswith("/media/")
            )

            if not is_admin:
                from django.shortcuts import render

                return render(
                    request,
                    "errors/503.html",
                    status=503,
                )

        return self.get_response(request)

class AdminAccessMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.path == "/admin" or request.path.startswith("/admin/"):
            user = request.user

            if not user.is_authenticated or not user.is_staff:
                return render(
                    request,
                    "errors/403.html",
                    status=403,
                )

        return self.get_response(request)
