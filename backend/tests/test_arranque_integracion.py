"""Regresiones de arranque aislado: fixtures sin claves y barreras de datos."""
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import api_integracion as arranque
from app.dialogo import BancoPreguntas


@pytest.fixture(autouse=True)
def entorno(monkeypatch):
    for nombre in ('TURUMBO_MODO_IA', 'TURUMBO_CATALOGO_SINTETICO', 'TURUMBO_BANCO_PREGUNTAS',
                   'TURUMBO_ENV_FILE', 'TURUMBO_DATOS_DIR'):
        monkeypatch.delenv(nombre, raising=False)
    monkeypatch.setenv('LLM_EXTERNAL_APPROVED', 'false')


def test_demo_independiente_completa_sin_csv_credenciales_ni_llamadas(monkeypatch):
    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'true')
    monkeypatch.setenv('TURUMBO_DATOS_DIR', 'ruta-privada-que-no-debe-abrirse')
    def prohibido(*args, **kwargs):
        raise AssertionError('No debe cargar CSV ni credenciales')
    monkeypatch.setattr(arranque, 'crear_orientacion_local', prohibido)
    monkeypatch.setattr(arranque, 'combinar_entorno_externo_seguro', prohibido)
    app = arranque.crear_api()
    with TestClient(app) as cliente:
        assert cliente.get('/api/salud').json()['orientacion_disponible'] is True
        estado = cliente.post('/api/conversaciones').json()
        assert estado['banco']['demostracion'] is True
        identificador = estado['conversacion_id']
        while estado['siguiente_pregunta'] is not None:
            pregunta = estado['siguiente_pregunta']
            respuesta = cliente.post(f'/api/conversaciones/{identificador}/respuestas', json={
                'turno_id': estado['turno_id'], 'pregunta_id': pregunta['id'], 'omitir': True,
            })
            assert respuesta.status_code == 200
            estado = respuesta.json()
        salida = cliente.post(f'/api/conversaciones/{identificador}/orientar')
        assert salida.status_code == 200
        resultado = salida.json()['resultado']
        assert resultado['verificado'] is True
        assert all(c['carrera_id'].startswith('SYN-') for c in resultado['caminos'])
        assert 'perfil' not in resultado
        assert cliente.get('/api/demo/P01').status_code == 503
        assert cliente.get('/api/tutor').status_code == 503
        assert not app.state.flujo.explicador.autorizar_envio
        assert not app.state.flujo.verificador.autorizar_envio


def test_banco_definitivo_bloqueado_antes_de_abrir_credenciales(monkeypatch):
    monkeypatch.setenv('TURUMBO_MODO_IA', 'externo_sintetico')
    monkeypatch.setenv('TURUMBO_BANCO_PREGUNTAS', str(arranque.RUTA_BANCO_POR_DEFECTO))
    def prohibido(*args, **kwargs):
        raise AssertionError('No debe abrir credenciales ni catálogo')
    monkeypatch.setattr(arranque, 'combinar_entorno_externo_seguro', prohibido)
    monkeypatch.setattr(arranque, 'crear_catalogo_laboratorio', prohibido)
    with pytest.raises(ValueError, match='banco independiente'):
        arranque.crear_api()


def test_datos_externos_al_worktree_solo_en_modo_local(monkeypatch, tmp_path):
    llamadas = {}
    def flujo_local(**kwargs):
        llamadas.update(kwargs)
        return object()
    monkeypatch.setenv('TURUMBO_DATOS_DIR', str(tmp_path))
    monkeypatch.setattr(arranque, 'crear_orientacion_local', flujo_local)
    monkeypatch.setattr(arranque, '_cargar_perfiles', lambda ruta: llamadas.update(perfiles=ruta) or {})
    app = arranque.crear_api()
    assert llamadas['ruta'] == tmp_path / 'manantial-carreras.csv'
    assert llamadas['perfiles'] == tmp_path / 'manantial-perfiles.csv'
    assert llamadas['modo_ia'] == 'determinista'
    assert app.state.banco.total_preguntas == 11
    assert app.state.banco.demostracion is False
    assert llamadas['opciones'] == BancoPreguntas.cargar(arranque.RUTA_BANCO_POR_DEFECTO).mapa_opciones()


