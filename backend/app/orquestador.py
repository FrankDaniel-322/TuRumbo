"""Flujo modular; el Buscador y el catálogo autorizado son dependencias del Rol A."""
import time
from copy import deepcopy
from app.agentes.interfaces import Buscador
from app.llm import LLMError, presupuesto_llm
from app.modelos import Solicitud, Carrera
from app.agentes.entrevistador import APOYO
from app.agentes.explicador import Explicador
from app.agentes.verificador import verificar_datos
from app.seguridad import necesita_apoyo, validar_texto


class ErrorOrientacion(Exception):
    """No fue posible producir una orientación verificada."""


class Orquestador:
    def __init__(self, analista, buscador: Buscador, explicador, verificador, catalogo,
                 *, segundos=30, max_llamadas=6):
        if segundos <= 0 or max_llamadas < 0:
            raise ValueError('Presupuesto inválido')
        self.analista, self.buscador = analista, buscador
        self.explicador, self.verificador = explicador, verificador
        self.catalogo = deepcopy(catalogo)
        self.segundos, self.max_llamadas = segundos, max_llamadas

    def orientar(self, entrada):
        inicio = time.perf_counter()
        tiempos = {}
        r = Solicitud.model_validate(entrada)
        textos_usuario = [r.preocupacion or '', r.preferencia or '', r.ciudad or ''] + r.intereses + r.fortalezas
        textos_usuario += [e.texto_libre or '' for e in r.escenarios]
        if any(necesita_apoyo(t) for t in textos_usuario):
            return {'estado': 'apoyo', 'mensaje': APOYO, 'verificado': False, 'llamadas': 0}
        for texto in textos_usuario:
            validar_texto(texto)

        def medir(nombre, funcion):
            antes = time.perf_counter()
            try:
                return funcion()
            finally:
                tiempos[nombre] = tiempos.get(nombre, 0) + time.perf_counter() - antes

        with presupuesto_llm(self.segundos, self.max_llamadas) as presupuesto:
            perfil = medir('analista', lambda: self.analista.analizar(r))
            # Alertas detectadas por modelo también interrumpen antes del Buscador.
            if getattr(perfil, 'alerta_bienestar', False):
                return {'estado': 'apoyo', 'mensaje': APOYO, 'verificado': False, 'llamadas': presupuesto.llamadas}
            carreras = medir('buscador', lambda: [Carrera.model_validate(c) for c in self.buscador.buscar(perfil)])
            verificar_datos(carreras, self.catalogo)
            correcciones = []
            respaldo = False
            for intento in range(3):
                try:
                    textos = medir('explicador', lambda: self.explicador.explicar(perfil, carreras, correcciones))
                    revision = medir('verificador', lambda: self.verificador.verificar(perfil, carreras, textos))
                    if revision.aprobado and time.perf_counter() - inicio <= self.segundos:
                        break
                    correcciones = revision.correcciones
                except (LLMError, ValueError):
                    correcciones = ['Genera una explicación sin afirmaciones no verificables']
            else:
                respaldo = True
                textos = Explicador.respaldo(perfil, carreras)
                # El respaldo solo usa reglas locales; una API caída no puede impedirlo.
                from app.agentes.verificador import Verificador
                revision = Verificador().verificar(perfil, carreras, textos)
                if not revision.aprobado:
                    raise ErrorOrientacion('No se pudo verificar una respuesta segura')
            verificar_datos(carreras, self.catalogo)
            return {'estado': 'completado', 'perfil': perfil.model_dump(),
                    'caminos': [c.model_dump() for c in carreras], 'textos': textos.model_dump(),
                    'verificado': revision.aprobado, 'respaldo': respaldo,
                    'correcciones': intento, 'llamadas': presupuesto.llamadas,
                    'latencia_componentes': tiempos, 'latencia_total': time.perf_counter() - inicio}
