"""
Chatbot del portal cliente basado en un árbol de decisiones.

Cada nodo es una opción que la persona puede elegir ("¿Qué es la disfonía?").
Al elegirla se muestra su respuesta y, si tiene hijos, las siguientes
opciones. Las opciones raíz (padre = NULL) son las que aparecen al abrir el
chat. Todo lo configura desde el panel un Admin, un SuperAdmin o un usuario
autorizado expresamente (FonoApp_Chatbot_Autorizado).

El identificador que viaja al frontend es 'codigo' (UUID), nunca la PK
(Specs, punto 4).
"""
import uuid

from django.conf import settings
from django.db import models

from FonoAppChatbot.queryset import (
    FonoApp_Chatbot_Autorizado_Queryset,
    FonoApp_Chatbot_Configuracion_Queryset,
    FonoApp_Chatbot_Nodo_Queryset,
)

from FonoAppChatbot.limites import LARGO_MAXIMO_PREGUNTA


class FonoApp_Chatbot_Configuracion(models.Model):
    """Textos generales del chatbot. Fila única (ver queryset.obtener)."""
    id_configuracion = models.AutoField(primary_key=True)
    titulo = models.CharField(max_length=80, default='Asistente Vocare')
    mensaje_bienvenida = models.TextField(
        default='¡Hola! Soy el asistente de Vocare. Elige una de las preguntas frecuentes para ayudarte.'
    )
    mensaje_sin_respuesta = models.TextField(
        default='Si no encontraste lo que buscabas, puedes escribirnos o reservar una hora con un fonoaudiólogo.'
    )
    activo = models.BooleanField(default=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='chatbot_configuraciones',
    )

    objects = FonoApp_Chatbot_Configuracion_Queryset.as_manager()

    class Meta:
        db_table = 'FonoApp_Chatbot_Configuracion'
        verbose_name = 'Configuración del chatbot'
        verbose_name_plural = 'Configuración del chatbot'

    def __str__(self):
        return self.titulo


class FonoApp_Chatbot_Nodo(models.Model):
    id_nodo = models.AutoField(primary_key=True)
    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    padre = models.ForeignKey(
        'self', on_delete=models.CASCADE, null=True, blank=True, related_name='hijos',
    )
    pregunta = models.CharField(max_length=LARGO_MAXIMO_PREGUNTA)
    respuesta = models.TextField(blank=True, default='')
    # Enlace opcional al final de la respuesta: una ruta del portal
    # ("/portal/cuidados") o una URL externa (https://...).
    enlace = models.CharField(max_length=300, blank=True, default='')
    texto_enlace = models.CharField(max_length=80, blank=True, default='')
    orden = models.PositiveIntegerField(default=0)
    estado = models.BooleanField(default=True)
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    fecha_actualizacion = models.DateTimeField(auto_now=True)
    creado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='chatbot_nodos_creados',
    )
    actualizado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='chatbot_nodos_actualizados',
    )

    objects = FonoApp_Chatbot_Nodo_Queryset.as_manager()

    class Meta:
        db_table = 'FonoApp_Chatbot_Nodo'
        verbose_name = 'Opción del chatbot'
        verbose_name_plural = 'Opciones del chatbot'
        ordering = ['orden', 'id_nodo']

    def __str__(self):
        return self.pregunta

    def profundidad(self):
        """1 para una opción raíz, 2 para sus hijas, etc."""
        nivel, actual = 1, self.padre
        while actual is not None:
            nivel += 1
            actual = actual.padre
        return nivel


class FonoApp_Chatbot_Autorizado(models.Model):
    """
    Usuario con rol 'Usuario' (sin is_staff) al que un SuperAdmin le dio
    permiso para configurar el chatbot. Admin y SuperAdmin no necesitan esta
    fila: siempre pueden.
    """
    id_autorizado = models.AutoField(primary_key=True)
    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='autorizacion_chatbot',
    )
    otorgado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True,
        related_name='chatbot_autorizaciones_otorgadas',
    )
    fecha_otorgamiento = models.DateTimeField(auto_now_add=True)

    objects = FonoApp_Chatbot_Autorizado_Queryset.as_manager()

    class Meta:
        db_table = 'FonoApp_Chatbot_Autorizado'
        verbose_name = 'Usuario autorizado del chatbot'
        verbose_name_plural = 'Usuarios autorizados del chatbot'

    def __str__(self):
        return f'{self.usuario} puede gestionar el chatbot'