def test_nube_ignora_directorio_restringido_y_utiliza_env_solo_en_backend(monkeypatch, tmp_path):
    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'true')
    local = arranque.crear_api().state.flujo
    monkeypatch.setenv('TURUMBO_MODO_IA', 'externo_sintetico')
    monkeypatch.setenv('TURUMBO_DATOS_DIR', 'no-abrir-datos-restringidos')
    ruta_env = tmp_path / '.env'
    monkeypatch.setenv('TURUMBO_ENV_FILE', str(ruta_env))
    llamadas = {}
    def entorno_seguro(ruta):
        llamadas['env'] = ruta
        return {'LLM_EXTERNAL_APPROVED': 'true', 'OPENROUTER_API_KEY': 'credencial-ficticia-no-utilizable'}
    def externo(catalogo, **kwargs):
        llamadas['ids'] = list(catalogo.snapshot())
        llamadas['opciones'] = kwargs['opciones']
        assert kwargs['env']['LLM_ENTREVISTADOR_MODEL'] == 'openai/gpt-oss-120b'
        assert kwargs['env']['LLM_ANALISTA_MODEL'] == 'openai/gpt-oss-20b'
        assert kwargs['env']['LLM_FALLBACK_PROVIDER'] == 'openrouter'
        assert kwargs['env']['LLM_FALLBACK_MODEL'] == 'baidu/ernie-5.5-flash-preview:free'
        assert kwargs['vocabulario'].alias_aprobados
        assert 'low' in kwargs['env']['LLM_MODEL_CAPABILITIES']
        return local
    def prohibido(*args, **kwargs):
        raise AssertionError('No abrir CSV ni perfiles en modo nube')
    monkeypatch.setattr(arranque, 'combinar_entorno_externo_seguro', entorno_seguro)
    monkeypatch.setattr(arranque, 'crear_orientacion_externa_sintetica', externo)
    monkeypatch.setattr(arranque, 'crear_orientacion_local', prohibido)
    monkeypatch.setattr(arranque, '_cargar_perfiles', prohibido)
    app = arranque.crear_api()
    assert llamadas['env'] == ruta_env
    assert all(cid.startswith('SYN-') for cid in llamadas['ids'])
    assert app.state.perfiles == {}
    assert app.state.banco.demostracion is True


def test_http_expone_reformulacion_abierta_y_recupera_entrada_retenida(monkeypatch):
    from types import SimpleNamespace
    import json
    from app.agentes.analista import Analista
    from app.agentes.buscador import Buscador
    from app.agentes.entrevistador import Entrevistador
    from app.agentes.explicador import Explicador
    from app.agentes.verificador import Verificador
    from app.chat_interactivo import ALIAS_EVALUACION_SINTETICA, crear_catalogo_evaluacion_sintetico
    from app.llm import LLMClient, LLMConfig
    from app.main import crear_app
    from app.orquestador import Orquestador
    from app.vocabulario import Vocabulario

    banco = BancoPreguntas.cargar(Path(arranque.__file__).resolve().parents[1] / 'fixtures/banco-evaluacion-sintetico.json')
    catalogo = crear_catalogo_evaluacion_sintetico()
    etiquetas = {t.strip() for d in catalogo.snapshot().values() for t in str(d.get('intereses_afines', '')).split(';') if t.strip()}
    etiquetas.update(t for p in banco.todas_las_preguntas() for o in p.alternativas for t in o.etiquetas)
    vocab = Vocabulario(etiquetas, alias_aprobados={k: [x for x in v if x in etiquetas] for k, v in ALIAS_EVALUACION_SINTETICA.items() if any(x in etiquetas for x in v)})

    secuencia = [
        json.dumps({
            'intencion': 'respuesta_parcial',
            'actividades_declaradas': ['algo con sonidos'],
            'etiquetas': [],
            'retirar_etiquetas': [],
            'requiere_conservar_turno': True,
            'profundizar': True,
            'frase': 'Buena pista inicial.',
            'respuesta_duda': '',
            'transicion': 'Exploremos un detalle sobre eso.',
            'reformulacion': '¿Qué te llama más de escuchar o crear sonidos?',
            'redaccion_id': 'base',
            'alerta_bienestar': False,
        }, ensure_ascii=False),
        ConnectionError('429 temporal simulado'),
        json.dumps({
            'intencion': 'responder',
            'actividades_declaradas': ['escuchar música'],
            'etiquetas': ['música y sonido'],
            'retirar_etiquetas': [],
            'requiere_conservar_turno': False,
            'profundizar': False,
            'frase': 'Anotado tu gusto por la música.',
            'respuesta_duda': '',
            'transicion': 'Pasemos al siguiente escenario.',
            'reformulacion': '',
            'redaccion_id': 'base',
            'alerta_bienestar': False,
        }, ensure_ascii=False),
    ]

    class TransporteMixto:
        def __init__(self):
            self.chat = self
            self.completions = self
            self._idx = 0

        def create(self, **kwargs):
            item = secuencia[self._idx]
            self._idx += 1
            if isinstance(item, Exception):
                raise item
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=item))], usage=None)

    cli = LLMClient(LLMConfig('stub', 'k', attempts=1), TransporteMixto())
    ent = Entrevistador(cli, vocab.intereses, vocabulario=vocab)
    flujo = Orquestador(Analista(vocab, ent, opciones=banco.mapa_opciones()), Buscador(catalogo), Explicador(), Verificador(), repositorio=catalogo, entrevistador=ent)
    app = crear_app(flujo, perfiles={}, banco=banco, modo_ia='externo_sintetico')
    with TestClient(app) as cliente:
        ini = cliente.post('/api/conversaciones').json()
        cid = ini['conversacion_id']

        r1 = cliente.post(f'/api/conversaciones/{cid}/respuestas', json={
            'turno_id': ini['turno_id'], 'pregunta_id': 'e1', 'texto_libre': 'algo con musica',
        }).json()
        assert r1['esperando_respuesta_misma_pregunta'] is True
        assert r1['siguiente_pregunta']['es_reformulacion_abierta'] is True

        r2 = cliente.post(f'/api/conversaciones/{cid}/respuestas', json={
            'turno_id': r1['turno_id'], 'pregunta_id': 'e1', 'texto_libre': 'me gusta escuchar música tranquila',
        }).json()
        assert r2['siguiente_pregunta']['entrada_retenida'] is True
        assert r2['progreso']['respondidas'] == 0

        estado_get = cliente.get(f'/api/conversaciones/{cid}').json()
        assert estado_get['siguiente_pregunta']['entrada_retenida'] is True

        r3 = cliente.post(f'/api/conversaciones/{cid}/respuestas', json={
            'turno_id': estado_get['turno_id'], 'pregunta_id': 'e1', 'texto_libre': 'reintentar',
        }).json()
        assert r3['progreso']['respondidas'] == 1
        assert r3['siguiente_pregunta']['id'] == 'e2'


