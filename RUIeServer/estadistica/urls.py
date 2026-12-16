from django.urls import path
from . import views

urlpatterns = [
     path('', views.estadistica, name="estadistica"),
     path('buscar/', views.busqueda, name="busqueda"),
     path('reincidencia/', views.reincidencia, name="reincidente"),

#    Consultas en ajax
     path('buscar_rescate/', views.buscar_reincidente_ajax, name='buscar_rescate'),
     path('reincidentes_dia/', views.reincidentes_xdia_ajax, name='reincidencia'),
     path('reincidentes_fechas/', views.reincidentes_xfechas_ajax, name='reincidenciaFechas'),

     # Resumen y gráficas de rescates por oficina
     path('rescates/resumen/', views.rescates_resumen, name='rescates_resumen'),
     path('rescates/resumen/api/', views.api_rescates_resumen, name='api_rescates_resumen'),
     path('rescates/resumen/exportar/', views.exportar_rescates_reincidencia, name='exportar_rescates_reincidencia'),
]