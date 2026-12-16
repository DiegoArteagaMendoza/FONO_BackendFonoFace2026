import re

from rest_framework import serializers

from FonoAppChatbot.limites import LARGO_MAXIMO_PREGUNTA, OPCIONES_MAXIMAS_POR_NIVEL, PROFUNDIDAD_MAXIMA
from FonoAppChatbot.models import (
    FonoApp_Chatbot_Autorizado,
    FonoApp_Chatbot_Configuracion,
    FonoApp_Chatbot_Nodo,
)

_RE_ENLACE = re.compile(r'^(/[\w\-/#?=&.%]*|https?://[^\s]+)$')


# =========================================================
# ÁRBOL (salida). Los hijos vienen precargados por
# FonoApp_Chatbot_Nodo_Queryset.arbol() en 'hijos_ordenados'.
# =========================================================

class FonoApp_Chatbot_NodoPublicoSerializer(serializers.ModelSerializer):
    """Lo que recibe el portal cliente: solo lo necesario para conversar."""
    opciones = serializers.SerializerMethodField()

    class Meta:
        model = FonoApp_Chatbot_Nodo
        fields = ['codigo', 'pregunta', 'respuesta', 'enlace', 'texto_enlace', 'opciones']
        read_only_fields = fields

    def get_opciones(self, nodo):
        return type(self)(getattr(nodo, 'hijos_ordenados', []), many=True, context=self.context).data


class FonoApp_Chatbot_NodoAdminSerializer(FonoApp_Chatbot_NodoPublicoSerializer):
    """El panel ve además estado, orden y auditoría (incluye las ramas inactivas)."""
    actualizado_por_nombre = serializers.SerializerMethodField()

    class Meta(FonoApp_Chatbot_NodoPublicoSerializer.Meta):
        fields = FonoApp_Chatbot_NodoPublicoSerializer.Meta.fields + [
            'orden', 'estado', 'fecha_creacion', 'fecha_actualizacion', 'actualizado_por_nombre',
        ]
        read_only_fields = fields

    def get_actualizado_por_nombre(self, nodo):
        return nodo.actualizado_por.nombre if nodo.actualizado_por else None


# =========================================================
# NODOS (entrada)
# =========================================================

class FonoApp_Chatbot_NodoEntradaSerializer(serializers.Serializer):
    """
    Crear y editar. 'padre' es el código (UUID) de la opción de la que cuelga;
    null o ausente = opción raíz. En edición todo es opcional.
    """
    padre = serializers.UUIDField(required=False, allow_null=True)
    pregunta = serializers.CharField(max_length=LARGO_MAXIMO_PREGUNTA, required=False)
    respuesta = serializers.CharField(required=False, allow_blank=True, max_length=4000)
    enlace = serializers.CharField(required=False, allow_blank=True, max_length=300)
    texto_enlace = serializers.CharField(required=False, allow_blank=True, max_length=80)
    estado = serializers.BooleanField(required=False)

    def validate_pregunta(self, valor):
        valor = valor.strip()
        if not valor:
            raise serializers.ValidationError('La pregunta no puede quedar vacía.')
        return valor

    def validate_enlace(self, valor):
        valor = valor.strip()
        if valor and not _RE_ENLACE.match(valor):
            raise serializers.ValidationError(
                'Usa una ruta del portal que empiece con "/" (ej.: /portal/cuidados) o una URL https://...'
            )
        return valor

    def validate_padre(self, valor):
        if valor is None:
            return None
        padre = FonoApp_Chatbot_Nodo.objects.por_codigo(valor)
        if padre is None:
            raise serializers.ValidationError('La opción de origen no existe.')
        return padre

    def validate(self, datos):
        if self.context.get('creando') and not datos.get('pregunta'):
            raise serializers.ValidationError({'pregunta': ['La pregunta es obligatoria.']})
        if datos.get('texto_enlace') and not datos.get('enlace', self.context.get('enlace_actual', '')):
            raise serializers.ValidationError({'enlace': ['Indica el enlace al que lleva el texto.']})
        return datos


class FonoApp_Chatbot_MoverSerializer(serializers.Serializer):
    direccion = serializers.ChoiceField(choices=['subir', 'bajar'])


# =========================================================
# CONFIGURACIÓN
# =========================================================

class FonoApp_Chatbot_ConfiguracionSerializer(serializers.ModelSerializer):
    actualizado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = FonoApp_Chatbot_Configuracion
        fields = [
            'titulo', 'mensaje_bienvenida', 'mensaje_sin_respuesta', 'activo',
            'fecha_actualizacion', 'actualizado_por_nombre',
        ]
        read_only_fields = ['fecha_actualizacion', 'actualizado_por_nombre']
        extra_kwargs = {
            'titulo': {'required': False},
            'mensaje_bienvenida': {'required': False},
            'mensaje_sin_respuesta': {'required': False},
            'activo': {'required': False},
        }

    def get_actualizado_por_nombre(self, configuracion):
        return configuracion.actualizado_por.nombre if configuracion.actualizado_por else None


def limites_del_arbol():
    return {'profundidad_maxima': PROFUNDIDAD_MAXIMA, 'opciones_maximas_por_nivel': OPCIONES_MAXIMAS_POR_NIVEL}


# =========================================================
# USUARIOS AUTORIZADOS
# =========================================================

class FonoApp_Chatbot_AutorizadoSerializer(serializers.ModelSerializer):
    nombre = serializers.CharField(source='usuario.nombre', read_only=True)
    rut = serializers.CharField(source='usuario.rut', read_only=True)
    email = serializers.CharField(source='usuario.email', read_only=True)
    otorgado_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = FonoApp_Chatbot_Autorizado
        fields = ['nombre', 'rut', 'email', 'fecha_otorgamiento', 'otorgado_por_nombre']
        read_only_fields = fields

    def get_otorgado_por_nombre(self, autorizado):
        return autorizado.otorgado_por.nombre if autorizado.otorgado_por else None


class FonoApp_Chatbot_AutorizarSerializer(serializers.Serializer):
    rut = serializers.CharField(max_length=12)