def _escribir_fixtures_manantial_tmp(directorio: Path) -> None:
    import csv

    encabezados_carreras = [
        'id', 'nombre', 'tipo', 'area', 'duracion_anios',
        'pension_mensual_min_soles_ref', 'pension_mensual_max_soles_ref',
        'requisitos', 'cursos_relacionados', 'intereses_afines', 'salidas_laborales',
    ]
    areas = [
        ('tecnología y sistemas', 'tecnología;programación;software;ingeniería'),
        ('arte y diseño', 'arte;diseño;música y sonido;creatividad'),
        ('salud y bienestar', 'salud;biología;medicina;cuidado'),
        ('gestión y negocios', 'administración;finanzas;negocios;liderazgo'),
    ]
    with (directorio / 'manantial-carreras.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(encabezados_carreras)
        for idx in range(1, 41):
            area, intereses = areas[(idx - 1) % len(areas)]
            w.writerow([
                f'C{idx:02d}',
                f'Carrera Prueba {idx:02d}',
                'técnica' if idx % 2 else 'universitaria',
                area,
                3 if idx % 2 else 5,
                350,
                650,
                'Secundaria completa',
                'Matemática;Comunicación',
                intereses,
                'Asistente técnico;Analista junior',
            ])

    encabezados_perfiles = [
        'id', 'grado', 'ciudad', 'intereses', 'fortalezas',
        'nota_Matemática', 'nota_Comunicación', 'nota_Ciencia y Tecnología', 'nota_Arte y Cultura',
        'presupuesto_mensual_soles', 'preferencia', 'preocupacion',
    ]
    with (directorio / 'manantial-perfiles.csv').open('w', encoding='utf-8', newline='') as f:
        w = csv.writer(f)
        w.writerow(encabezados_perfiles)
        for idx in range(1, 11):
            _, intereses = areas[(idx - 1) % len(areas)]
            w.writerow([
                f'P{idx:02d}', '5to', 'Lima', intereses, 'colaboración',
                'A', 'A', 'B', 'A', '600', 'técnica', 'Costo mensual',
            ])


def test_fase1_manantial_con_directorio_secreto_no_expone_csv(monkeypatch, tmp_path):
    _escribir_fixtures_manantial_tmp(tmp_path)
    monkeypatch.setenv('TURUMBO_DATOS_DIR', str(tmp_path))
    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'false')
    monkeypatch.setenv('TURUMBO_MODO_IA', 'determinista')

    app = arranque.crear_api()
    with TestClient(app) as cliente:
        salud = cliente.get('/api/salud')
        assert salud.status_code == 200
        assert set(salud.json()) == {'estado', 'orientacion_disponible', 'demo_disponible'}
        assert salud.json() == {'estado': 'ok', 'orientacion_disponible': True, 'demo_disponible': True}
        assert salud.headers['X-TuRumbo-IA-Modo'] == 'determinista'
        assert salud.headers['X-TuRumbo-Catalogo'] == 'manantial'

        assert cliente.get('/data/manantial-carreras.csv').status_code == 404
        assert cliente.get('/etc/secrets/manantial-carreras.csv').status_code == 404

        tutor = cliente.get('/api/tutor')
        assert tutor.status_code == 200
        perfiles = tutor.json()['perfiles']
        assert len(perfiles) == 10
        assert all(
            c['carrera_id'].startswith('C') and not c['carrera_id'].startswith('SYN-')
            for p in perfiles for c in p['caminos']
        )

        demo = cliente.get('/api/demo/P01')
        assert demo.status_code == 200
        assert all(c['carrera_id'].startswith('C') for c in demo.json()['caminos'])

        ini = cliente.post('/api/conversaciones').json()
        assert ini['progreso']['total'] == 11
        assert ini['banco']['demostracion'] is False
        cid = ini['conversacion_id']
        estado = ini
        while estado['siguiente_pregunta'] is not None:
            preg = estado['siguiente_pregunta']
            cuerpo = {'turno_id': estado['turno_id'], 'pregunta_id': preg['id']}
            if preg['tipo_respuesta'] == 'notas_cursos':
                cuerpo['notas'] = {c: 'A' for c in preg['cursos']}
            elif preg.get('alternativas'):
                cuerpo['opciones'] = [preg['alternativas'][0]['id']]
            else:
                cuerpo['omitir'] = True
            resp = cliente.post(f'/api/conversaciones/{cid}/respuestas', json=cuerpo)
            assert resp.status_code == 200
            estado = resp.json()

        assert estado['progreso']['respondidas'] == 11
        orient = cliente.post(f'/api/conversaciones/{cid}/orientar')
        assert orient.status_code == 200
        resultado = orient.json()['resultado']
        assert resultado['verificado'] is True
        assert resultado['caminos']
        assert all(c['carrera_id'].startswith('C') for c in resultado['caminos'])
        assert isinstance(resultado['familia'], str) and len(resultado['familia'].strip()) > 20


