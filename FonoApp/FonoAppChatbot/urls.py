from django.urls import path

from FonoAppChatbot import views

# Todas cuelgan de /api/chatbot/ (ver FonoApp/urls.py).
urlpatterns = [
    # MÉTODO: GET | URL: /api/chatbot/arbol/ | Acceso: público (portal cliente)
    # RESPUESTA: {activo, titulo, mensaje_bienvenida, mensaje_sin_respuesta,
    #             opciones: [{codigo, pregunta, respuesta, enlace, texto_enlace, opciones: [...]}]}
    # Solo opciones activas; si el chatbot está desactivado: {activo: false, opciones: []}.
    path('arbol/', views.chatbot_arbol_publico, name='chatbot-arbol'),

    # MÉTODO: GET | URL: /api/chatbot/gestion/permisos/ | Requiere: Bearer
    # RESPUESTA: {puede_gestionar, puede_autorizar}
    path('gestion/permisos/', views.chatbot_permisos, name='chatbot-permisos'),

    # MÉTODO: GET | URL: /api/chatbot/gestion/arbol/
    # Requiere: Bearer (Admin, SuperAdmin o usuario autorizado)
    # RESPUESTA: {configuracion, limites, opciones (incluye inactivas, con orden y estado)}
    path('gestion/arbol/', views.chatbot_arbol_admin, name='chatbot-arbol-admin'),

    # MÉTODO: POST | URL: /api/chatbot/gestion/nodos/crear/
    # BODY: {padre: <codigo>|null, pregunta, respuesta?, enlace?, texto_enlace?}
    # Queda al final de sus hermanas. 400 si supera 5 niveles o 12 opciones por nivel.
    path('gestion/nodos/crear/', views.chatbot_nodo_crear, name='chatbot-nodo-crear'),

    # MÉTODO: PATCH | URL: /api/chatbot/gestion/nodos/<codigo>/editar/
    # BODY (parcial): {pregunta, respuesta, enlace, texto_enlace, estado, padre}
    # Cambiar 'padre' mueve la opción con toda su rama (valida ciclos y límites).
    path('gestion/nodos/<uuid:codigo>/editar/', views.chatbot_nodo_editar, name='chatbot-nodo-editar'),

    # MÉTODO: PATCH | URL: /api/chatbot/gestion/nodos/<codigo>/mover/
    # BODY: {direccion: "subir"|"bajar"} | RESPUESTA: el árbol de gestión actualizado
    path('gestion/nodos/<uuid:codigo>/mover/', views.chatbot_nodo_mover, name='chatbot-nodo-mover'),

    # MÉTODO: DELETE | URL: /api/chatbot/gestion/nodos/<codigo>/eliminar/[?definitivo=true]
    # Sin parámetro: baja lógica (la rama deja de verse). Definitivo: solo si ya está inactiva.
    path('gestion/nodos/<uuid:codigo>/eliminar/', views.chatbot_nodo_eliminar, name='chatbot-nodo-eliminar'),

    # MÉTODO: GET | PATCH | URL: /api/chatbot/gestion/configuracion/
    # BODY (PATCH, parcial): {titulo, mensaje_bienvenida, mensaje_sin_respuesta, activo}
    path('gestion/configuracion/', views.chatbot_configuracion, name='chatbot-configuracion'),

    # Usuarios con rol 'Usuario' autorizados a configurar el chatbot. Solo SuperAdmin.
    # GET    /api/chatbot/gestion/autorizados/
    # POST   /api/chatbot/gestion/autorizados/agregar/   BODY: {rut}
    # DELETE /api/chatbot/gestion/autorizados/<rut>/quitar/
    path('gestion/autorizados/', views.chatbot_autorizados_listar, name='chatbot-autorizados'),
    path('gestion/autorizados/agregar/', views.chatbot_autorizado_agregar, name='chatbot-autorizado-agregar'),
    path('gestion/autorizados/<str:rut>/quitar/', views.chatbot_autorizado_quitar, name='chatbot-autorizado-quitar'),
]
