from django.test import TestCase
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken

from FonoAppAdministracion.models import FonoApp_Administracion, FonoApp_Solicitud_Password

BASE = '/api/usuarios/'
CLAVE = 'ClaveSegura.2026'
NUEVA = 'OtraClave.Segura.99'


def _usuario(rut, email, staff=False, superuser=False):
    return FonoApp_Administracion.objects.crear_usuario(
        email=email, password=CLAVE, nombre=email.split('@')[0], rut=rut, is_staff=staff, is_superuser=superuser,
    )


class PasswordTests(TestCase):
    def setUp(self):
        self.admin = _usuario('1-9', 'admin@x.cl', staff=True)
        self.superadmin = _usuario('2-7', 'super@x.cl', staff=True, superuser=True)
        self.usuario = _usuario('3-5', 'usuario@x.cl')
        self.api = APIClient()

    def _como(self, usuario):
        self.api.credentials(HTTP_AUTHORIZATION=f'Bearer {RefreshToken.for_user(usuario).access_token}')

    def _login(self, email, password):
        return APIClient().post(BASE + 'login/', {'correo': email, 'password': password}, format='json').status_code

    # ---- cambio propio
    def test_admin_y_superadmin_cambian_su_password(self):
        for cuenta in (self.admin, self.superadmin):
            self._como(cuenta)
            r = self.api.put(BASE + 'me/password/', {'password_actual': 'mala', 'password_nueva': NUEVA}, format='json')
            self.assertEqual(r.status_code, 400)
            self.assertIn('password_actual', r.data)
            r = self.api.put(BASE + 'me/password/', {'password_actual': CLAVE, 'password_nueva': '12345678'}, format='json')
            self.assertEqual(r.status_code, 400)
            r = self.api.put(BASE + 'me/password/', {'password_actual': CLAVE, 'password_nueva': NUEVA}, format='json')
            self.assertEqual(r.status_code, 200, r.data)
            self.assertEqual(self._login(cuenta.email, NUEVA), 200)

    def test_usuario_no_cambia_directo(self):
        self._como(self.usuario)
        r = self.api.put(BASE + 'me/password/', {'password_actual': CLAVE, 'password_nueva': NUEVA}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertEqual(self.api.put(BASE + '3-5/actualizar-password/', {'password': NUEVA}, format='json').status_code, 403)
        self.assertEqual(self.api.patch(BASE + '3-5/editar/', {'password': NUEVA}, format='json').status_code, 403)
        self.assertEqual(self._login(self.usuario.email, CLAVE), 200)

    # ---- solicitudes
    def test_flujo_solicitud_aprobada(self):
        self._como(self.usuario)
        r = self.api.post(BASE + 'solicitudes-password/crear/',
                          {'password_actual': CLAVE, 'password_nueva': NUEVA, 'motivo': 'La olvido seguido'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertNotIn('password_propuesta', r.data)
        codigo = r.data['codigo']
        self.assertEqual(self.api.get(BASE + 'solicitudes-password/listar/').status_code, 403)
        self.assertEqual(len(self.api.get(BASE + 'solicitudes-password/mias/').data), 1)
        # La propuesta se guarda hasheada
        self.assertTrue(FonoApp_Solicitud_Password.objects.get(codigo=codigo).password_propuesta.startswith('pbkdf2_'))

        self._como(self.admin)
        pendientes = self.api.get(BASE + 'solicitudes-password/listar/?estado=PENDIENTE').data
        self.assertEqual([s['codigo'] for s in pendientes], [codigo])
        self.assertEqual(self._login(self.usuario.email, NUEVA), 401)  # aún no aprobada
        r = self.api.patch(BASE + f'solicitudes-password/{codigo}/resolver/', {'accion': 'aprobar'}, format='json')
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['estado'], 'APROBADA')
        self.assertEqual(r.data['resuelta_por_nombre'], 'admin')
        self.assertEqual(self._login(self.usuario.email, NUEVA), 200)
        self.assertEqual(FonoApp_Solicitud_Password.objects.get(codigo=codigo).password_propuesta, '')
        # No se resuelve dos veces
        r = self.api.patch(BASE + f'solicitudes-password/{codigo}/resolver/', {'accion': 'rechazar'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_rechazo_y_validaciones(self):
        self._como(self.usuario)
        r = self.api.post(BASE + 'solicitudes-password/crear/', {'password_actual': 'mala', 'password_nueva': NUEVA}, format='json')
        self.assertEqual(r.status_code, 400)
        r = self.api.post(BASE + 'solicitudes-password/crear/', {'password_actual': CLAVE, 'password_nueva': '12345678'}, format='json')
        self.assertEqual(r.status_code, 400)
        primera = self.api.post(BASE + 'solicitudes-password/crear/', {'password_actual': CLAVE, 'password_nueva': NUEVA}, format='json').data
        segunda = self.api.post(BASE + 'solicitudes-password/crear/', {'password_actual': CLAVE, 'password_nueva': NUEVA + 'x'}, format='json').data
        self.assertEqual(FonoApp_Solicitud_Password.objects.get(codigo=primera['codigo']).estado, 'ANULADA')

        self._como(self.superadmin)
        r = self.api.patch(BASE + f'solicitudes-password/{segunda["codigo"]}/resolver/',
                           {'accion': 'rechazar', 'observacion': 'Confirme su identidad'}, format='json')
        self.assertEqual(r.data['estado'], 'RECHAZADA')
        self.assertEqual(self._login(self.usuario.email, CLAVE), 200)

        # Un admin no puede crear solicitudes (cambia la suya directo)
        self._como(self.admin)
        r = self.api.post(BASE + 'solicitudes-password/crear/', {'password_actual': CLAVE, 'password_nueva': NUEVA}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_olvido_responde_igual_y_no_revela_cuentas(self):
        anonimo = APIClient()
        url = BASE + 'solicitudes-password/olvido/'
        existe = anonimo.post(url, {'email': 'usuario@x.cl', 'password_nueva': NUEVA}, format='json')
        no_existe = anonimo.post(url, {'email': 'nadie@x.cl', 'password_nueva': NUEVA}, format='json')
        admin = anonimo.post(url, {'email': 'admin@x.cl', 'password_nueva': NUEVA}, format='json')
        self.assertEqual({existe.status_code, no_existe.status_code, admin.status_code}, {202})
        self.assertEqual(existe.data, no_existe.data)
        self.assertEqual(FonoApp_Solicitud_Password.objects.count(), 1)
        self.assertEqual(FonoApp_Solicitud_Password.objects.get().origen, 'LOGIN')
        self.assertEqual(anonimo.post(url, {'email': 'usuario@x.cl', 'password_nueva': '123'}, format='json').status_code, 400)
