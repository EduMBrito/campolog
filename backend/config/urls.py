from django.contrib import admin
from django.urls import path, include
from accounts.views import CustomTokenObtainPairView
from rest_framework_simplejwt.views import TokenRefreshView
from core.views import health
from caderno.midia import servir_midia

urlpatterns = [
    path("health/", health, name="health"),
    # Anexos: só com assinatura válida, em qualquer ambiente.
    path("media/<path:nome>", servir_midia, name="midia"),
    path("admin/", admin.site.urls),
    path("api/token/", CustomTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path("api/token/refresh/", TokenRefreshView.as_view(), name="token_refresh"),
    path("api/", include("core.urls")),
]
