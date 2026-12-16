from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import models, transaction
from django.db.models import Max

from FonoAppChatbot.limites import OPCIONES_MAXIMAS_POR_NIVEL, PROFUNDIDAD_MAXIMA


class FonoApp_Chatbot_Configuracion_Queryset(models.QuerySet):
    def obtener(self):
        """La configuración es una sola fila; se crea con los textos por defecto la primera vez."""
        configuracion = self.order_by('id_configuracion').first()
        return configuracion or self.create()

    def actualizar(self, usuario, **campos):
        configuracion = self.obtener()
        for campo, valor in campos.items():
            setattr(configuracion, campo, valor)
        configuracion.actualizado_por = usuario
        configuracion.save()
        return configuracion


class FonoApp_Chatbot_Nodo_Queryset(models.QuerySet):
    def activos(self):
        return self.filter(estado=True)

    def por_codigo(self, codigo):
        return self.select_related('padre').filter(codigo=codigo).first()

    # ------------------------------------------------------------------
    # Lectura del árbol
    # ------------------------------------------------------------------
    def arbol(self, solo_activos=True):
        """
        Árbol completo en UNA consulta: los nodos se agrupan por padre en
        memoria y se cuelga de cada uno su lista 'hijos_ordenados'. Con
        solo_activos, una rama cuyo nodo está inactivo desaparece entera (sus
        hijos nunca se alcanzan desde la raíz). Devuelve las opciones raíz.
        """
        nodos = list(
            (self.activos() if solo_activos else self.all())
            .select_related('actualizado_por')
            .order_by('orden', 'id_nodo')
        )
        por_padre = {}
        for nodo in nodos:
            por_padre.setdefault(nodo.padre_id, []).append(nodo)
        for nodo in nodos:
            nodo.hijos_ordenados = por_padre.get(nodo.id_nodo, [])
        return por_padre.get(None, [])

    # ------------------------------------------------------------------
    # Escritura
    # ------------------------------------------------------------------
    def _validar_ubicacion(self, padre, nodo=None):
        """Profundidad máxima y tope de opciones por nivel en el destino."""
        nivel_destino = (padre.profundidad() + 1) if padre else 1
        altura_rama = self._altura(nodo) if nodo else 1
        if nivel_destino + altura_rama - 1 > PROFUNDIDAD_MAXIMA:
            raise DjangoValidationError(
                {'padre': [f'El árbol admite como máximo {PROFUNDIDAD_MAXIMA} niveles de preguntas.']}
            )
        hermanos = self.filter(padre=padre, estado=True)
        if nodo is not None:
            hermanos = hermanos.exclude(pk=nodo.pk)
        if hermanos.count() >= OPCIONES_MAXIMAS_POR_NIVEL:
            raise DjangoValidationError(
                {'padre': [f'Cada nivel admite como máximo {OPCIONES_MAXIMAS_POR_NIVEL} opciones activas.']}
            )

    def _altura(self, nodo):
        """Cantidad de niveles de la rama que cuelga de 'nodo' (él incluido)."""
        hijos = list(self.filter(padre=nodo))
        return 1 + max((self._altura(h) for h in hijos), default=0)

    def _siguiente_orden(self, padre):
        ultimo = self.filter(padre=padre).aggregate(maximo=Max('orden'))['maximo']
        return 0 if ultimo is None else ultimo + 1

    def crear(self, usuario, padre=None, **campos):
        self._validar_ubicacion(padre)
        return self.create(
            padre=padre, orden=self._siguiente_orden(padre),
            creado_por=usuario, actualizado_por=usuario, **campos,
        )

    def editar(self, nodo, usuario, cambiar_padre=False, padre=None, **campos):
        """
        Actualiza los campos enviados. Si se cambia el padre, valida que no se
        mueva dentro de su propia rama (ciclo) y los límites del destino, y lo
        deja al final de sus nuevas hermanas. Reactivar valida el tope del nivel.
        """
        with transaction.atomic():
            if cambiar_padre and padre != nodo.padre:
                ancestro = padre
                while ancestro is not None:
                    if ancestro.pk == nodo.pk:
                        raise DjangoValidationError({'padre': ['No se puede mover una opción dentro de sí misma.']})
                    ancestro = ancestro.padre
                self._validar_ubicacion(padre, nodo)
                nodo.padre = padre
                nodo.orden = self._siguiente_orden(padre)
            elif campos.get('estado') is True and not nodo.estado:
                self._validar_ubicacion(nodo.padre, nodo)

            for campo, valor in campos.items():
                setattr(nodo, campo, valor)
            nodo.actualizado_por = usuario
            nodo.save()
        return nodo

    def mover(self, nodo, direccion, usuario):
        """Intercambia el orden con la hermana anterior ('subir') o siguiente ('bajar')."""
        with transaction.atomic():
            hermanos = list(self.select_for_update().filter(padre=nodo.padre).order_by('orden', 'id_nodo'))
            # Normaliza el orden (0..n-1) por si hay empates o huecos.
            for i, hermano in enumerate(hermanos):
                hermano.orden = i
            indice = next(i for i, h in enumerate(hermanos) if h.pk == nodo.pk)
            destino = indice - 1 if direccion == 'subir' else indice + 1
            if 0 <= destino < len(hermanos):
                hermanos[indice].orden, hermanos[destino].orden = destino, indice
            for hermano in hermanos:
                if hermano.pk == nodo.pk:
                    hermano.actualizado_por = usuario
                hermano.save(update_fields=['orden', 'actualizado_por', 'fecha_actualizacion'])
        return self.get(pk=nodo.pk)

    def desactivar(self, nodo, usuario):
        """Baja lógica: la rama completa deja de mostrarse en el portal."""
        nodo.estado = False
        nodo.actualizado_por = usuario
        nodo.save(update_fields=['estado', 'actualizado_por', 'fecha_actualizacion'])
        return nodo

    def eliminar_definitivo(self, nodo):
        """Borra la opción y toda su rama. Solo se permite si ya estaba inactiva."""
        if nodo.estado:
            raise DjangoValidationError({'estado': ['Primero desactive la opción; luego podrá eliminarla definitivamente.']})
        nodo.delete()


class FonoApp_Chatbot_Autorizado_Queryset(models.QuerySet):
    def tiene_permiso(self, usuario):
        return self.filter(usuario=usuario).exists()

    def con_detalles(self):
        return self.select_related('usuario', 'otorgado_por').order_by('usuario__nombre')

    def autorizar(self, usuario, otorgado_por):
        if usuario.is_staff or usuario.is_superuser:
            raise DjangoValidationError({'rut': ['Los administradores ya pueden gestionar el chatbot.']})
        if not usuario.estado:
            raise DjangoValidationError({'rut': ['La cuenta está inactiva.']})
        autorizado, _creado = self.get_or_create(usuario=usuario, defaults={'otorgado_por': otorgado_por})
        return autorizado

    def revocar(self, usuario):
        borrados, _ = self.filter(usuario=usuario).delete()
        return borrados > 0
