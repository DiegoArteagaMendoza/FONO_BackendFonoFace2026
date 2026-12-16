"""
Avisos por correo de las solicitudes de cambio de contraseña.

Igual que FonoAppDiagnostico/correos.py: un problema de correo nunca corta el
flujo (la solicitud ya quedó registrada o resuelta). Se registra en el log y
se devuelve False. Sin EMAIL_HOST en el .env los correos salen por consola.
"""

import logging

from django.conf import settings
from django.core.mail import send_mail

logger = logging.getLogger(__name__)

PIE = '\n\nPortal Vocare UBB — Universidad del Bío-Bío'


def _enviar(asunto, mensaje, destinatarios):
    destinatarios = [d for d in destinatarios if d]
    if not destinatarios:
        return False
    try:
        send_mail(
            subject=asunto,
            message=mensaje + PIE,
            from_email=settings.DEFAULT_FROM_EMAIL,
            recipient_list=destinatarios,
            fail_silently=False,
        )
        return True
    except Exception:
        logger.exception('No se pudo enviar el correo "%s"', asunto)
        return False


def avisar_nueva_solicitud(solicitud, administradores):
    """A los Admin/SuperAdmin activos: hay una solicitud por revisar."""
    frontend = getattr(settings, 'FRONTEND_URL', '').rstrip('/')
    enlace = f'\n\nRevísala en: {frontend}/#/administracion/usuario/solicitudes-password' if frontend else ''
    mensaje = (
        f'{solicitud.usuario.nombre} ({solicitud.usuario.email}) solicitó cambiar su contraseña.'
        + (f'\nMotivo: {solicitud.motivo}' if solicitud.motivo else '')
        + enlace
    )
    return _enviar('Nueva solicitud de cambio de contraseña', mensaje, [a.email for a in administradores])


def avisar_resolucion(solicitud):
    """Al solicitante: su solicitud fue aprobada o rechazada."""
    if solicitud.estado == 'APROBADA':
        cuerpo = 'Tu solicitud de cambio de contraseña fue aprobada. Ya puedes ingresar con la contraseña que elegiste.'
    else:
        cuerpo = 'Tu solicitud de cambio de contraseña fue rechazada. Tu contraseña no cambió.'
    if solicitud.observacion:
        cuerpo += f'\nObservación del administrador: {solicitud.observacion}'
    return _enviar('Tu solicitud de cambio de contraseña', f'Hola {solicitud.usuario.nombre},\n\n{cuerpo}', [solicitud.usuario.email])
