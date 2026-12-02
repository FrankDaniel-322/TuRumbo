import json
import sys
import pytest
from app import benchmark_proveedores as benchmark


def test_benchmark_simulado_no_carga_credenciales(monkeypatch):
    monkeypatch.setattr(benchmark,'crear_cliente_aprobado',lambda *a: pytest.fail('No leer configuración real'))
    r=benchmark.ejecutar(repeticiones=1)
    assert r['generaciones_aprobadas']==1 and r['respaldos']==0
    assert r['metricas_llm']['calls']==2


def test_config_no_se_lee_sin_autorizacion(monkeypatch):
    monkeypatch.setattr(sys,'argv',['benchmark','--config','archivo-que-no-debe-leerse.env'])
    with pytest.raises(SystemExit) as exc:
        benchmark.main()
    assert exc.value.code==2


def test_benchmark_real_preparado_solo_para_sinteticos(monkeypatch,capsys):
    from app.demo import construir_demo
    # Entorno vacío: ni siquiera se copian credenciales del proceso anfitrión.
    monkeypatch.setattr(benchmark.os,'environ',{})
    configuraciones=[]
    def crear(values):
        configuraciones.append(values)
        return construir_demo()[1]
    monkeypatch.setattr(benchmark,'crear_cliente_aprobado',crear)
    monkeypatch.setenv('LLM_PROVIDER','groq')
    monkeypatch.setenv('LLM_OPERATION_MODE','produccion_estudiantes')
    monkeypatch.setenv('LLM_STUDENT_PRODUCTION_APPROVED','true')
    monkeypatch.setattr(sys,'argv',['benchmark','--real-autorizado','--repeticiones','1'])
    benchmark.main()
    assert configuraciones[0]['LLM_OPERATION_MODE']=='pruebas_sinteticas'
    assert configuraciones[0]['LLM_STUDENT_PRODUCTION_APPROVED']=='false'
    assert configuraciones[0]['LLM_FALLBACK_PROVIDER']==''
    assert benchmark.os.environ['LANGSMITH_TRACING']=='false'
    assert json.loads(capsys.readouterr().out)['generaciones_aprobadas']==1


def test_error_no_imprime_detalles_del_proveedor(monkeypatch,capsys):
    monkeypatch.setattr(benchmark.os,'environ',{})
    def fallar(values):
        raise RuntimeError('DETALLE_SINTETICO_NO_PUBLICABLE')
    monkeypatch.setattr(benchmark,'crear_cliente_aprobado',fallar)
    monkeypatch.setenv('LLM_PROVIDER','openrouter')
    monkeypatch.setattr(sys,'argv',['benchmark','--real-autorizado'])
    with pytest.raises(SystemExit):
        benchmark.main()
    assert 'DETALLE_SINTETICO_NO_PUBLICABLE' not in capsys.readouterr().out


def test_error_de_cierre_tampoco_expone_detalles(monkeypatch,capsys):
    from app.demo import construir_demo
    monkeypatch.setattr(benchmark.os,'environ',{'LLM_PROVIDER':'groq'})
    cliente=construir_demo()[1]
    def cerrar():
        raise RuntimeError('DETALLE_SINTETICO_NO_PUBLICABLE')
    monkeypatch.setattr(cliente,'close',cerrar)
    monkeypatch.setattr(benchmark,'crear_cliente_aprobado',lambda values: cliente)
    monkeypatch.setattr(sys,'argv',['benchmark','--real-autorizado','--repeticiones','1'])
    benchmark.main()
    salida=capsys.readouterr()
    assert 'DETALLE_SINTETICO_NO_PUBLICABLE' not in salida.out+salida.err
