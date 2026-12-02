import csv
import json
import pytest
import pandas as pd
from app.catalogo_manantial import convertir_carrera, vocabulario_manantial, RUTA_CARRERAS, RUTA_PERFILES
from app.conocimiento import CatalogoEnMemoria
from app.agentes.buscador import Buscador
from app.agentes.analista import Analista, adaptar_perfil_csv
from app.agentes.explicador import Explicador
from app.agentes.verificador import Verificador, verificar_datos
from app.modelos import Carrera, Perfil
from app.orquestador import Orquestador
from app.integracion import crear_orientacion_local
from app.motor_afinidad import cruzar, asequibilidad
from app.contrato_publico import orientacion_publica, reaccion_publica, error_publico


def construir_sintetico():
    datos = {}
    for i in range(1,4):
        clave, contenido = convertir_carrera({
            'id': f'DEMO-{i}', 'nombre': f'Ruta ficticia {i}', 'tipo': 'Programa técnico',
            'area': 'Área de ensayo', 'duracion_anios':'2','pension_mensual_min_soles_ref':'25',
            'pension_mensual_max_soles_ref':'175','requisitos':'Condición ficticia de ensayo',
            'cursos_relacionados':'Curso de ensayo','intereses_afines':'crear prototipos',
            'salidas_laborales':'Actividad ficticia'})
        datos[clave]=contenido
    repo=CatalogoEnMemoria(datos)
    flujo=Orquestador(Analista(vocabulario_manantial(repo)),Buscador(repo),Explicador(),Verificador(),repositorio=repo)
    return flujo


def test_flujo_real_con_catalogo_sintetico_y_proyeccion():
    f=construir_sintetico()
    r=f.orientar({'intereses':['crear prototipos']})
    publico=orientacion_publica(r)
    assert len(publico['caminos'])==3 and publico['verificado']
    assert 'crear prototipos' in publico['caminos'][0]['por_que_tu']
    assert not {'perfil','latencia_total','llamadas','puntaje'} & set(publico)
    assert all('puntaje' not in c and 'evidencias' not in c for c in publico['caminos'])
    assert all(not c['opcion_para_explorar'] for c in publico['caminos'])


def test_exploracion_llega_al_contrato():
    r=orientacion_publica(construir_sintetico().orientar({}))
    assert all(c['opcion_para_explorar'] for c in r['caminos'])


@pytest.mark.parametrize('entrada,esperado', [({},None),({'presupuesto_mensual_soles':0},0),
    ({'presupuesto_rango':'1500+'},None),({'presupuesto_rango':'no-se'},None),
    ({'presupuesto_rango':'600-1000'},1000),({'presupuesto_rango':'600-1000','presupuesto_mensual_soles':0},0)])
def test_presupuesto(entrada,esperado):
    f=construir_sintetico();p=f.analista.analizar(entrada)
    assert p.presupuesto_max_soles==esperado
    assert len(f.buscador.buscar(p))==3


def test_criterios_ausentes_caracteriza_motor_sin_modificar_formula():
    f=construir_sintetico()
    tabla=cruzar(pd.DataFrame.from_dict(f.catalogo,orient='index'),{})
    assert pd.isna(tabla.iloc[0]['afinidad_academica'])
    assert 'asequibilidad' in tabla.iloc[0]['no_evaluados']
    # Corrección publicada por A: los criterios ausentes no puntúan como cero.
    assert pd.isna(tabla.iloc[0]['afinidad_intereses'])
    assert pd.isna(tabla.iloc[0]['afinidad_fortalezas'])
    assert 'intereses' in tabla.iloc[0]['no_evaluados']
    assert 'fortalezas' in tabla.iloc[0]['no_evaluados']
    assert asequibilidad(0,25,175)[1]==0
    assert asequibilidad(None,25,175)[1] is None


def test_preocupacion_no_cambia_ranking_y_solo_modifica_explicacion():
    f=construir_sintetico()
    a=f.orientar({'intereses':['crear prototipos'],'preocupacion':'Me preocupa el costo'})
    b=f.orientar({'intereses':['crear prototipos'],'preocupacion':'Me preocupa lo que espera mi familia'})
    assert a['caminos']==b['caminos']
    assert a['textos']['respuesta_preocupacion']!=b['textos']['respuesta_preocupacion']


def test_carrera_bool_estricto_y_datos_alterados_bloqueados():
    f=construir_sintetico();c=f.buscador.buscar(Perfil())[0]
    with pytest.raises(ValueError):
        Carrera(**{**c.model_dump(),'opcion_para_explorar':'false'})
    c.datos_catalogo['duracion_anios']=99
    with pytest.raises(ValueError):
        verificar_datos([c],f.catalogo)


def test_apoyo_y_errores_no_exponen_internos():
    f=construir_sintetico()
    r=orientacion_publica(f.orientar({'preocupacion':'No quiero vivir'}))
    assert set(r)=={'estado','mensaje'} and r['estado']=='apoyo'
    assert reaccion_publica({'frase':'Gracias por compartirlo.','etiquetas':[],'alerta_bienestar':False})['estado']=='reaccion'
    assert set(error_publico('ENTRADA_INVALIDA'))=={'estado','codigo','mensaje'}


def test_ejemplos_publicos_sinteticos_cumplen_contrato():
    from pathlib import Path
    from app.contrato_publico import OrientacionPublica, ApoyoPublico, ReaccionPublica, ErrorPublico
    modelos={'orientacion':OrientacionPublica,'apoyo':ApoyoPublico,'reaccion':ReaccionPublica,'error':ErrorPublico}
    documento=json.loads((Path(__file__).resolve().parents[2]/'docs/ejemplos-api.json').read_text(encoding='utf-8'))
    assert len(documento['casos'])==8
    for caso in documento['casos']:
        modelos[caso['respuesta']['estado']].model_validate(caso['respuesta'])
        for c in caso['respuesta'].get('caminos',[]):
            assert c['carrera_id'].startswith('DEMO-')


@pytest.mark.skipif(not RUTA_CARRERAS.exists() or not RUTA_PERFILES.exists(),reason='CSV solo locales')
def test_diez_perfiles_flujo_completo_local_sin_proveedor():
    flujo=crear_orientacion_local()
    with RUTA_PERFILES.open(encoding='utf-8-sig',newline='') as archivo:
        filas=list(csv.DictReader(archivo))
    assert len(filas)==10
    for fila in filas:
        r=flujo.orientar(adaptar_perfil_csv(fila))
        assert r['verificado'] and r['llamadas']==0
        assert len(r['caminos'])==3
        carreras=[Carrera.model_validate(c) for c in r['caminos']]
        verificar_datos(carreras,flujo.repositorio.obtener([c.carrera_id for c in carreras]))
        assert len(orientacion_publica(r)['caminos'])==3
    assert reaccion_publica(flujo.reaccionar('e1','Me interesa explorar'))['etiquetas']==[]
