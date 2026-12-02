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
