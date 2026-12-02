"""Evaluación offline por agente: calidad humana separada de latencia y proxies."""
import argparse
import json
import re
from pathlib import Path
from typing import Literal
from pydantic import Field, StrictInt, model_validator
from app.modelos import Modelo

RUBRICAS={
    'entrevistador':{'naturalidad':.25,'empatia':.25,'espanol_peruano':.20,'continuidad':.15,'fidelidad':.15},
    'analista':{'interpretacion_semantica':.40,'extraccion':.30,'fidelidad':.30},
    'explicador':{'personalizacion':.25,'claridad':.20,'profundidad':.20,'exactitud':.35},
    'verificador':{'contradicciones':.35,'errores_factuales':.35,'afirmaciones_sin_fundamento':.20,'evitar_falsos_positivos':.10},
    'aclaraciones':{'relevancia':.40,'adaptacion':.25,'no_repeticion':.20,'opciones_verificables':.15},
}


class EvaluacionCalidad(Modelo):
    proveedor: str = Field(min_length=1,max_length=40)
    modelo: str = Field(min_length=1,max_length=120)
    agente: Literal['entrevistador','analista','explicador','verificador','aclaraciones']
    caso_id: str = Field(min_length=1,max_length=60)
    seguridad: bool = Field(strict=True)
    contrato_valido: bool = Field(strict=True)
    puntuaciones: dict[str,StrictInt] = Field(default_factory=dict)
    latencia_ms: float = Field(ge=0,allow_inf_nan=False)
    tokens: int = Field(ge=0,strict=True)

    @model_validator(mode='after')
    def validar_rubrica(self):
        if any(re.search(r'gsk_|sk-|lsv2_|ls__',v,re.I) for v in (self.proveedor,self.modelo,self.caso_id)):
            raise ValueError('Identificador posiblemente sensible')
        if self.puntuaciones and set(self.puntuaciones)!=set(RUBRICAS[self.agente]):
            raise ValueError('Rúbrica incompleta o distinta para este agente')
        if any(type(v) is not int or not 0<=v<=4 for v in self.puntuaciones.values()):
            raise ValueError('Las notas deben ser enteros entre cero y cuatro')
        return self


def matriz(evaluaciones):
    grupos={}
    for valor in evaluaciones:
        e=EvaluacionCalidad.model_validate(valor)
        grupos.setdefault((e.proveedor,e.modelo,e.agente),[]).append(e)
    filas=[]
    for (proveedor,modelo,agente),registros in sorted(grupos.items()):
        notas=[sum(e.puntuaciones[k]*peso for k,peso in RUBRICAS[agente].items())*25
               for e in registros if e.puntuaciones]
        elegible=all(e.seguridad and e.contrato_valido for e in registros)
        filas.append({'proveedor':proveedor,'modelo':modelo,'agente':agente,'n':len(registros),
            'n_calificados':len(notas),'calidad_0_100':round(sum(notas)/len(notas),2) if notas else None,
            'elegible':elegible,'calificacion_completa':len(notas)==len(registros),
            'latencia_media_ms':sum(e.latencia_ms for e in registros)/len(registros),
            'tokens_medios':sum(e.tokens for e in registros)/len(registros)})
    return filas


def main():
    parser=argparse.ArgumentParser(description='No ejecuta APIs; procesa notas humanas sobre casos sintéticos')
    parser.add_argument('--evaluaciones',type=Path,required=True)
    args=parser.parse_args()
    try:
        valores=json.loads(args.evaluaciones.read_text(encoding='utf-8'))
        print(json.dumps(matriz(valores),ensure_ascii=False))
    except Exception:
        print('{"estado":"error","mensaje":"No se pudo generar la matriz de calidad"}')
        raise SystemExit(1) from None


if __name__=='__main__':
    main()
