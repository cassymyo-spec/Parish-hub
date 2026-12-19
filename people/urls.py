from .views import RESOURCES

app_name = "people"

urlpatterns = [u for r in RESOURCES for u in r.urls()]
