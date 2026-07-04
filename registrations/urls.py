from django.urls import path

from .views import RegistrationView

urlpatterns = [

    path(
        "registrations/",
        RegistrationView.as_view(),
        name="registrations"
    )

]