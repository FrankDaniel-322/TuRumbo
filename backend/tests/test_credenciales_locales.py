import importlib.util
import json
import subprocess
from pathlib import Path
import pytest
from app.llm import LLMConfig, CREDENCIALES_PROVEEDOR
from app.proveedores import BASES, crear_cliente_aprobado
from app.verificar_configuracion import verificar


@pytest.mark.parametrize('proveedor',['groq','openrouter','openai'])
def test_clave_canonica_correcta_con_tres_proveedores_presentes(proveedor):
    values={k:'credencial-ficticia-'+p for p,k in CREDENCIALES_PROVEEDOR.items()}
    values.update(LLM_PROVIDER=proveedor,LLM_MODEL='modelo-ficticio',LLM_EXTERNAL_APPROVED='true',
                  LLM_OPERATION_MODE='pruebas_sinteticas',LLM_APPROVED_MODELS=json.dumps({proveedor:['modelo-ficticio']}))
    configs=[]
    crear_cliente_aprobado(values,fabrica=lambda c: configs.append(c))
    assert configs[0].api_key==values[CREDENCIALES_PROVEEDOR[proveedor]]
    assert configs[0].base_url==BASES[proveedor]


def test_groq_no_reutiliza_credencial_o_base_de_openai():
    with pytest.raises(ValueError):
        LLMConfig.from_env({'LLM_PROVIDER':'groq','LLM_MODEL':'ficticio','OPENAI_API_KEY':'clave-ficticia'})
    config=LLMConfig.from_env({'LLM_PROVIDER':'groq','GROQ_MODEL':'ficticio','GROQ_API_KEY':'clave-ficticia',
                             'OPENAI_BASE_URL':BASES['openai']})
    assert config.base_url==BASES['groq']


def test_fallback_usa_su_propia_clave_canonica_y_modelo():
    values={'LLM_PROVIDER':'groq','GROQ_MODEL':'modelo-g','GROQ_API_KEY':'clave-ficticia-g',
            'LLM_FALLBACK_PROVIDER':'openrouter','OPENROUTER_MODEL':'modelo-r','OPENROUTER_API_KEY':'clave-ficticia-r',
            'LLM_EXTERNAL_APPROVED':'true','LLM_OPERATION_MODE':'pruebas_sinteticas',
            'LLM_APPROVED_MODELS':'{"groq":["modelo-g"],"openrouter":["modelo-r"]}'}
    configs=[]
    crear_cliente_aprobado(values,fabrica=lambda c: configs.append(c))
    assert [(c.model,c.api_key) for c in configs]==[('modelo-g','clave-ficticia-g'),('modelo-r','clave-ficticia-r')]
    del values['OPENROUTER_API_KEY']
    with pytest.raises(ValueError):
        crear_cliente_aprobado(values,fabrica=lambda c: pytest.fail('No crear destinos incompletos'))


def test_diagnostico_no_expone_valores_ni_crea_sdk():
    values={'GROQ_API_KEY':'valor-reservado-ficticio','LANGSMITH_API_KEY':'valor-reservado-ficticio',
            'LLM_EXTERNAL_APPROVED':'false','LANGSMITH_TRACING':'false'}
    salida=verificar(values)
    assert salida['credenciales_presentes']['groq']
    assert salida['inferencias_ejecutadas']==0
    assert 'valor-reservado-ficticio' not in json.dumps(salida)


def cargar_auditor():
    ruta=Path(__file__).resolve().parents[1]/'scripts/auditar_secretos.py'
    spec=importlib.util.spec_from_file_location('auditor',ruta)
    modulo=importlib.util.module_from_spec(spec); spec.loader.exec_module(modulo)
    return modulo


def repositorio(tmp_path):
    def git(*args):
        subprocess.run(['git',*args],cwd=tmp_path,check=True,capture_output=True)
    git('init')
    (tmp_path/'.gitignore').write_text('backend/.env\n')
    git('add','.gitignore')
    git('-c','user.name=Prueba','-c','user.email=prueba@example.invalid','commit','-m','Inicio ficticio')
    return git


def test_auditoria_env_ignorado_y_copia_local_redactada(tmp_path):
    repositorio(tmp_path)
    clave='gsk_'+'Z'*40  # Construida, sin credenciales reales.
    (tmp_path/'backend').mkdir()
    (tmp_path/'backend/.env').write_text('GROQ_API_KEY='+clave)
    auditor=cargar_auditor()
    assert auditor.auditar(tmp_path)['revision_satisfactoria']
    (tmp_path/'ejemplo.py').write_text('credencial="'+clave+'"')
    reporte=auditor.auditar(tmp_path)
    assert not reporte['revision_satisfactoria']
    assert clave not in json.dumps(reporte)


def test_detecta_secreto_eliminado_del_arbol_pero_presente_en_historial(tmp_path):
    git=repositorio(tmp_path)
    clave='sk-'+'X'*40
    archivo=tmp_path/'ejemplo.py'
    archivo.write_text('credencial="'+clave+'"')
    git('add','ejemplo.py')
    auditor=cargar_auditor()
    assert auditor.auditar(tmp_path)['hallazgos_indice']
    git('-c','user.name=Prueba','-c','user.email=prueba@example.invalid','commit','-m','Ejemplo ficticio')
    archivo.write_text('credencial=""')
    git('add','ejemplo.py')
    git('-c','user.name=Prueba','-c','user.email=prueba@example.invalid','commit','-m','Retirada ficticia')
    reporte=auditor.auditar(tmp_path)
    assert reporte['hallazgos_historial'] and not reporte['hallazgos_indice']
    assert clave not in json.dumps(reporte)


@pytest.mark.parametrize('extension',['py','json','md','log','txt'])
def test_detecta_copia_exacta_aunque_no_tenga_prefijo_conocido(tmp_path,extension):
    repositorio(tmp_path)
    clave='valor'+'-ficticio'*4
    (tmp_path/'backend').mkdir()
    (tmp_path/'backend/.env').write_text('GROQ_API_KEY='+clave)
    (tmp_path/f'copia.{extension}').write_text(clave)
    reporte=cargar_auditor().auditar(tmp_path)
    assert not reporte['revision_satisfactoria']
    assert any(h['archivo']==f'copia.{extension}' for h in reporte['hallazgos_locales'])
    assert clave not in json.dumps(reporte)


def test_env_alternativo_no_se_acepta_como_almacen_central(tmp_path):
    repositorio(tmp_path)
    (tmp_path/'backend').mkdir()
    clave='valor'+'-ficticio'*4
    (tmp_path/'backend/.env.production').write_text('OPENAI_API_KEY='+clave)
    reporte=cargar_auditor().auditar(tmp_path)
    assert not reporte['revision_satisfactoria']
    assert reporte['hallazgos_locales'] and clave not in json.dumps(reporte)
