from django.urls import path
from . import views

urlpatterns = [
     path('', views.dashboard, name="dashboard"),
     path('datos/', views.mostrarData, name="mostrar"),
     path('editar/<int:pk>', views.editarData, name="editar"),
     path('agregar/<int:year>/<int:month>/<int:day>/', views.agregarData, name="agregar_registro_fecha"),
     path('datos/fecha', views.datos_fecha, name="datos_por_fecha"),
     path('datos/inadmitidos', views.datos_inadmitidos, name="datos_inadmitidos"),
     path('datos/fechas', views.datos_fechas, name="datos_por_fechas"),
     path('datos/eliminarM', views.eliminar_registros, name="eliminar_varios_registros"),
     path('datos/corregirM', views.corregir_registros_masivo, name="corregir_registros_masivo"),
     path('datos/<int:year>/<int:month>/<int:day>/', views.tabla_registros, name='tabla_registros_fecha'),


     path('edoFuerza', views.edoFuerza, name="pagina_pruebas_edoFuerza"),
     path('edoFuerza/editarEdoFuerza/<int:id_edo_fuerza>', views.editar_estado_fuerza, name='editar_estado_fuerza'),
     path('edoFuerza/eliminarEdoFuerza/<int:id_edo_fuerza>', views.eliminarEdoFuerza, name='eliminar_estado_fuerza'),
     path('edoFuerza/anadirPunto', views.agregar_punto, name='agregar_punto'),

     path('puntosI', views.puntosI, name="paginaPuntosI"),
     path('puntosI/anadirPuntoInternacion', views.agregar_puntoInternacion, name='agregar_puntoInternacion'),
     path('puntosI/editarPuntoI/<int:id_puntoI>', views.editar_puntoInternacion, name='editar_puntoI'),
     path('puntosI/eliminarPuntoI/<int:id_puntoI>', views.eliminarPuntoI, name='eliminar_PuntoI'),

     path('usuarios', views.Usuarios, name="pagina_pruebas_usuarios"),
     path('usuarios/editarUsuario/<int:id_usuario>', views.editar_usuario, name='editar_usuario'),
     path('usuarios/anadirUsuario', views.agregar_usuario, name='agregar_usuario'),
     path('usuarios/eliminarUsuario/<int:id_usuario>', views.eliminarUsuario, name='eliminar_usuario'),

     # Usuarios Panel (Django User + usuarioL)
     path('usuarios-panel/', views.usuarios_panel, name="usuarios_panel"),
     path('usuarios-panel/anadir/', views.agregar_usuario_panel, name='agregar_usuario_panel'),
     path('usuarios-panel/editar/<int:id_usuario>/', views.editar_usuario_panel, name='editar_usuario_panel'),
     path('usuarios-panel/eliminar/<int:id_usuario>/', views.eliminar_usuario_panel, name='eliminar_usuario_panel'),

     # Rutas de corrección masiva para puntos estratégicos y oficinas (Solo Superusuarios)
     path('correccion/', views.correccion_puntos, name='correccion_puntos'),
     path('correccion/ejecutar/', views.ejecutar_correccion, name='ejecutar_correccion'),
     path('correccion/ejecutar_oficina/', views.ejecutar_unificacion_oficinas, name='ejecutar_unificacion_oficinas'),

     # Módulo Mexicanos
     path('mexicanos/', views.mexicanos, name="mexicanos"),
     path('mexicanos/config/agregar/', views.mexicanos_config_agregar, name="mexicanos_config_agregar"),
     path('mexicanos/config/editar/<int:pk>/', views.mexicanos_config_editar, name="mexicanos_config_editar"),
     path('mexicanos/config/eliminar/<int:pk>/', views.mexicanos_config_eliminar, name="mexicanos_config_eliminar"),
     path('mexicanos/config/mover/<int:pk>/', views.mexicanos_config_mover, name="mexicanos_config_mover"),
     path('mexicanos/cargar/', views.mexicanos_cargar_excel, name="mexicanos_cargar_excel"),
]

