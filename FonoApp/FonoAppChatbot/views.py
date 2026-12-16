from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import status
from rest_framework.decorators import api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from FonoAppAdministracion.models import FonoApp_Administracion
from FonoAppChatbot.models import (
    FonoApp_Chatbot_Autorizado,
    FonoApp_Chatbot_Configuracion,
    FonoApp_Chatbot_Nodo,
)
from FonoAppChatbot.permisos import EsSuperAdmin, PuedeGestionarChatbot, puede_gestionar_chatbot
from FonoAppChatbot.serializer import (
    FonoApp_Chatbot_AutorizadoSerializer,
    FonoApp_Chatbot_AutorizarSerializer,
    FonoApp_Chatbot_ConfiguracionSerializer,
    FonoApp_Chatbot_MoverSerializer,
    FonoApp_Chatbot_NodoAdminSerializer,
    FonoApp_Chatbot_NodoEntradaSerializer,
    FonoApp_Chatbot_NodoPublicoSerializer,
    limites_del_arbol,
)
from FonoAppFunciones.authentication import CustomJWTAuthentication


def _detalle(error):
    return error.message_dict if hasattr(error, 'message_dict') else {'error': error.messages}


def _nodo_o_404(codigo):
    nodo = FonoApp_Chatbot_Nodo.objects.por_codigo(codigo)
    if nodo is None:
        return None, Response({'error': 'Opción no encontrada'}, status=status.HTTP_404_NOT_FOUND)
    return nodo, None


def _arbol_admin():
    configuracion = FonoApp_Chatbot_Configuracion.objects.obtener()
    return {
        'configuracion': FonoApp_Chatbot_ConfiguracionSerializer(configuracion).data,
        'limites': limites_del_arbol(),
        'opciones': FonoApp_Chatbot_NodoAdminSerializer(
            FonoApp_Chatbot_Nodo.objects.arbol(solo_activos=False), many=True
        ).data,
    }


# =========================================================================
# PÚBLICO (portal cliente)
# =========================================================================

