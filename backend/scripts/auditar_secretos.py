"""Audita archivos, índice e historial sin imprimir valores ni fragmentos de línea.

No llama a proveedores. Los detectores son heurísticos; además compara exactamente
las credenciales presentes en archivos .env con el resto del repositorio.
"""
import argparse
import io
import json
import os
import re
import subprocess
from pathlib import Path
from dotenv import dotenv_values

OMITIR={'.git','.venv','venv','node_modules','__pycache__','.pytest_cache'}
PATRON=re.compile(rb'(?:gsk_[A-Za-z0-9_-]{25,}|sk-(?:or-v1-|proj-|svcacct-)?[A-Za-z0-9_-]{30,}|lsv2_[a-z]+_[A-Za-z0-9_-]{25,}|ls__[A-Za-z0-9_-]{25,}|gh[pousr]_[A-Za-z0-9_]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----)')
CAMPO=re.compile(r'(?:API_KEY|TOKEN|SECRET|PASSWORD)$',re.I)


def auditar(raiz):
    raiz=Path(raiz).resolve()
    def git(*args):
        r=subprocess.run(['git',*args],cwd=raiz,capture_output=True)
        if r.returncode:
            raise RuntimeError('Consulta de Git incompleta')
        return r.stdout

    rutas=[]
    for carpeta,dirs,nombres in os.walk(raiz):
        dirs[:]=[d for d in dirs if d not in OMITIR]
        rutas.extend(p for nombre in nombres if not (p:=Path(carpeta)/nombre).is_symlink())
    gitdir=Path(os.fsdecode(git('rev-parse','--absolute-git-dir')).strip())
    if (gitdir/'config').exists():
        rutas.append(gitdir/'config')
    if (gitdir/'logs').exists():
        rutas.extend(p for p in (gitdir/'logs').rglob('*') if p.is_file())
    secretos=set()
    entornos=[]
    for p in rutas:
        if p.name=='.env' or p.name.endswith('.env') or (p.name.startswith('.env.') and p.name!='.env.example'):
            valores=dotenv_values(stream=io.StringIO(p.read_text(encoding='utf-8-sig')),interpolate=False)
            presentes=[k for k,v in valores.items() if CAMPO.search(k) and v]
            entornos.append({'archivo':p.relative_to(raiz).as_posix(),'credenciales_presentes':len(presentes)})
            secretos.update(v.encode() for k,v in valores.items() if CAMPO.search(k) and v and len(v)>=12)

    def contiene(data):
        return bool(PATRON.search(data) or any(s in data for s in secretos))

    def seguro(data):
        data=PATRON.sub(b'[REDACTADO]',data)
        for secreto in secretos:
            data=data.replace(secreto,b'[REDACTADO]')
        return data.decode('utf-8','replace')

    esperada=raiz/'backend/.env'
    ignorado=subprocess.run(['git','check-ignore','-q','--','backend/.env'],cwd=raiz,capture_output=True).returncode==0
    hallazgos=[]
    for p in rutas:
        if contiene(p.read_bytes()):
            hallazgos.append({'archivo':seguro(os.fsencode(os.path.relpath(p,raiz))),
                              'almacen_permitido':p==esperada and ignorado,'secreto':'[REDACTADO]'})
    indice=[]
    for linea in git('ls-files','--stage','-z').split(b'\0'):
        if not linea:
            continue
        meta,ruta=linea.split(b'\t',1)
        oid=meta.split()[1].decode()
        if contiene(git('cat-file','blob',oid)):
            indice.append({'archivo':seguro(ruta),'secreto':'[REDACTADO]'})
    historial=[]
    objetos=git('rev-list','--objects','--all').splitlines()
    proceso=subprocess.Popen(['git','cat-file','--batch'],cwd=raiz,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
    try:
        for item in objetos:
            oid,_,ruta=item.partition(b' ')
            proceso.stdin.write(oid+b'\n'); proceso.stdin.flush()
            cabecera=proceso.stdout.readline().split()
            data=proceso.stdout.read(int(cabecera[2])); proceso.stdout.read(1)
            if contiene(data):
                historial.append({'objeto':oid.decode(),'tipo':cabecera[1].decode(),
                                  'archivo':seguro(ruta),'secreto':'[REDACTADO]'})
    finally:
        proceso.stdin.close(); proceso.wait()

    def privado(ruta):
        partes=Path(ruta).parts
        nombre=Path(ruta).name
        return bool({'ATLAS_MEMORY','PROJECT_MEMORY','.local'} & set(partes)) or (
            nombre in ('AGENTS.md','.env') or (nombre.startswith('.env.') and nombre!='.env.example')
            or ruta.lower().endswith(('.csv','.env')))
    privados=[seguro(p) for p in git('ls-files','-z').split(b'\0') if privado(os.fsdecode(p))]
    privados_historial=[{'objeto':linea.split(b' ',1)[0].decode(),'archivo':seguro(linea.split(b' ',1)[1])}
                        for linea in objetos if b' ' in linea and privado(os.fsdecode(linea.split(b' ',1)[1]))]
    return {'archivos_revisados':len(rutas),'objetos_alcanzables_revisados':len(objetos),
            'env_local_ignorado':ignorado,'almacenes':entornos,'hallazgos_locales':hallazgos,
            'hallazgos_indice':indice,'hallazgos_historial':historial,
            'privados_versionados':privados,'privados_historial':privados_historial,
            'revision_satisfactoria':ignorado and not (indice or historial or privados or privados_historial)
                and all(h['almacen_permitido'] for h in hallazgos)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--raiz',type=Path,default=Path(__file__).resolve().parents[2])
    args=parser.parse_args()
    try:
        resultado=auditar(args.raiz)
        print(json.dumps(resultado,ensure_ascii=False))
        return 0 if resultado['revision_satisfactoria'] else 1
    except Exception:
        print('{"estado":"error","mensaje":"Auditoría incompleta; detalles sensibles omitidos"}')
        return 1


if __name__=='__main__':
    raise SystemExit(main())
