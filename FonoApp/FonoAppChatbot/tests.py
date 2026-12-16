from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from FonoAppAdministracion.models import FonoApp_Administracion
from FonoAppChatbot.limites import PROFUNDIDAD_MAXIMA
from FonoAppChatbot.models import FonoApp_Chatbot_Nodo

BASE = '/api/chatbot/'


def _usuario(rut, email, staff=False, superuser=False):
    return FonoApp_Administracion.objects.crear_usuario(
        email=email, password='ClaveSegura.2026', nombre=email.split('@')[0], rut=rut,
        is_staff=staff, is_superuser=superuser,
    )


class ChatbotTests(TestCase):
    def setUp(self):
        self.admin = _usuario('1-9', 'admin@x.cl', staff=True)
        self.superadmin = _usuario('2-7', 'super@x.cl', staff=True, superuser=True)
        self.usuario = _usuario('3-5', 'usuario@x.cl')
        self.api = APIClient()

    def _como(self, usuario):
        self.api.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(usuario).access_token}')

    def _crear(self, pregunta, padre=None, **extra):
        r = self.api.post(BASE + 'gestion/nodos/crear/', {'pregunta': pregunta, 'padre': padre, **extra}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def test_arbol_publico_y_gestion(self):
        self._como(self.admin)
        raiz = self._crear('¿Qué es la disfonía?', respuesta='Una alteración de la voz.')
        hija = self._crear('¿Cuándo consultar?', raiz['codigo'], respuesta='Si dura más de 2 semanas.',
                           enlace='/portalmedico/directorio', texto_enlace='Reservar hora')
        self._crear('Oculta', raiz['codigo'])
        oculta = FonoApp_Chatbot_Nodo.objects.get(pregunta='Oculta')
        r = self.api.delete(BASE + f'gestion/nodos/{oculta.codigo}/eliminar/')
        self.assertEqual(r.status_code, 200)

        self.api.credentials()
        r = self.api.get(BASE + 'arbol/')
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data['activo'])
        opciones = r.data['opciones']
        self.assertEqual(len(opciones), 1)
        self.assertEqual([o['pregunta'] for o in opciones[0]['opciones']], ['¿Cuándo consultar?'])
        self.assertEqual(opciones[0]['opciones'][0]['codigo'], hija['codigo'])
        self.assertNotIn('id_nodo', opciones[0])  # Specs: sin ids

        self._como(self.admin)
        r = self.api.get(BASE + 'gestion/arbol/')
        self.assertEqual(len(r.data['opciones'][0]['opciones']), 2)  # incluye la inactiva

    def test_permisos(self):
        self._como(self.usuario)
        self.assertEqual(self.api.get(BASE + 'gestion/arbol/').status_code, 403)
        self.assertFalse(self.api.get(BASE + 'gestion/permisos/').data['puede_gestionar'])
        # Un Admin no puede autorizar a otros; un SuperAdmin sí
        self._como(self.admin)
        self.assertEqual(self.api.post(BASE + 'gestion/autorizados/agregar/', {'rut': '3-5'}).status_code, 403)
        self._como(self.superadmin)
        r = self.api.post(BASE + 'gestion/autorizados/agregar/', {'rut': '3-5'})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(self.api.post(BASE + 'gestion/autorizados/agregar/', {'rut': '1-9'}).status_code, 400)
        self._como(self.usuario)
        self.assertTrue(self.api.get(BASE + 'gestion/permisos/').data['puede_gestionar'])
        self._crear('Creada por usuario autorizado')
        self._como(self.superadmin)
        self.assertEqual(self.api.delete(BASE + 'gestion/autorizados/3-5/quitar/').status_code, 200)
        self._como(self.usuario)
        self.assertEqual(self.api.get(BASE + 'gestion/arbol/').status_code, 403)

    def test_orden_mover_y_ciclos(self):
        self._como(self.admin)
        a = self._crear('A')
        b = self._crear('B')
        r = self.api.patch(BASE + f'gestion/nodos/{b["codigo"]}/mover/', {'direccion': 'subir'}, format='json')
        self.assertEqual([o['pregunta'] for o in r.data['opciones']], ['B', 'A'])
        hija = self._crear('A1', a['codigo'])
        r = self.api.patch(BASE + f'gestion/nodos/{a["codigo"]}/editar/', {'padre': hija['codigo']}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.patch(BASE + f'gestion/nodos/{hija["codigo"]}/editar/', {'padre': None}, format='json')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(self.api.get(BASE + 'arbol/').data['opciones']), 3)

    def test_limites_y_validaciones(self):
        self._como(self.admin)
        padre = None
        for nivel in range(PROFUNDIDAD_MAXIMA):
            padre = self._crear(f'Nivel {nivel + 1}', padre['codigo'] if padre else None)['codigo'] and \
                FonoApp_Chatbot_Nodo.objects.get(pregunta=f'Nivel {nivel + 1}')
            padre = {'codigo': str(padre.codigo)}
        r = self.api.post(BASE + 'gestion/nodos/crear/', {'pregunta': 'Muy profunda', 'padre': padre['codigo']}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertIn('padre', r.data)
        r = self.api.post(BASE + 'gestion/nodos/crear/', {'pregunta': 'X', 'enlace': 'javascript:alert(1)'}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(self.api.post(BASE + 'gestion/nodos/crear/', {'pregunta': '  '}, format='json').status_code, 400)

    def test_eliminar_definitivo_solo_inactivas_y_configuracion(self):
        self._como(self.admin)
        nodo = self._crear('Temporal')
        url = BASE + f'gestion/nodos/{nodo["codigo"]}/eliminar/?definitivo=true'
        self.assertEqual(self.api.delete(url).status_code, 400)
        self.api.delete(BASE + f'gestion/nodos/{nodo["codigo"]}/eliminar/')
        self.assertEqual(self.api.delete(url).status_code, 200)
        self.assertFalse(FonoApp_Chatbot_Nodo.objects.exists())

        r = self.api.patch(BASE + 'gestion/configuracion/', {'titulo': 'Ayuda', 'activo': False}, format='json')
        self.assertEqual(r.status_code, 200)
        self.api.credentials()
        r = self.api.get(BASE + 'arbol/')
        self.assertFalse(r.data['activo'])
        self.assertEqual(r.data['titulo'], 'Ayuda')