def test_hibrido_jurado_falla_en_cerrado_sin_autorizacion_o_token(monkeypatch, tmp_path):
    from app.proveedores import validar_autorizacion_hibrido_jurado

    base = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS': 'solo_entrevista_ficticia',
        'LLM_STUDENT_PRODUCTION_APPROVED': 'false',
        'LANGSMITH_TRACING': 'false',
        'LLM_OPERATION_MODE': 'demo_controlada',
        'TURUMBO_JURADO_ACCESS_TOKEN': 'token-jurado-seguro-123456',
        'GROQ_API_KEY': 'clave-ficticia-no-real',
    }
    validado = validar_autorizacion_hibrido_jurado(base)
    assert validado['LLM_OPERATION_MODE'] == 'demo_controlada'
    assert validado['LLM_ENTREVISTADOR_MODEL'] == 'openai/gpt-oss-120b'
    assert validado['LLM_ANALISTA_MODEL'] == 'openai/gpt-oss-20b'

    for clave, malo in (
        ('LLM_EXTERNAL_APPROVED', 'false'),
        ('TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS', 'todo'),
        ('LLM_STUDENT_PRODUCTION_APPROVED', 'true'),
        ('LANGSMITH_TRACING', 'true'),
        ('LLM_OPERATION_MODE', 'produccion_estudiantes'),
        ('TURUMBO_JURADO_ACCESS_TOKEN', 'corto'),
        ('GROQ_API_KEY', ''),
    ):
        copia = {**base, clave: malo}
        with pytest.raises(ValueError):
            validar_autorizacion_hibrido_jurado(copia)

    _escribir_fixtures_manantial_tmp(tmp_path)
    monkeypatch.setenv('TURUMBO_DATOS_DIR', str(tmp_path))
    monkeypatch.setenv('TURUMBO_MODO_IA', 'hibrido_jurado')
    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'false')
    monkeypatch.delenv('TURUMBO_JURADO_ACCESS_TOKEN', raising=False)
    monkeypatch.setenv('TURUMBO_ENV_FILE', str(tmp_path / 'no-existe.env'))
    with pytest.raises(ValueError):
        arranque.crear_api()

    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'true')
    with pytest.raises(ValueError):
        arranque.crear_api()


