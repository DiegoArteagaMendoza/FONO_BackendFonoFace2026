from rest_framework import serializers
from FonoAppAdministracion.models import (
    FonoApp_Administracion, FonoApp_Banner_Inicio, FonoApp_Banner_Inicio_Imagenes, FonoApp_Solicitud_Password,
)
from FonoAppFunciones.archivos import url_absoluta

class FonoApp_Banner_ImagenSerializer(serializers.ModelSerializer):
    class Meta:
        model = FonoApp_Banner_Inicio_Imagenes
        fields = ['id', 'imagen', 'fecha_subida']

    def to_representation(self, instance):
        """
        La imagen es un CloudinaryField: serializado tal cual entrega el
        public_id, no una URL. Se reemplaza por la URL https real para que
        el carrusel del inicio pueda mostrarla.
        """
        datos = super().to_representation(instance)
        datos['imagen'] = url_absoluta(instance.imagen)
        return datos


class FonoApp_Banner_InicioSerializer(serializers.ModelSerializer): 
    imagenes = FonoApp_Banner_ImagenSerializer(many=True, read_only=True)

    class Meta:
        model = FonoApp_Banner_Inicio
        fields = [
            'id_banner', 'titulo', 'descripcion', 'fecha_creacion', 
            'fecha_actualizacion', 'estado', 'FonoApp_Administracion', 
            'imagenes'
        ]
        read_only_fields = [
            'id_banner', 'fecha_creacion', 'fecha_actualizacion', 'estado', 'FonoApp_Administracion'
        ]
        
    def create(self, validated_data):
        # 2. Recuperamos el request original que inyectamos desde la vista
        request = self.context.get('request')
        usuario = request.user
        
        # 3. TRUCO DE ORO: Extraemos el archivo directamente de la petición cruda.
        # getlist() asegura que capturemos el archivo aunque venga desde un FormData de Angular
        imagenes = request.FILES.getlist('imagenes_subidas')
        
        # 4. Validamos aquí para retornar un error 400 limpio si mandan más de 1 foto
        if len(imagenes) > 1:
            raise serializers.ValidationError({
                "imagenes_subidas": "Solo se permite adjuntar una (1) imagen por banner."
            })
        
        # 5. Enviamos la información limpia a tu QuerySet
        return FonoApp_Banner_Inicio.objects.crear_banner(
            usuario=usuario,
            titulo=validated_data.get('titulo'),
            descripcion=validated_data.get('descripcion'),
            imagenes=imagenes
        )

class FonoApp_Serializer(serializers.ModelSerializer):
    # Añadimos el estilo de password para la interfaz web
    password = serializers.CharField(write_only=True, style={'input_type': 'password'})

    class Meta:
        model = FonoApp_Administracion
        fields = [
            'id_usuario', 'nombre', 'rut', 'email', 'tipo', 'estado',
            'is_staff', 'is_superuser', 'password', 'last_conection',
        ]
        # 'is_staff' e 'is_superuser' son campos normales (escribibles) a nivel de
        # serializer a propósito: este MISMO serializer lo usa tanto
        # usuarios_create (AllowAny, registro público inicial) como el panel de
        # administración ya autenticado, que sí necesita poder definir los
        # permisos del usuario nuevo desde el primer momento. Que "nadie pueda
        # autoasignarse permisos sin estar ya autorizado para ello" NO se aplica
        # aquí, sino en la vista usuarios_create, que sanea request.data según
        # quién hace la petición ANTES de construir este serializer (ver
        # views.usuarios_create). El resto de las vistas de edición (
        # usuario_editar_parcial) tienen su propia validación de permisos.
        read_only_fields = ['id_usuario', 'last_conection']
        extra_kwargs = {
            'is_staff': {'required': False},
            'is_superuser': {'required': False},
            'estado': {'required': False},
        }

    def create(self, validated_data):
        # Llamamos al método personalizado del QuerySet
        return FonoApp_Administracion.objects.crear_usuario(**validated_data)

    def update(self, instance, validated_data):
        # Extraemos el password del diccionario de datos (si no viene, devuelve None)
        password = validated_data.pop('password', None)
        
        # Dejamos que DRF actualice el resto de los campos (nombre, rut, etc.)
        # Esto maneja automáticamente la lógica de PUT vs PATCH
        instance = super().update(instance, validated_data)
        
        # Si en la petición enviaron un password, lo encriptamos
        if password:
            instance.set_password(password) # set_password encripta automáticamente
            instance.save() # Guardamos el cambio de la contraseña
            
        return instance


# =========================================================
# CONTRASEÑAS: cambio propio y solicitudes
# =========================================================

class FonoApp_CambiarPasswordSerializer(serializers.Serializer):
    """Body de PUT /api/usuarios/me/password/ (solo Admin y SuperAdmin)."""
    password_actual = serializers.CharField(write_only=True)
    password_nueva = serializers.CharField(write_only=True, min_length=8)


class FonoApp_SolicitudPasswordCrearSerializer(serializers.Serializer):
    """Body de POST /api/usuarios/solicitudes-password/crear/ (rol Usuario con sesión)."""
    password_actual = serializers.CharField(write_only=True)
    password_nueva = serializers.CharField(write_only=True, min_length=8)
    motivo = serializers.CharField(required=False, allow_blank=True, default='', max_length=500)


class FonoApp_SolicitudPasswordPublicaSerializer(serializers.Serializer):
    """Body de POST /api/usuarios/solicitudes-password/olvido/ (sin sesión, desde el login)."""
    email = serializers.EmailField()
    password_nueva = serializers.CharField(write_only=True, min_length=8)
    motivo = serializers.CharField(required=False, allow_blank=True, default='', max_length=500)


class FonoApp_SolicitudPasswordResolverSerializer(serializers.Serializer):
    """Body de PATCH /api/usuarios/solicitudes-password/<codigo>/resolver/."""
    accion = serializers.ChoiceField(choices=['aprobar', 'rechazar'])
    observacion = serializers.CharField(required=False, allow_blank=True, default='', max_length=500)


class FonoApp_SolicitudPasswordSerializer(serializers.ModelSerializer):
    """
    Lo que ve el panel de una solicitud. Sin ids (Specs punto 4) y, por
    supuesto, sin el hash de la contraseña propuesta.
    """
    usuario_nombre = serializers.CharField(source='usuario.nombre', read_only=True)
    usuario_email = serializers.CharField(source='usuario.email', read_only=True)
    usuario_rut = serializers.CharField(source='usuario.rut', read_only=True)
    estado_display = serializers.CharField(source='get_estado_display', read_only=True)
    origen_display = serializers.CharField(source='get_origen_display', read_only=True)
    resuelta_por_nombre = serializers.SerializerMethodField()

    class Meta:
        model = FonoApp_Solicitud_Password
        fields = [
            'codigo', 'usuario_nombre', 'usuario_email', 'usuario_rut', 'motivo',
            'origen', 'origen_display', 'estado', 'estado_display', 'fecha_solicitud',
            'resuelta_por_nombre', 'fecha_resolucion', 'observacion',
        ]
        read_only_fields = fields

    def get_resuelta_por_nombre(self, solicitud):
        return solicitud.resuelta_por.nombre if solicitud.resuelta_por else None
