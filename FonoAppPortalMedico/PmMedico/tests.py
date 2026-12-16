from django.test import TestCase
from rest_framework.test import APIClient

from PmMedico.models import PM_Profesional


class RenovarTokenProfesionalTests(TestCase):
    """POST /api/pm/medicos/token/renovar/ (usado por la app móvil)."""

    URL_LOGIN = '/api/pm/medicos/login/'
    URL_RENOVAR = '/api/pm/medicos/token/renovar/'
    PASSWORD = 'ClaveSegura.2026'

    def setUp(self):
        self.api = APIClient()
        self.profesional = PM_Profesional.objects.crear_profesional(
            nombres='Ana', apellidos='Pérez', rut='11111111-1',
            email='ana@correo.cl', telefono='+56912345678', password=self.PASSWORD,
        )

    def _login(self):
        respuesta = self.api.post(
            self.URL_LOGIN, {'identificador': 'ana@correo.cl', 'password': self.PASSWORD}, format='json'
        )
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.data

    def test_refresh_valido_entrega_access_que_autentica(self):
        refresh = self._login()['refresh']
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': refresh}, format='json')
        self.assertEqual(respuesta.status_code, 200)
        self.assertIn('access', respuesta.data)

        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {respuesta.data['access']}")
        self.assertEqual(self.api.get('/api/pm/medicos/perfil/').status_code, 200)

    def test_refresh_invalido_responde_401(self):
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': 'no-es-un-token'}, format='json')
        self.assertEqual(respuesta.status_code, 401)

    def test_sin_refresh_responde_400(self):
        self.assertEqual(self.api.post(self.URL_RENOVAR, {}, format='json').status_code, 400)

    def test_cuenta_inactiva_no_renueva(self):
        refresh = self._login()['refresh']
        PM_Profesional.objects.filter(pk=self.profesional.pk).update(estado_cuenta_profesional=False)
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': refresh}, format='json')
        self.assertEqual(respuesta.status_code, 401)

    def test_refresh_de_paciente_no_sirve_para_profesional(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        refresh = RefreshToken()
        refresh['id_cliente'] = 1
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': str(refresh)}, format='json')
        self.assertEqual(respuesta.status_code, 401)
