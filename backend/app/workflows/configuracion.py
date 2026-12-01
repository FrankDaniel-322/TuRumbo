"""Prompts editables de Studio; los valores por defecto proceden de Git."""
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field, field_validator

DIRECTORIO_PROMPTS = Path(__file__).resolve().parents[1] / 'prompts'


def campo_prompt(nodo: str, descripcion: str):
    return Field(
        default=(DIRECTORIO_PROMPTS / f'{nodo}.txt').read_text(encoding='utf-8'),
        description=descripcion,
        min_length=1,
        max_length=12000,
        json_schema_extra={'langgraph_nodes': [nodo], 'langgraph_type': 'prompt'},
    )


class PromptsStudio(BaseModel):
    model_config = ConfigDict(extra='forbid', frozen=True, validate_default=True)

    entrevistador_prompt: str = campo_prompt('entrevistador',
        'Reacción independiente. {{ETIQUETAS}} se resuelve con el vocabulario permitido.')
    analista_prompt: str = campo_prompt('analista',
        'Instrucciones para interpretar texto libre; la normalización estructurada sigue en Python.')
    explicador_prompt: str = campo_prompt('explicador',
        'Explicaciones por ID; no cambia cifras, catálogo ni evidencias.')
    verificador_prompt: str = campo_prompt('verificador',
        'Revisión lingüística adicional; las validaciones locales siempre se ejecutan primero.')

    @field_validator('*')
    @classmethod
    def no_vacio(cls, valor):
        if not valor.strip():
            raise ValueError('El prompt no puede estar vacío')
        return valor

    def para_nodo(self, nombre: str) -> str:
        return getattr(self, f'{nombre}_prompt')

    def tiene_cambios(self) -> bool:
        return any(getattr(self, nombre) != campo.default for nombre, campo in type(self).model_fields.items())
