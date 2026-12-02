"""Ejecución progresiva local, con límites y resultados guardados solo en .local."""
import argparse
import csv
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import httpx
import psutil


def _familia_procesos(raiz_proc: psutil.Process) -> list[psutil.Process]:
    try:
        return [raiz_proc] + raiz_proc.children(recursive=True)
    except psutil.Error:
        return []


def _muestrear_recursos(procs: dict[int, psutil.Process]) -> tuple[float, float]:
    cpu_total = 0.0
    rss_total = 0
    vivos: list[psutil.Process] = []
    for p in list(procs.values()):
        try:
            cpu_total += p.cpu_percent(interval=None)
            rss_total += p.memory_info().rss
            vivos.append(p)
        except psutil.Error:
            procs.pop(p.pid, None)
    return cpu_total, rss_total / 1024**2


def main():
    parser = argparse.ArgumentParser(description='Pruebas progresivas de carga simulada para TuRumbo.')
    parser.add_argument('--demora-ms', type=float, default=0.0, help='Demora simulada de red LLM en milisegundos.')
    parser.add_argument('--usuarios', type=int, nargs='+', default=[10, 50, 100, 400])
    parser.add_argument('--duracion', default='12s')
    args = parser.parse_args()

    raiz = Path(__file__).resolve().parents[2]
    etiqueta = f'demora-{int(args.demora_ms)}ms' if args.demora_ms > 0 else 'sin-demora'
    salida = raiz / '.local' / 'carga-langgraph' / etiqueta
    salida.mkdir(parents=True, exist_ok=True)
    env = {
        **os.environ,
        'PYTHONPATH': str(raiz / 'backend'),
        'PYTHONUTF8': '1',
        'LANGSMITH_TRACING': 'false',
        'LANGCHAIN_TRACING_V2': 'false',
        'LOADTEST_LLM_DELAY_MS': str(args.demora_ms),
    }
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    resultados = []
    with (salida / 'servidor.log').open('w', encoding='utf-8') as log:
        servidor = subprocess.Popen(
            [sys.executable, '-m', 'uvicorn', 'loadtest.app:app',
             '--host', '127.0.0.1', '--port', '8765', '--no-access-log', '--log-level', 'warning'],
            cwd=raiz, env=env, stdout=log, stderr=subprocess.STDOUT, creationflags=flags,
        )
        try:
            for _ in range(60):
                if servidor.poll() is not None:
                    raise RuntimeError('El servidor simulado no inició; consulta el log local')
                try:
                    if httpx.get('http://127.0.0.1:8765/health', timeout=1).status_code == 200:
                        break
                except httpx.HTTPError:
                    time.sleep(0.25)
            else:
                raise RuntimeError('Timeout al iniciar servidor simulado')
            proceso = psutil.Process(servidor.pid)
            for usuarios in args.usuarios:
                prefijo = salida / f'usuarios-{usuarios}'
                with (salida / f'locust-{usuarios}.log').open('w', encoding='utf-8') as salida_log:
                    carga = subprocess.Popen(
                        [sys.executable, '-m', 'locust', '-f', 'backend/loadtest/locustfile.py',
                         '--headless', '--host', 'http://127.0.0.1:8765', '-u', str(usuarios),
                         '-r', str(min(usuarios, 80)), '-t', args.duracion, '--stop-timeout', '5',
                         '--csv', str(prefijo), '--only-summary'],
                        cwd=raiz, env=env, stdout=salida_log, stderr=subprocess.STDOUT, creationflags=flags,
                    )
                    procs = {p.pid: p for p in _familia_procesos(proceso)}
                    _muestrear_recursos(procs)
                    muestras = []
                    while carga.poll() is None:
                        time.sleep(0.5)
                        for p in _familia_procesos(proceso):
                            procs.setdefault(p.pid, p)
                        muestras.append(_muestrear_recursos(procs))
                with Path(str(prefijo) + '_stats.csv').open(encoding='utf-8-sig', newline='') as archivo:
                    fila = next(r for r in csv.DictReader(archivo) if r['Type'] == '')
                total = int(fila['Request Count'])
                errores = int(fila['Failure Count'])
                resultado = {
                    'modo': 'inferencia_simulada_con_demora' if args.demora_ms > 0 else 'procesamiento_local_sin_demora',
                    'demora_llm_ms': args.demora_ms,
                    'usuarios_configurados': usuarios,
                    'solicitudes': total,
                    'errores': errores,
                    'rps': float(fila['Requests/s']),
                    'p50_ms': float(fila['50%']),
                    'p95_ms': float(fila['95%']),
                    'cpu_proceso_promedio_porcentaje': round(sum(c for c, _ in muestras) / max(1, len(muestras)), 2),
                    'rss_max_mb': round(max((m for _, m in muestras), default=0.0), 2),
                    'salida_locust': carga.returncode,
                }
                resultados.append(resultado)
                print(json.dumps(resultado, ensure_ascii=False), flush=True)
                # No aumentar si hay errores o degradación fuerte en el equipo local.
                if errores or total == 0 or resultado['p95_ms'] > 5000:
                    break
        finally:
            try:
                for hijo in psutil.Process(servidor.pid).children(recursive=True):
                    hijo.terminate()
            except psutil.Error:
                pass
            servidor.terminate()
            try:
                servidor.wait(timeout=10)
            except subprocess.TimeoutExpired:
                servidor.kill()
                servidor.wait(timeout=5)
    (salida / 'resumen.json').write_text(json.dumps(resultados, indent=2, ensure_ascii=False), encoding='utf-8')


if __name__ == '__main__':
    main()
