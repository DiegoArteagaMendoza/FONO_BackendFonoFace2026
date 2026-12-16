from django.db import models
from django.contrib.auth.base_user import BaseUserManager
from django.contrib.auth.hashers import make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone

class FonoAPP_Queryset(models.QuerySet):
    def is_activo(self, rut):
        return self.filter(rut=rut).filter(estado=True)

    def crear_usuario(self, email, password=None, **extra_fields):
        """
        Crea un usuario encriptando la contraseña manualmente.
        """
        if not email:
            raise ValueError('El email es obligatorio')

        email = email.lower() # Normalización básica
        # Encriptamos la contraseña antes de crear el registro
        if password:
            password = make_password(password)

        return self.create(email=email, password=password, **extra_fields)


# Manager basado en BaseUserManager (en vez de FonoAPP_Queryset.as_manager()) para
# que 'python manage.py createsuperuser' funcione con este modelo de usuario
# personalizado: BaseUserManager aporta get_by_natural_key (requerido por el
# comando) y aquí agregamos create_superuser. from_queryset(...) conserva intactos
# todos los métodos de negocio de arriba (crear_usuario, validar_credenciales, etc.).
class FonoAPP_Manager(BaseUserManager.from_queryset(FonoAPP_Queryset)):
    def create_superuser(self, email, password=None, **extra_fields):
        """
        Crea un administrador con el 'rol máximo' (is_superuser=True), el único
        habilitado para aprobar/rechazar acreditaciones en el Portal Médico
        (ver PmMedico/permissions.EsAdministradorMaximo). Uso:
            python manage.py createsuperuser
        """
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_active', True)
        extra_fields.setdefault('estado', True)
        extra_fields['is_superuser'] = True

        if extra_fields.get('is_staff') is not True:
            raise ValueError('El superusuario debe tener is_staff=True.')
        if extra_fields.get('is_superuser') is not True:
            raise ValueError('El superusuario debe tener is_superuser=True.')

        return self.crear_usuario(email=email, password=password, **extra_fields)

    def validar_credenciales(self, email, password):        
        try:
            usuario = self.get(email=email)
            print(usuario)
            if usuario.check_password(password): # posibilidad de agregar auth en 2 pasos con codigo a correo
                return usuario
        except models.ObjectDoesNotExist:
            return None
        return None
    
    def eliminar_logico(self, rut):
        return self.filter(rut=rut).update(estado=False)
    
    def actualizar_password(self, rut, nueva_password):
        """
        Actualiza y encripta la contraseña de un usuario buscando por su RUT.
        """
        # Encriptamos la contraseña en el formato que exige Django
        password_encriptada = make_password(nueva_password)
        
        # Filtramos por el rut y actualizamos directamente el campo 'password'
        # Retorna el número de filas afectadas (1 si el usuario existe, 0 si no)
        filas_actualizadas = self.filter(rut=rut).update(password=password_encriptada)
        
        return filas_actualizadas > 0
    
    def cambiar_password_propia(self, usuario, password_actual, password_nueva):
        """
        Cambio de contraseña de la propia cuenta, reservado a Admin y SuperAdmin
        (is_staff). El rol Usuario no cambia su contraseña directamente: la
        solicita (ver FonoApp_Solicitud_Password_Queryset.solicitar).

        Exige la contraseña actual (un token robado no basta para quedarse con
        la cuenta) y aplica los validadores de Django a la nueva.
        Retorna (exito, mensaje, errores_por_campo).
        """
        if not usuario.is_staff:
            return False, 'Tu rol no permite cambiar la contraseña directamente. Envía una solicitud a un administrador.', {}
        if not usuario.check_password(password_actual or ''):
            return False, 'La contraseña actual no es correcta.', {'password_actual': ['La contraseña actual no es correcta.']}
        if password_actual == password_nueva:
            return False, 'La nueva contraseña debe ser distinta de la actual.', {'password_nueva': ['Debe ser distinta de la actual.']}
        try:
            validate_password(password_nueva, user=usuario)
        except DjangoValidationError as error:
            return False, 'La nueva contraseña no es segura.', {'password_nueva': error.messages}

        usuario.set_password(password_nueva)
        usuario.save(update_fields=['password'])
        return True, 'Contraseña actualizada correctamente.', {}

    def editar_usuario_parcial(self, rut, estado=None, is_staff=None, is_superuser=None, password=None):
        """
        Actualiza el estado (activo/inactivo), permisos (staff, rol máximo) y
        opcionalmente la contraseña de un usuario buscando por su RUT.
        """
        usuario = self.filter(rut=rut).first()
        if not usuario:
            return False

        # Campos a actualizar para optimizar la consulta a la BDD
        campos_actualizar = []

        if estado is not None:
            usuario.estado = estado
            campos_actualizar.append('estado')

        if is_staff is not None:
            usuario.is_staff = is_staff
            campos_actualizar.append('is_staff')

        if is_superuser is not None:
            usuario.is_superuser = is_superuser
            campos_actualizar.append('is_superuser')
            # Invariante del modelo de 3 roles: SuperAdmin implica Admin. Si se
            # otorga is_superuser sin haber marcado is_staff explícitamente en
            # esta misma petición, lo activamos también para no dejar una
            # cuenta inconsistente (superusuario sin acceso básico al panel).
            if is_superuser and 'is_staff' not in campos_actualizar:
                usuario.is_staff = True
                campos_actualizar.append('is_staff')

        if password:
            usuario.password = make_password(password)
            campos_actualizar.append('password')

        # Guardamos solo los campos que sufrieron modificaciones
        if campos_actualizar:
            usuario.save(update_fields=campos_actualizar)
            
        return True
    
    # =======================================
    # BANNER QUERYSET
    # =======================================

