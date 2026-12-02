"""Benchmark explícito con fixtures independientes; nunca carga CSV ni perfiles locales."""
import argparse
import json
import math
import os
import statistics
import time
from app.demo import construir_demo
from app.proveedores import crear_cliente_aprobado


def ejecutar(cliente=None, repeticiones=3):
    if not 1 <= repeticiones <= 10:
        raise ValueError('Repeticiones entre uno y diez')
    flujo, cliente = construir_demo(cliente)
    latencias = []
    aprobados, respaldos, errores = 0, 0, 0
    for _ in range(repeticiones):
        inicio = time.perf_counter()
        try:
            resultado = flujo.orientar({'intereses': ['crear prototipos']})
            aprobados += int(resultado['verificado'] and not resultado['respaldo'])
            respaldos += int(resultado['respaldo'])
        except Exception:
            # Nunca imprimir excepciones del SDK: pueden contener URLs o encabezados.
            errores += 1
        latencias.append(time.perf_counter() - inicio)
    return {'repeticiones': repeticiones, 'generaciones_aprobadas': aprobados,
            'respaldos': respaldos, 'errores_controlados': errores,
            'p50_segundos': statistics.median(latencias),
            'p95_segundos': sorted(latencias)[math.ceil(0.95*len(latencias))-1],
            'metricas_llm': dict(cliente.metrics)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--config', help='Archivo local de entorno, solo se carga con --real-autorizado')
    parser.add_argument('--real-autorizado', action='store_true')
    parser.add_argument('--repeticiones', type=int, default=3, choices=range(1,11))
    args = parser.parse_args()
    cliente = None
    try:
        if args.real_autorizado:
            from dotenv import load_dotenv
            if args.config:
                load_dotenv(args.config, override=False)
            values = dict(os.environ)
            if values.get('LLM_PROVIDER') not in ('groq', 'openrouter'):
                raise ValueError('Proveedor de benchmark no permitido')
            # Solo fixtures incorporadas; ninguna opción CLI para cargar entradas/CSV.
            values.update(LLM_OPERATION_MODE='pruebas_sinteticas',
                          LLM_STUDENT_PRODUCTION_APPROVED='false',
                          LLM_STUDENT_ELIGIBLE_PROVIDERS='[]', LLM_FALLBACK_PROVIDER='')
            cliente = crear_cliente_aprobado(values)
        elif args.config:
            parser.error('--config requiere --real-autorizado; no se ha leído el archivo')
        os.environ['LANGSMITH_TRACING'] = 'false'
        os.environ['LANGCHAIN_TRACING_V2'] = 'false'
        resultado = ejecutar(cliente, args.repeticiones)
        print(json.dumps({'modo':'real_sintetico' if args.real_autorizado else 'simulado', **resultado}))
    except Exception:
        print(json.dumps({'estado':'error', 'mensaje':'No se pudo completar el benchmark; revisa la configuración y autorización localmente.'}))
        raise SystemExit(1) from None
    finally:
        if cliente:
            try:
                cliente.close()
            except Exception:
                # Un fallo de limpieza tampoco debe exponer detalles del SDK.
                pass


if __name__ == '__main__':
    main()
