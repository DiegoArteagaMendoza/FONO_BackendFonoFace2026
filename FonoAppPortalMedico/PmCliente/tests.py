from datetime import date

from django.test import TestCase
from rest_framework.test import APIClient

from PmCliente.models import PmCliente


class RenovarTokenClienteTests(TestCase):
    """POST /api/pm/clientes/token/renovar/ (usado por la app móvil)."""

    URL_LOGIN = '/api/pm/clientes/login/'
    URL_RENOVAR = '/api/pm/clientes/token/renovar/'
    PASSWORD = 'ClaveSegura.2026'

    def setUp(self):
        self.api = APIClient()
        self.cliente = PmCliente.objects.crear_cliente(
            nombres='Luis', apellidos='Soto', rut='22222222-2', fecha_nacimiento=date(1990, 1, 1),
            email='luis@correo.cl', telefono='+56987654321', password=self.PASSWORD,
        )

    def _login(self):
        respuesta = self.api.post(
            self.URL_LOGIN, {'identificador': 'luis@correo.cl', 'password': self.PASSWORD}, format='json'
        )
        self.assertEqual(respuesta.status_code, 200)
        return respuesta.data

    def test_refresh_valido_entrega_access_que_autentica(self):
        refresh = self._login()['refresh']
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': refresh}, format='json')
        self.assertEqual(respuesta.status_code, 200)

        self.api.credentials(HTTP_AUTHORIZATION=f"Bearer {respuesta.data['access']}")
        self.assertEqual(self.api.get('/api/pm/clientes/perfil/').status_code, 200)

    def test_refresh_invalido_responde_401(self):
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': 'basura'}, format='json')
        self.assertEqual(respuesta.status_code, 401)

    def test_cuenta_inactiva_no_renueva(self):
        refresh = self._login()['refresh']
        PmCliente.objects.filter(pk=self.cliente.pk).update(estado=False)
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': refresh}, format='json')
        self.assertEqual(respuesta.status_code, 401)

    def test_refresh_de_profesional_no_sirve_para_paciente(self):
        from rest_framework_simplejwt.tokens import RefreshToken

        refresh = RefreshToken()
        refresh['id_profesional'] = self.cliente.pk
        respuesta = self.api.post(self.URL_RENOVAR, {'refresh': str(refresh)}, format='json')
        self.assertEqual(respuesta.status_code, 401)