def test_hibrido_jurado_token_minimo_y_respaldo_determinista(tmp_path):
    import json
    from types import SimpleNamespace
    from app.agentes.analista import Analista
    from app.agentes.buscador import Buscador
    from app.agentes.entrevistador import Entrevistador
    from app.agentes.explicador import Explicador
    from app.agentes.verificador import Verificador
    from app.catalogo_manantial import MAPA_REGIONES, cargar_catalogo, vocabulario_manantial
    from app.integracion import _enriquecer_vocabulario
    from app.llm import LLMClient, LLMConfig
    from app.main import _cargar_perfiles, crear_app
    from app.orquestador import Orquestador

    _escribir_fixtures_manantial_tmp(tmp_path)
    banco = BancoPreguntas.cargar(arranque.RUTA_BANCO_POR_DEFECTO)
    catalogo = cargar_catalogo(tmp_path / 'manantial-carreras.csv')
    vocab = _enriquecer_vocabulario(vocabulario_manantial(catalogo), banco.mapa_opciones())
    perfiles = _cargar_perfiles(tmp_path / 'manantial-perfiles.csv')

    prompts_externos: list[str] = []

    class TransporteEspia:
        def __init__(self):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            prompts_externos.append(json.dumps(kwargs.get('messages', []), ensure_ascii=False))
            contenido = json.dumps({
                'intencion': 'responder',
                'actividades_declaradas': ['diseñar aplicaciones simples'],
                'etiquetas': ['tecnología'],
                'retirar_etiquetas': [],
                'requiere_conservar_turno': False,
                'profundizar': False,
                'frase': 'Qué interesante tu interés por diseñar tecnología.',
                'respuesta_duda': '',
                'transicion': 'Sigamos explorando.',
                'reformulacion': '',
                'redaccion_id': 'base',
                'alerta_bienestar': False,
            }, ensure_ascii=False)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))], usage=None)

    cli = LLMClient(LLMConfig('stub', 'k', attempts=1), TransporteEspia())
    ent = Entrevistador(cli, vocab.intereses, vocabulario=vocab)
    flujo = Orquestador(
        Analista(vocab, ent, opciones=banco.mapa_opciones(), regiones=MAPA_REGIONES),
        Buscador(catalogo),
        Explicador(),
        Verificador(),
        repositorio=catalogo,
        entrevistador=ent,
    )
    token = 'token-jurado-verificado-987654'
    cfg = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS': 'solo_entrevista_ficticia',
        'LLM_STUDENT_PRODUCTION_APPROVED': 'false',
        'LANGSMITH_TRACING': 'false',
        'TURUMBO_JURADO_ACCESS_TOKEN': token,
        'TURUMBO_JURADO_RPM': '1',
        'TURUMBO_JURADO_MAX_GLOBAL_CALLS': '5',
        'TURUMBO_JURADO_MAX_SESSION_CALLS': '5',
    }
    app = crear_app(flujo, perfiles=perfiles, banco=banco, modo_ia='hibrido_jurado', config_hibrida=cfg)
    assert not app.state.flujo.explicador.autorizar_envio
    assert not app.state.flujo.verificador.autorizar_envio

    with TestClient(app) as cliente:
        salud = cliente.get('/api/salud')
        assert salud.headers['X-TuRumbo-IA-Modo'] == 'hibrido_jurado'
        assert salud.headers['X-TuRumbo-Catalogo'] == 'manantial'

        # Tutor y demo jamás invocan inferencia externa incluso con cabecera de token
        assert cliente.get('/api/tutor', headers={'X-TuRumbo-Jurado-Token': token}).status_code == 200
        assert cliente.get('/api/demo/P01', headers={'X-TuRumbo-Jurado-Token': token}).status_code == 200
        assert len(prompts_externos) == 0

        # Sin token, reacción y chat responden por respaldo determinista sin perder flujo
        reac_sin = cliente.post('/api/reaccion', json={'pregunta_id': 'a1', 'texto_libre': 'me gusta programar'})
        assert reac_sin.status_code == 200
        assert reac_sin.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 0

        ini = cliente.post('/api/conversaciones').json()
        cid = ini['conversacion_id']
        turno = ini

        # Turno 1 sin token -> respaldo determinista con opción válida
        p0 = turno['siguiente_pregunta']
        r0 = cliente.post(f'/api/conversaciones/{cid}/respuestas', json={
            'turno_id': turno['turno_id'],
            'pregunta_id': p0['id'],
            'opciones': [p0['alternativas'][0]['id']],
            'texto_libre': 'me gusta armar cosas útiles',
        })
        assert r0.status_code == 200
        assert r0.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 0
        turno = r0.json()

        # Turno 2 con token válido -> entrevista externa mínima sin datos privados/CSV
        p1 = turno['siguiente_pregunta']
        r1 = cliente.post(
            f'/api/conversaciones/{cid}/respuestas',
            headers={'X-TuRumbo-Jurado-Token': token},
            json={
                'turno_id': turno['turno_id'],
                'pregunta_id': p1['id'],
                'texto_libre': 'me gusta diseñar aplicaciones simples para ayudar en el colegio',
            },
        )
        assert r1.status_code == 200
        assert r1.headers['X-TuRumbo-IA-Origen'] == 'llm'
        assert len(prompts_externos) == 1
        enviado = prompts_externos[0].lower()
        for prohibido in ('manantial', 'c01', 'p01', 'pension', 'mensualidad', 'empleabilidad', 'becas'):
            assert prohibido not in enviado
        turno = r1.json()

        # Turno 3 excede TURUMBO_JURADO_RPM=1 -> degrada limpiamente a determinista
        p2 = turno['siguiente_pregunta']
        r2 = cliente.post(
            f'/api/conversaciones/{cid}/respuestas',
            headers={'X-TuRumbo-Jurado-Token': token},
            json={
                'turno_id': turno['turno_id'],
                'pregunta_id': p2['id'],
                'opciones': [p2['alternativas'][0]['id']],
                'texto_libre': 'también me atrae enseñar',
            },
        )
        assert r2.status_code == 200
        assert r2.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 1
        turno = r2.json()

        # Completar resto de la entrevista hasta orientar; bloque C y orientación final no usan LLM externo
        while turno['siguiente_pregunta'] is not None:
            preg = turno['siguiente_pregunta']
            cuerpo = {'turno_id': turno['turno_id'], 'pregunta_id': preg['id']}
            if preg['tipo_respuesta'] == 'notas_cursos':
                cuerpo['notas'] = {c: 'A' for c in preg['cursos']}
            elif preg.get('alternativas'):
                cuerpo['opciones'] = [preg['alternativas'][0]['id']]
            else:
                cuerpo['omitir'] = True
            resp = cliente.post(f'/api/conversaciones/{cid}/respuestas', json=cuerpo)
            assert resp.status_code == 200
            turno = resp.json()

        orient = cliente.post(
            f'/api/conversaciones/{cid}/orientar',
            headers={'X-TuRumbo-Jurado-Token': token},
        )
        assert orient.status_code == 200
        assert orient.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 1
        res = orient.json()['resultado']
        assert res['verificado'] is True
        assert all(c['carrera_id'].startswith('C') for c in res['caminos'])
        assert isinstance(res['familia'], str) and len(res['familia'].strip()) > 20
        assert isinstance(res['familia'], str) and len(res['familia'].strip()) > 20


