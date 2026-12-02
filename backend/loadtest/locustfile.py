"""Carga HTTP contra el servidor ficticio, sin proveedores externos."""
from locust import HttpUser, task, between


class EstudianteSimulado(HttpUser):
    wait_time = between(0.1, 0.3)

    @task(2)
    def reaccionar(self):
        with self.client.post('/demo/reaccion', name='reaccion_simulada',
                              timeout=35, catch_response=True) as respuesta:
            if respuesta.status_code != 200:
                respuesta.failure('Error HTTP o timeout en reacción simulada')
            elif 'etiquetas' not in respuesta.json():
                respuesta.failure('Respuesta de reacción incompleta')

    @task(1)
    def orientar(self):
        with self.client.post('/demo/orientar', name='orientacion_simulada',
                              timeout=35, catch_response=True) as respuesta:
            if respuesta.status_code != 200:
                respuesta.failure('Error HTTP o timeout del servidor simulado')
            elif not respuesta.json().get('verificado'):
                respuesta.failure('Resultado no verificado')
