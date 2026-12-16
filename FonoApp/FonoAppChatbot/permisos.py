"""Quién puede configurar el chatbot (ver FonoApp_Chatbot_Autorizado)."""
from rest_framework.permissions import BasePermission

from FonoAppChatbot.models import FonoApp_Chatbot_Autorizado


def puede_gestionar_chatbot(usuario):
    if not getattr(usuario, 'is_authenticated', False) or not getattr(usuario, 'estado', False):
        return False
    if usuario.is_staff or usuario.is_superuser:
        return True
    return FonoApp_Chatbot_Autorizado.objects.tiene_permiso(usuario)


class PuedeGestionarChatbot(BasePermission):
    """Admin, SuperAdmin o un usuario autorizado por un SuperAdmin."""
    message = 'No tienes permiso para configurar el chatbot. Solicítalo a un SuperAdmin.'

    def has_permission(self, request, view):
        return puede_gestionar_chatbot(request.user)


class EsSuperAdmin(BasePermission):
    """Autorizar o revocar a otros usuarios es Gestión de Usuarios: solo SuperAdmin."""
    message = 'Requiere rol SuperAdmin (is_superuser).'

    def has_permission(self, request, view):
        return bool(getattr(request.user, 'is_authenticated', False) and request.user.is_superuser)
