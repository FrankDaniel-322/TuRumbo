"""Transformación determinista de respuestas; texto libre vía Entrevistador."""
from app.modelos import Perfil, Solicitud
from app.vocabulario import Vocabulario
from app.seguridad import necesita_apoyo, validar_texto


class Analista:
    def __init__(self, vocabulario: Vocabulario, entrevistador=None, opciones=None, regiones=None):
        self.vocabulario = vocabulario
        self.entrevistador = entrevistador
        self.opciones = opciones or {}
        self.regiones = regiones or {}

    def analizar(self, respuestas: Solicitud | dict) -> Perfil:
        r = Solicitud.model_validate(respuestas)
        textos = [r.preocupacion or '', r.preferencia or '', r.ciudad or ''] + r.intereses + r.fortalezas + [e.texto_libre or '' for e in r.escenarios]
        if any(necesita_apoyo(t) for t in textos):
            return Perfil(alerta_bienestar=True)
        for texto in textos:
            validar_texto(texto)
        entradas = list(r.intereses)
        evidencias = {}
        for escenario in r.escenarios:
            for opcion in escenario.opciones:
                clave = (escenario.id, opcion)
                if clave not in self.opciones:
                    raise ValueError('Opción no definida en las preguntas compartidas')
                entradas.extend(self.opciones[clave])
            # Las etiquetas extra del navegador no se consideran evidencia confiable.
            if escenario.texto_libre and self.entrevistador:
                reaccion = self.entrevistador.reaccionar(escenario.id, escenario.texto_libre)
                if reaccion['alerta_bienestar']:
                    return Perfil(alerta_bienestar=True)
                entradas.extend(reaccion['etiquetas'])
        intereses, desconocidos = self.vocabulario.resolver(entradas)
        fortalezas, desconocidas = self.vocabulario.resolver(r.fortalezas, fortalezas=True)
        for tag in intereses:
            evidencias[tag] = ['Interés declarado en la entrevista']
        presupuesto = r.presupuesto_mensual_soles
        if presupuesto is None and r.presupuesto_rango:
            limites = {'0-300': 300, '300-600': 600, '600-1000': 1000, '1000-1500': 1500}
            presupuesto = limites.get(r.presupuesto_rango)  # 'no-se' y rango abierto: desconocido
        return Perfil(intereses=intereses, fortalezas=fortalezas, desconocidos=desconocidos+desconocidas,
                      originales=entradas, evidencias=evidencias, notas=r.notas, grado=r.grado,
                      presupuesto_max_soles=presupuesto, preferencia=r.preferencia,
                      region=self.regiones.get(r.ciudad, r.ciudad), preocupacion=r.preocupacion,
                      exploratorio=not intereses)


def adaptar_perfil_csv(fila: dict) -> Solicitud:
    """Adaptador local: no realiza llamadas ni asigna valores faltantes."""
    return Solicitud(intereses=fila.get('intereses', '').split(';'),
                     fortalezas=fila.get('fortalezas', '').split(';'),
                     notas={k[5:]: v for k, v in fila.items() if k.startswith('nota_') and v},
                     grado=fila.get('grado'), ciudad=fila.get('ciudad'),
                     presupuesto_mensual_soles=fila.get('presupuesto_mensual_soles') or None,
                     preferencia=fila.get('preferencia'), preocupacion=fila.get('preocupacion'))
