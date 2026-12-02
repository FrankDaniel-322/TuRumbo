"""Única definición del flujo oficial, sin checkpoints ni almacenes persistentes."""
import time
from langgraph.graph import StateGraph, START, END
from .estado import Estado, EntradaGrafo, Contexto
from .nodos import Nodos


def crear_grafo(dependencias):
    nodos = Nodos(dependencias)
    g = StateGraph(Estado, input_schema=EntradaGrafo, context_schema=Contexto)
    nombres = ['validacion', 'guardrails', 'enrutamiento', 'entrevistador', 'analista',
               'buscador', 'explicador', 'verificador', 'correccion', 'respaldo', 'resultado', 'apoyo']
    for nombre in nombres:
        g.add_node(nombre, nodos.envolver(nombre))
    g.add_edge(START, 'validacion')
    g.add_edge('validacion', 'guardrails')
    g.add_conditional_edges('guardrails', lambda s: 'apoyo' if s['bienestar'] else 'enrutamiento',
                            {'apoyo': 'apoyo', 'enrutamiento': 'enrutamiento'})
    g.add_conditional_edges('enrutamiento', lambda s: 'entrevistador' if s['tipo'] == 'reaccion' else 'analista',
                            {'entrevistador': 'entrevistador', 'analista': 'analista'})
    g.add_conditional_edges('entrevistador', lambda s: 'apoyo' if s['bienestar'] else 'resultado',
                            {'apoyo': 'apoyo', 'resultado': 'resultado'})
    g.add_conditional_edges('analista', lambda s: 'apoyo' if s['bienestar'] else 'buscador',
                            {'apoyo': 'apoyo', 'buscador': 'buscador'})
    g.add_edge('buscador', 'explicador')
    g.add_edge('explicador', 'verificador')

    def evaluar(s):
        if s['revision']['aprobado'] and time.perf_counter() - s['inicio'] <= s['segundos']:
            return 'resultado'
        return 'correccion' if s['correcciones'] < 2 and nodos.disponible(s) else 'respaldo'

    g.add_conditional_edges('verificador', evaluar,
                            {'resultado': 'resultado', 'correccion': 'correccion', 'respaldo': 'respaldo'})
    g.add_edge('correccion', 'explicador')
    g.add_edge('respaldo', 'resultado')
    g.add_edge('resultado', END)
    g.add_edge('apoyo', END)
    return g.compile(checkpointer=False)
