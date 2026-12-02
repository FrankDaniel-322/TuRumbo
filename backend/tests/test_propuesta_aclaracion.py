"""La propuesta documental no modifica el contrato ni las rutas actuales."""
import json
from pathlib import Path
import pytest
from app.contrato_publico import OrientacionPublica,ApoyoPublico,ErrorPublico

RUTA=Path(__file__).resolve().parents[2]/'docs/ejemplos-aclaracion-propuesta.json'
CAMPOS={'necesita_aclaracion','pregunta_aclaracion','opciones_aclaracion','motivo_aclaracion',
        'pregunta_id','preguntas_realizadas','max_preguntas','finalizada','motivo_fin'}


@pytest.mark.parametrize('indice',range(7))
def test_propuesta_conserva_proyeccion_y_solo_usa_tipos_verificables(indice):
    documento=json.loads(RUTA.read_text(encoding='utf-8'))
    assert documento['estado']=='propuesta_http_con_nucleo_local_implementado' and len(documento['casos'])==7
    caso=documento['casos'][indice]
    respuesta=caso['respuesta_propuesta']
    modelos={'orientacion':OrientacionPublica,'apoyo':ApoyoPublico,'error':ErrorPublico}
    base={k:v for k,v in respuesta.items() if k not in CAMPOS}
    modelos[base['estado']].model_validate(base)
    if CAMPOS & respuesta.keys():
        assert respuesta.keys() & CAMPOS==CAMPOS
        assert caso['consulta_propuesta']['ofrecer_aclaracion']
        assert base['estado']=='orientacion' and respuesta['necesita_aclaracion'] is True
        assert isinstance(respuesta['pregunta_aclaracion'],str)
        assert respuesta['motivo_aclaracion'] in ('empate','informacion_insuficiente')
        assert len(respuesta['opciones_aclaracion'])==2
        tipos={c['tipo'] for c in base['caminos']}
        for opcion in respuesta['opciones_aclaracion']:
            assert opcion['etiqueta'] in tipos
            assert set(opcion)=={'id','etiqueta'} and opcion['id'] in ('o1','o2')
        assert respuesta['preguntas_realizadas']==1 and respuesta['max_preguntas']==3
    if base['estado']=='orientacion':
        assert all(c['carrera_id'].startswith('DEMO-') for c in base['caminos'])
        assert not {'perfil','puntaje','latencias','evidencias','notas'} & base.keys()
    else:
        assert not CAMPOS & respuesta.keys()