@api_view(['GET'])
@authentication_classes([])
@permission_classes([AllowAny])
def chatbot_arbol_publico(request):
    """Árbol activo completo en una sola respuesta: el widget navega sin volver a llamar."""
    try:
        configuracion = FonoApp_Chatbot_Configuracion.objects.obtener()
        if not configuracion.activo:
            return Response({'activo': False, 'titulo': configuracion.titulo, 'opciones': []})
        return Response({
            'activo': True,
            'titulo': configuracion.titulo,
            'mensaje_bienvenida': configuracion.mensaje_bienvenida,
            'mensaje_sin_respuesta': configuracion.mensaje_sin_respuesta,
            'opciones': FonoApp_Chatbot_NodoPublicoSerializer(
                FonoApp_Chatbot_Nodo.objects.arbol(solo_activos=True), many=True
            ).data,
        })
    except Exception:
        return Response({'error': 'No se pudo cargar el asistente'}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


# =========================================================================
# GESTIÓN (panel)
# =========================================================================

@api_view(['GET'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([IsAuthenticated])
def chatbot_permisos(request):
    """Qué puede hacer la sesión actual: el panel lo usa para mostrar u ocultar la sección."""
    return Response({
        'puede_gestionar': puede_gestionar_chatbot(request.user),
        'puede_autorizar': bool(request.user.is_superuser),
    })


@api_view(['GET'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_arbol_admin(request):
    return Response(_arbol_admin())


@api_view(['POST'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_nodo_crear(request):
    entrada = FonoApp_Chatbot_NodoEntradaSerializer(data=request.data, context={'creando': True})
    if not entrada.is_valid():
        return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)
    datos = dict(entrada.validated_data)
    padre = datos.pop('padre', None)
    datos.pop('estado', None)
    try:
        nodo = FonoApp_Chatbot_Nodo.objects.crear(request.user, padre=padre, **datos)
    except DjangoValidationError as error:
        return Response(_detalle(error), status=status.HTTP_400_BAD_REQUEST)
    return Response(FonoApp_Chatbot_NodoAdminSerializer(nodo).data, status=status.HTTP_201_CREATED)


@api_view(['PATCH'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_nodo_editar(request, codigo):
    nodo, error = _nodo_o_404(codigo)
    if error:
        return error
    entrada = FonoApp_Chatbot_NodoEntradaSerializer(
        data=request.data, partial=True, context={'enlace_actual': nodo.enlace},
    )
    if not entrada.is_valid():
        return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)
    datos = dict(entrada.validated_data)
    cambiar_padre = 'padre' in datos
    padre = datos.pop('padre', None)
    try:
        nodo = FonoApp_Chatbot_Nodo.objects.editar(nodo, request.user, cambiar_padre=cambiar_padre, padre=padre, **datos)
    except DjangoValidationError as error:
        return Response(_detalle(error), status=status.HTTP_400_BAD_REQUEST)
    return Response(FonoApp_Chatbot_NodoAdminSerializer(nodo).data)


@api_view(['PATCH'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_nodo_mover(request, codigo):
    nodo, error = _nodo_o_404(codigo)
    if error:
        return error
    entrada = FonoApp_Chatbot_MoverSerializer(data=request.data)
    if not entrada.is_valid():
        return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)
    FonoApp_Chatbot_Nodo.objects.mover(nodo, entrada.validated_data['direccion'], request.user)
    return Response(_arbol_admin())


@api_view(['DELETE'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_nodo_eliminar(request, codigo):
    """Baja lógica (oculta la rama). Con ?definitivo=true borra una opción ya inactiva y su rama."""
    nodo, error = _nodo_o_404(codigo)
    if error:
        return error
    if request.query_params.get('definitivo', '').lower() == 'true':
        try:
            FonoApp_Chatbot_Nodo.objects.eliminar_definitivo(nodo)
        except DjangoValidationError as error_validacion:
            return Response(_detalle(error_validacion), status=status.HTTP_400_BAD_REQUEST)
        return Response({'mensaje': 'Opción eliminada definitivamente'})
    FonoApp_Chatbot_Nodo.objects.desactivar(nodo, request.user)
    return Response({'mensaje': 'Opción desactivada: ya no se muestra en el portal'})


@api_view(['GET', 'PATCH'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([PuedeGestionarChatbot])
def chatbot_configuracion(request):
    configuracion = FonoApp_Chatbot_Configuracion.objects.obtener()
    if request.method == 'GET':
        return Response(FonoApp_Chatbot_ConfiguracionSerializer(configuracion).data)

    entrada = FonoApp_Chatbot_ConfiguracionSerializer(configuracion, data=request.data, partial=True)
    if not entrada.is_valid():
        return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)
    configuracion = FonoApp_Chatbot_Configuracion.objects.actualizar(request.user, **entrada.validated_data)
    return Response(FonoApp_Chatbot_ConfiguracionSerializer(configuracion).data)


# =========================================================================
# USUARIOS AUTORIZADOS (solo SuperAdmin)
# =========================================================================

@api_view(['GET'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([EsSuperAdmin])
def chatbot_autorizados_listar(request):
    autorizados = FonoApp_Chatbot_Autorizado.objects.con_detalles()
    return Response(FonoApp_Chatbot_AutorizadoSerializer(autorizados, many=True).data)


@api_view(['POST'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([EsSuperAdmin])
def chatbot_autorizado_agregar(request):
    entrada = FonoApp_Chatbot_AutorizarSerializer(data=request.data)
    if not entrada.is_valid():
        return Response(entrada.errors, status=status.HTTP_400_BAD_REQUEST)
    usuario = FonoApp_Administracion.objects.filter(rut=entrada.validated_data['rut'].strip()).first()
    if usuario is None:
        return Response({'error': 'Usuario no encontrado', 'rut': ['No existe un usuario con ese RUT.']},
                        status=status.HTTP_404_NOT_FOUND)
    try:
        autorizado = FonoApp_Chatbot_Autorizado.objects.autorizar(usuario, request.user)
    except DjangoValidationError as error:
        return Response(_detalle(error), status=status.HTTP_400_BAD_REQUEST)
    return Response(FonoApp_Chatbot_AutorizadoSerializer(autorizado).data, status=status.HTTP_201_CREATED)


@api_view(['DELETE'])
@authentication_classes([CustomJWTAuthentication])
@permission_classes([EsSuperAdmin])
def chatbot_autorizado_quitar(request, rut):
    usuario = FonoApp_Administracion.objects.filter(rut=rut).first()
    if usuario is None or not FonoApp_Chatbot_Autorizado.objects.revocar(usuario):
        return Response({'error': 'Ese usuario no tenía autorización'}, status=status.HTTP_404_NOT_FOUND)
    return Response({'mensaje': 'Autorización revocada'})
