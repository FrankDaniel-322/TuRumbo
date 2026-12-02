"""Ciclo completo con catálogo independiente y diagnóstico simulado; ninguna API."""
import argparse
import json
from app.aclaraciones import SesionAclaracion, TIPOS
from app.agentes.analista import Analista
from app.agentes.buscador import Buscador
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador
from app.conocimiento import CatalogoEnMemoria
from app.orquestador import Orquestador
from app.vocabulario import Vocabulario


def crear_demo():
    datos={f'DEMO-{i}': {'nombre':f'Ruta de ensayo independiente {i}',
        'tipo':'Carrera universitaria' if i==2 else 'Programa técnico',
        'area':'Área ficticia','duracion_anios':2,'pension_mensual_min_soles_ref':0,
        'pension_mensual_max_soles_ref':175,'requisitos':'Condición ficticia',
        'cursos_relacionados':'Curso de ensayo','intereses_afines':'crear prototipos; explorar materiales',
        'salidas_laborales':'Actividad de ensayo','opcion_publica_o_gratuita':True}
        for i in range(1,4)}
    repo=CatalogoEnMemoria(datos)
    flujo=Orquestador(Analista(Vocabulario({'crear prototipos','explorar materiales'})),
        Buscador(repo),Explicador(),Verificador(),repositorio=repo)
    return flujo


def diagnostico_demo(perfil,carreras):
    """Simula el adaptador de A; no se utiliza como diagnóstico de producción."""
    datos=[c.datos_catalogo for c in carreras]
    candidatos=[('preferencia',not perfil.preferencia,
                 sorted({TIPOS[d['tipo']] for d in datos if d['tipo'] in TIPOS})),
                ('intereses',not perfil.intereses,
                 sorted({t.strip() for d in datos for t in d['intereses_afines'].split(';')})),
                ('presupuesto_max_soles',perfil.presupuesto_max_soles is None,
                 sorted({d[k] for d in datos for k in ('pension_mensual_min_soles_ref','pension_mensual_max_soles_ref')}))]
    return {'ambiguedades':[{'campo':campo,'motivo':'informacion_insuficiente','valores_autorizados':valores}
        for campo,pendiente,valores in candidatos if pendiente and 2<=len(valores)<=8]}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--max-preguntas',type=int,choices=range(4))
    parser.add_argument('--omitir-en',type=int,choices=range(1,4))
    parser.add_argument('--sin-aclaraciones',action='store_true')
    args=parser.parse_args()
    flujo=crear_demo()
    resultado=flujo.orientar({})
    sesion=SesionAclaracion(flujo,resultado,diagnosticar=diagnostico_demo,
        habilitar=not args.sin_aclaraciones,max_preguntas=args.max_preguntas)
    respuestas=0
    for _ in range(3):
        estado=sesion.estado_publico()
        if not estado['necesita_aclaracion']:
            break
        if args.omitir_en==estado['preguntas_realizadas']:
            sesion.continuar({'pregunta_id':estado['pregunta_id'],'omitir':True})
        else:
            sesion.continuar({'pregunta_id':estado['pregunta_id'],
                'opcion_id':estado['opciones_aclaracion'][0]['id']})
            respuestas+=1
    print(json.dumps({'datos':'sinteticos_independientes','preguntas':sesion.estado_publico()['preguntas_realizadas'],
        'respuestas':respuestas,'motivo_fin':sesion.estado_publico()['motivo_fin'],
        'verificado':sesion.resultado_publico()['verificado'],'llamadas_llm':0}))


if __name__=='__main__':
    main()
