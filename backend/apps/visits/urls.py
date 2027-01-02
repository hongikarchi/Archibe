from django.urls import path

from .views import VisitCountView

urlpatterns = [
    path('visits/', VisitCountView.as_view(), name='visit-count'),
]
