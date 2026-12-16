from django.db import models
from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, PermissionsMixin
import uuid

from FonoAppAdministracion.queryset import (
    FonoAPP_Manager, FonoApp_Banner_Queryset, FonoApp_Solicitud_Password_Queryset,
)
from cloudinary.models import CloudinaryField # Importación necesaria

class FonoApp_Administracion(AbstractBaseUser, PermissionsMixin):
    id_usuario = models.AutoField("Codigo registro usuario", primary_key=True)
    nombre = models.CharField(max_length=50)
    rut = models.CharField(max_length=12, unique=True)
    email = models.EmailField(unique=True)
    tipo = models.BooleanField(default=False)
    estado = models.BooleanField(default=True) # 1 = activo
    is_staff = models.BooleanField(default=False, blank=True)
    is_active = models.BooleanField(default=True, blank=True)
    last_conection = models.DateTimeField(null=True, blank=True)
    
    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['nombre', 'rut']
    
    # Manager basado en BaseUserManager (ver queryset.py) para soportar
    # 'python manage.py createsuperuser' además de los métodos de negocio.
    objects = FonoAPP_Manager()
    
    class Meta:
        db_table = 'FonoApp_Administracion'
        verbose_name = 'Usuario'
        verbose_name_plural = 'Usuarios'

    def __str__(self):
        return f'{self.nombre} ({self.rut})'
    
# ===========================================
# MODELO PARA MANEJAR INFORMACIÓN DEL BANNER
# ===========================================
    
class FonoApp_Banner_Inicio(models.Model):
    id_banner = models.AutoField("Código registro banner", primary_key=True)
    titulo = models.CharField(max_length=150)
    descripcion = models.TextField(verbose_name='Cuerpo del banner')
    
    fecha_creacion = models.DateTimeField(auto_now_add=True, verbose_name='Fecha de creación')
    fecha_actualizacion = models.DateTimeField(auto_now=True, verbose_name='Última actualización')
    estado = models.BooleanField(default=True, verbose_name='Activo')
    
    FonoApp_Administracion = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='banners_registrados',
        verbose_name='Registrado por'
    )

    # VINCULACIÓN CORREGIDA: Usamos su mánager exclusivo
    objects = FonoApp_Banner_Queryset.as_manager()

    class Meta:
        db_table = 'FonoApp_Banner'
        managed = True
        verbose_name = "Banner"
        verbose_name_plural = "Banners"
        ordering = ['-fecha_creacion']

    def __str__(self):
        return f'{self.titulo} (# {self.id_banner})'
    

class FonoApp_Banner_Inicio_Imagenes(models.Model):
    banner = models.ForeignKey(
        FonoApp_Banner_Inicio,
        on_delete=models.CASCADE,
        related_name='imagenes'
    )
    
    # ACTUALIZACIÓN A CLOUDINARY
    # Reemplaza models.ImageField(upload_to='banner/imagenes/')
    imagen = CloudinaryField('imagen', folder='banner_imagenes') 
    
    fecha_subida = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'FonoApp_Banner_Imagen'
        verbose_name = 'Imagen del banner'
        verbose_name_plural = 'Imágenes del banner'

    def __str__(self):
        return f'Imagen de {self.banner.titulo}'


# ===========================================
# SOLICITUDES DE CAMBIO DE CONTRASEÑA
# ===========================================

class FonoApp_Solicitud_Password(models.Model):
    """
    Pedido de un usuario sin rol administrativo (rol 'Usuario') para cambiar
    su contraseña. Lo resuelve un Admin o SuperAdmin.

    La contraseña nueva la elige el propio solicitante y se guarda YA
    HASHEADA: quien aprueba nunca la conoce. Al aprobar, ese hash se copia tal
    cual a la cuenta. Al rechazar o anular, el hash se borra.

    'codigo' es el identificador público (UUID) que viaja al frontend en vez
    de la PK (Specs, punto 4).
    """

    class Estado(models.TextChoices):
        PENDIENTE = 'PENDIENTE', 'Pendiente'
        APROBADA = 'APROBADA', 'Aprobada'
        RECHAZADA = 'RECHAZADA', 'Rechazada'
        ANULADA = 'ANULADA', 'Anulada'

    class Origen(models.TextChoices):
        PANEL = 'PANEL', 'Desde el panel (con sesión)'
        LOGIN = 'LOGIN', 'Desde el login (olvidó su contraseña)'

    id_solicitud = models.AutoField('Código registro solicitud', primary_key=True)
    codigo = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    usuario = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='solicitudes_password',
    )
    password_propuesta = models.CharField(max_length=128, blank=True, default='')
    motivo = models.CharField(max_length=500, blank=True, default='')
    origen = models.CharField(max_length=10, choices=Origen.choices, default=Origen.PANEL)
    estado = models.CharField(max_length=10, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_solicitud = models.DateTimeField(auto_now_add=True)
    resuelta_por = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='solicitudes_password_resueltas',
    )
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    observacion = models.CharField(max_length=500, blank=True, default='')

    objects = FonoApp_Solicitud_Password_Queryset.as_manager()

    class Meta:
        db_table = 'FonoApp_Solicitud_Password'
        verbose_name = 'Solicitud de cambio de contraseña'
        verbose_name_plural = 'Solicitudes de cambio de contraseña'
        ordering = ['-fecha_solicitud']

    def __str__(self):
        return f'Solicitud {self.codigo} de {self.usuario} ({self.estado})'
