"""Verificación sin transporte: muestra presencia y estados, nunca valores secretos."""
import io
import json
from pathlib import Path
from dotenv import dotenv_values
from app.llm import CREDENCIALES_PROVEEDOR
from app.proveedores import crear_cliente_aprobado

RUTA_ENV = Path(__file__).resolve().parents[1] / '.env'


def verificar(values):
    credenciales = {p: bool(values.get(k)) for p,k in CREDENCIALES_PROVEEDOR.items()
                    if p in ('groq','openrouter','openai')}
    proveedor=values.get('LLM_PROVIDER','')
    modelo=values.get('LLM_MODEL') or values.get(proveedor.upper()+'_MODEL','')
    try:
        permitidos=json.loads(values.get('LLM_APPROVED_MODELS','{}'))
        opciones=permitidos.get(proveedor,[]) if isinstance(permitidos,dict) else []
        modelo_aprobado=isinstance(opciones,list) and modelo in opciones
    except (TypeError,ValueError):
        modelo_aprobado=False
    configuraciones=[]
    # Valida el contrato del cliente sin instanciar SDK ni ejecutar llamadas.
    def capturar(config):
        configuraciones.append(config)
        return None
    try:
        crear_cliente_aprobado(values, fabrica=capturar)
        compatible=True
    except Exception:
        compatible=False
    return {'credenciales_presentes':{**credenciales,'langsmith':bool(values.get('LANGSMITH_API_KEY'))},
            'proveedor_seleccionado':proveedor if proveedor in ('groq','openrouter','openai') else 'sin_configurar',
            'modelo_seleccionado':bool(modelo),'modelo_en_lista_aprobada':bool(modelo_aprobado),
            'aprobacion_externa':values.get('LLM_EXTERNAL_APPROVED','false').lower()=='true',
            'configuracion_externa_validada_sin_red':compatible,
            'destinos_validados':len(configuraciones),
            'tracing_deshabilitado':all(values.get(k,'false').lower()=='false'
                for k in ('LANGSMITH_TRACING','LANGCHAIN_TRACING_V2')),
            'estudiantes_deshabilitados':values.get('LLM_OPERATION_MODE')!='produccion_estudiantes'
                and values.get('LLM_STUDENT_PRODUCTION_APPROVED','false').lower()=='false',
            'inferencias_ejecutadas':0}


def main():
    try:
        # No interpola ni exporta claves al entorno global o a procesos hijos.
        values=dotenv_values(stream=io.StringIO(RUTA_ENV.read_text(encoding='utf-8-sig')),interpolate=False)
        print(json.dumps(verificar(values)))
    except Exception:
        print('{"estado":"error","mensaje":"No se pudo verificar la configuración local"}')
        raise SystemExit(1) from None


if __name__=='__main__':
    main()
