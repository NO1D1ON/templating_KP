from django.urls import path
from . import views

urlpatterns = [
    path('', views.index, name='index'), # Halaman utama
    path('api/presets', views.get_presets, name='get_presets'),
    path('api/generate', views.generate_document, name='generate_document'),
]