class FonoApp_Banner_Queryset(models.QuerySet):
    def activos(self):
        """Retorna solo los banners vigentes."""
        return self.filter(estado=True)

    def con_detalles(self):
        """Optimiza la consulta de imágenes relacionales para evitar el problema N+1."""
        return self.select_related('FonoApp_Administracion').prefetch_related('imagenes')

    def crear_banner(self, usuario, titulo, descripcion, imagenes=None, **extra_fields):
        """Crea el banner y asocia su imagen validando el límite de negocio."""
        if imagenes and len(imagenes) > 1:
            raise ValueError("Solo se permite adjuntar una (1) imagen por banner.")

        banner = self.create(
            FonoApp_Administracion=usuario,
            titulo=titulo,
            descripcion=descripcion,
            **extra_fields
        )

        if imagenes:
            from .models import FonoApp_Banner_Inicio_Imagenes
            # Aunque sea una sola, mantenemos la estructura relacional limpia
            FonoApp_Banner_Inicio_Imagenes.objects.create(banner=banner, imagen=imagenes[0])

        return banner

    def eliminar_logico(self, id_banner):
        """Realiza la baja lógica cambiando el estado a False."""
        return self.filter(id_banner=id_banner).update(estado=False)

    def actualizar_imagen(self, id_banner, nueva_imagen):
        """
        Reemplaza la imagen de un banner: borra el archivo físico anterior y su
        registro, y guarda la nueva imagen. Mantiene el límite de 1 imagen por banner.
        Retorna una tupla (exito_booleano, mensaje_string).
        """
        try:
            banner = self.get(pk=id_banner, estado=True)
        except models.ObjectDoesNotExist:
            return False, "Banner no encontrado o inactivo."

        from .models import FonoApp_Banner_Inicio_Imagenes

        for imagen_anterior in banner.imagenes.all():
            imagen_anterior.imagen.delete(save=False)
            imagen_anterior.delete()

        FonoApp_Banner_Inicio_Imagenes.objects.create(banner=banner, imagen=nueva_imagen)

        return True, "Imagen del banner actualizada correctamente."
        


# =======================================
# SOLICITUDES DE CAMBIO DE CONTRASEÑA
# =======================================

class FonoApp_Solicitud_Password_Queryset(models.QuerySet):
    def pendientes(self):
        return self.filter(estado='PENDIENTE')

    def con_detalles(self):
        return self.select_related('usuario', 'resuelta_por')

    def de_usuario(self, usuario):
        return self.filter(usuario=usuario)

    def solicitar(self, usuario, password_nueva, motivo='', origen='PANEL'):
        """
        Registra la solicitud de un usuario sin rol administrativo.

        - Solo para el rol Usuario: Admin y SuperAdmin cambian la suya directo.
        - La contraseña se valida con los validadores de Django y se guarda
          hasheada (quien aprueba nunca la ve).
        - Una sola pendiente por usuario: una nueva anula la anterior, así el
          administrador nunca aprueba una contraseña que el usuario ya
          reemplazó por otra.
        Lanza DjangoValidationError (con message_dict) si algo no cumple.
        """
        if usuario.is_staff or usuario.is_superuser:
            raise DjangoValidationError(
                {'usuario': ['Los administradores cambian su contraseña directamente desde su cuenta.']}
            )
        if not usuario.estado:
            raise DjangoValidationError({'usuario': ['La cuenta está inactiva.']})
        try:
            validate_password(password_nueva, user=usuario)
        except DjangoValidationError as error:
            raise DjangoValidationError({'password_nueva': error.messages})

        with transaction.atomic():
            self.filter(usuario=usuario, estado='PENDIENTE').update(
                estado='ANULADA', password_propuesta='', fecha_resolucion=timezone.now(),
                observacion='Reemplazada por una solicitud más reciente.',
            )
            return self.create(
                usuario=usuario,
                password_propuesta=make_password(password_nueva),
                motivo=(motivo or '').strip()[:500],
                origen=origen,
            )

    def resolver(self, codigo, administrador, aprobar, observacion=''):
        """
        Aprueba o rechaza una solicitud PENDIENTE. Solo Admin o SuperAdmin.
        Al aprobar, el hash propuesto pasa a ser la contraseña de la cuenta.
        En ambos casos el hash deja de guardarse en la solicitud.
        Retorna (solicitud | None, mensaje_error | None, status_http).
        """
        if not (administrador.is_staff or administrador.is_superuser):
            return None, 'Requiere rol Admin o SuperAdmin para resolver solicitudes.', 403

        with transaction.atomic():
            solicitud = self.select_for_update().select_related('usuario').filter(codigo=codigo).first()
            if solicitud is None:
                return None, 'Solicitud no encontrada.', 404
            if solicitud.estado != 'PENDIENTE':
                return None, 'La solicitud ya fue resuelta.', 400

            if aprobar:
                if not solicitud.usuario.estado:
                    return None, 'La cuenta del solicitante está inactiva: actívela antes de aprobar.', 400
                solicitud.usuario.password = solicitud.password_propuesta
                solicitud.usuario.save(update_fields=['password'])
                solicitud.estado = 'APROBADA'
            else:
                solicitud.estado = 'RECHAZADA'

            solicitud.password_propuesta = ''
            solicitud.resuelta_por = administrador
            solicitud.fecha_resolucion = timezone.now()
            solicitud.observacion = (observacion or '').strip()[:500]
            solicitud.save(update_fields=[
                'estado', 'password_propuesta', 'resuelta_por', 'fecha_resolucion', 'observacion',
            ])
        return solicitud, None, 200