def test_hibrido_demo_abierto_falla_en_cerrado_sin_autorizacion_expresa(monkeypatch, tmp_path):
    from app.proveedores import validar_autorizacion_hibrido_demo_abierto

    base = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS': 'solo_entrevista_ficticia',
        'TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA': 'true',
        'LLM_STUDENT_PRODUCTION_APPROVED': 'false',
        'LANGSMITH_TRACING': 'false',
        'LLM_OPERATION_MODE': 'demo_controlada',
        'GROQ_API_KEY': 'clave-ficticia-no-real',
    }
    validado = validar_autorizacion_hibrido_demo_abierto({**base, 'OPENROUTER_API_KEY': 'clave-respaldo-no-real'})
    assert validado['LLM_OPERATION_MODE'] == 'demo_controlada'
    assert validado['LLM_ENTREVISTADOR_MODEL'] == 'openai/gpt-oss-120b'
    assert validado['LLM_ANALISTA_MODEL'] == 'openai/gpt-oss-20b'
    assert validado['LLM_FALLBACK_PROVIDER'] == 'openrouter'
    assert validado['LLM_FALLBACK_MODEL'] == 'baidu/ernie-5.5-flash-preview:free'

    for clave, malo in (
        ('TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA', 'false'),
        ('LLM_EXTERNAL_APPROVED', 'false'),
        ('TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS', 'todo'),
        ('LLM_STUDENT_PRODUCTION_APPROVED', 'true'),
        ('LANGSMITH_TRACING', 'true'),
        ('LLM_OPERATION_MODE', 'produccion_estudiantes'),
        ('GROQ_API_KEY', ''),
    ):
        with pytest.raises(ValueError):
            validar_autorizacion_hibrido_demo_abierto({**base, clave: malo})

    _escribir_fixtures_manantial_tmp(tmp_path)
    monkeypatch.setenv('TURUMBO_DATOS_DIR', str(tmp_path))
    monkeypatch.setenv('TURUMBO_MODO_IA', 'hibrido_demo_abierto')
    monkeypatch.setenv('TURUMBO_CATALOGO_SINTETICO', 'false')
    monkeypatch.delenv('TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA', raising=False)
    monkeypatch.setenv('TURUMBO_ENV_FILE', str(tmp_path / 'no-existe.env'))
    with pytest.raises(ValueError):
        arranque.crear_api()


def test_hibrido_demo_abierto_sin_token_y_controles(tmp_path):
    import json
    from types import SimpleNamespace
    from app.agentes.analista import Analista
    from app.agentes.buscador import Buscador
    from app.agentes.entrevistador import Entrevistador
    from app.agentes.explicador import Explicador
    from app.agentes.verificador import Verificador
    from app.catalogo_manantial import MAPA_REGIONES, cargar_catalogo, vocabulario_manantial
    from app.integracion import _enriquecer_vocabulario
    from app.llm import LLMClient, LLMConfig
    from app.main import _cargar_perfiles, crear_app
    from app.orquestador import Orquestador

    _escribir_fixtures_manantial_tmp(tmp_path)
    banco = BancoPreguntas.cargar(arranque.RUTA_BANCO_POR_DEFECTO)
    catalogo = cargar_catalogo(tmp_path / 'manantial-carreras.csv')
    vocab = _enriquecer_vocabulario(vocabulario_manantial(catalogo), banco.mapa_opciones())
    perfiles = _cargar_perfiles(tmp_path / 'manantial-perfiles.csv')

    prompts_externos: list[str] = []

    class TransporteEspia:
        def __init__(self):
            self.chat = self
            self.completions = self

        def create(self, **kwargs):
            prompts_externos.append(json.dumps(kwargs.get('messages', []), ensure_ascii=False))
            contenido = json.dumps({
                'intencion': 'responder',
                'actividades_declaradas': ['explorar herramientas digitales'],
                'etiquetas': ['tecnología'],
                'retirar_etiquetas': [],
                'requiere_conservar_turno': False,
                'profundizar': False,
                'frase': 'Interesante tu curiosidad por las herramientas digitales.',
                'respuesta_duda': '',
                'transicion': 'Sigamos avanzando.',
                'reformulacion': '',
                'redaccion_id': 'base',
                'alerta_bienestar': False,
            }, ensure_ascii=False)
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=contenido))], usage=None)

    cli = LLMClient(LLMConfig('stub', 'k', attempts=1), TransporteEspia())
    ent = Entrevistador(cli, vocab.intereses, vocabulario=vocab)
    flujo = Orquestador(
        Analista(vocab, ent, opciones=banco.mapa_opciones(), regiones=MAPA_REGIONES),
        Buscador(catalogo),
        Explicador(),
        Verificador(),
        repositorio=catalogo,
        entrevistador=ent,
    )
    cfg = {
        'LLM_EXTERNAL_APPROVED': 'true',
        'TURUMBO_HIBRIDO_CAMPOS_AUTORIZADOS': 'solo_entrevista_ficticia',
        'TURUMBO_DEMO_SIN_TOKEN_AUTORIZADA': 'true',
        'LLM_STUDENT_PRODUCTION_APPROVED': 'false',
        'LANGSMITH_TRACING': 'false',
        'TURUMBO_JURADO_RPM': '1',
        'TURUMBO_JURADO_MAX_GLOBAL_CALLS': '2',
        'TURUMBO_JURADO_MAX_SESSION_CALLS': '2',
    }
    app = crear_app(flujo, perfiles=perfiles, banco=banco, modo_ia='hibrido_demo_abierto', config_hibrida=cfg)

    with TestClient(app) as cliente:
        salud = cliente.get('/api/salud')
        assert salud.headers['X-TuRumbo-IA-Modo'] == 'hibrido_demo_abierto'
        assert salud.headers['X-TuRumbo-Catalogo'] == 'manantial'

        # Tutor y demo jamás usan inferencia externa
        assert cliente.get('/api/tutor').status_code == 200
        assert cliente.get('/api/demo/P01').status_code == 200
        assert len(prompts_externos) == 0

        # Sin contraseña/token, el jurado conversa directo en Bloques A/B con filtrado estricto
        ini = cliente.post('/api/conversaciones').json()
        cid = ini['conversacion_id']
        p0 = ini['siguiente_pregunta']
        r0 = cliente.post(
            f'/api/conversaciones/{cid}/respuestas',
            headers={'X-Forwarded-For': '198.51.100.10'},
            json={'turno_id': ini['turno_id'], 'pregunta_id': p0['id'], 'texto_libre': 'me gusta probar tecnología'},
        )
        assert r0.status_code == 200
        assert r0.headers['X-TuRumbo-IA-Origen'] == 'llm'
        assert len(prompts_externos) == 1
        enviado = prompts_externos[0].lower()
        for prohibido in ('manantial', 'c01', 'p01', 'pension', 'mensualidad', 'empleabilidad', 'becas'):
            assert prohibido not in enviado

        # Límite RPM por IP (RPM=1): misma IP degrada limpiamente a determinista sin perder respuesta
        turno = r0.json()
        p1 = turno['siguiente_pregunta']
        r1 = cliente.post(
            f'/api/conversaciones/{cid}/respuestas',
            headers={'X-Forwarded-For': '198.51.100.10'},
            json={
                'turno_id': turno['turno_id'],
                'pregunta_id': p1['id'],
                'opciones': [p1['alternativas'][0]['id']],
                'texto_libre': 'también me interesa diseñar',
            },
        )
        assert r1.status_code == 200
        assert r1.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 1
        turno = r1.json()

        # Otra IP diferente aún puede consumir su turno hasta agotar presupuesto global (=2), luego degrada
        ini2 = cliente.post('/api/conversaciones').json()
        r_ip2_a = cliente.post(
            f'/api/conversaciones/{ini2["conversacion_id"]}/respuestas',
            headers={'X-Forwarded-For': '203.0.113.20'},
            json={'turno_id': ini2['turno_id'], 'pregunta_id': ini2['siguiente_pregunta']['id'], 'texto_libre': 'me atrae programar'},
        )
        assert r_ip2_a.status_code == 200
        assert r_ip2_a.headers['X-TuRumbo-IA-Origen'] == 'llm'
        assert len(prompts_externos) == 2

        ini3 = cliente.post('/api/conversaciones').json()
        r_global_agotado = cliente.post(
            f'/api/conversaciones/{ini3["conversacion_id"]}/respuestas',
            headers={'X-Forwarded-For': '203.0.113.30'},
            json={
                'turno_id': ini3['turno_id'],
                'pregunta_id': ini3['siguiente_pregunta']['id'],
                'opciones': [ini3['siguiente_pregunta']['alternativas'][0]['id']],
                'texto_libre': 'probar otra área',
            },
        )
        assert r_global_agotado.status_code == 200
        assert r_global_agotado.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 2

        # Completar entrevista y verificar orientación/Manantial 100% locales
        while turno['siguiente_pregunta'] is not None:
            preg = turno['siguiente_pregunta']
            cuerpo = {'turno_id': turno['turno_id'], 'pregunta_id': preg['id']}
            if preg['tipo_respuesta'] == 'notas_cursos':
                cuerpo['notas'] = {c: 'A' for c in preg['cursos']}
            elif preg.get('alternativas'):
                cuerpo['opciones'] = [preg['alternativas'][0]['id']]
            else:
                cuerpo['omitir'] = True
            resp = cliente.post(f'/api/conversaciones/{cid}/respuestas', json=cuerpo)
            assert resp.status_code == 200
            turno = resp.json()

        orient = cliente.post(f'/api/conversaciones/{cid}/orientar')
        assert orient.status_code == 200
        assert orient.headers['X-TuRumbo-IA-Origen'] == 'determinista'
        assert len(prompts_externos) == 2
        res = orient.json()['resultado']
        assert res['verificado'] is True
        assert all(c['carrera_id'].startswith('C') for c in res['caminos'])
        assert isinstance(res['familia'], str) and len(res['familia'].strip()) > 20
