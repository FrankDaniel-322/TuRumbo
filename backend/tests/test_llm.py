"""Pruebas sin red ni credenciales para el cliente central."""

import json
import unittest
from types import SimpleNamespace

from app.llm import LLMClient, LLMConfig, LLMResponseError, LLMUnavailableError


class FakeCompletions:
    def __init__(self, outputs):
        self.outputs = iter(outputs)
        self.calls = []

    def create(self, **kwargs):
        self.calls.append(kwargs)
        value = next(self.outputs)
        if isinstance(value, Exception):
            raise value
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=value))])


def fake_client(outputs, attempts=2):
    completions = FakeCompletions(outputs)
    transport = SimpleNamespace(chat=SimpleNamespace(completions=completions))
    return LLMClient(LLMConfig("modelo-ficticio", "clave-ficticia", attempts=attempts), transport), completions


class LLMTests(unittest.TestCase):
    def test_respuesta_valida_y_parametros(self):
        client, calls = fake_client([json.dumps({"etiquetas": ["tecnología"]})])
        self.assertEqual(client.chat_json("sistema", "usuario"), {"etiquetas": ["tecnología"]})
        self.assertEqual(calls.calls[0]["response_format"], {"type": "json_object"})
        self.assertEqual(calls.calls[0]["model"], "modelo-ficticio")
        self.assertEqual(calls.calls[0]["timeout"], 20.0)

    def test_json_incorrecto_no_se_reintenta(self):
        client, calls = fake_client(["no es JSON"])
        with self.assertRaises(LLMResponseError):
            client.chat_json("sistema", "usuario")
        self.assertEqual(len(calls.calls), 1)

    def test_validador_rechaza_respuesta(self):
        client, _ = fake_client(['{"etiquetas": []}'])
        with self.assertRaises(LLMResponseError):
            client.chat_json("sistema", "usuario", validator=lambda _: (_ for _ in ()).throw(LLMResponseError()))

    def test_fallo_de_conexion_reintenta_dos_veces(self):
        client, calls = fake_client([ConnectionError("red"), ConnectionError("red")])
        with self.assertRaises(LLMUnavailableError):
            client.chat_json("sistema", "usuario")
        self.assertEqual(len(calls.calls), 2)

    def test_timeout_transitorio(self):
        client, calls = fake_client([TimeoutError("agotado"), '{"ok": true}'])
        self.assertEqual(client.chat_json("sistema", "usuario"), {"ok": True})
        self.assertEqual(len(calls.calls), 2)

    def test_timeout_agotado(self):
        client, calls = fake_client([TimeoutError("agotado"), TimeoutError("agotado")])
        with self.assertRaises(LLMUnavailableError):
            client.chat_json("sistema", "usuario")
        self.assertEqual(len(calls.calls), 2)

    def test_configuracion_compatible_con_variables_existentes(self):
        config = LLMConfig.from_env({
            "OPENAI_MODEL": "modelo-ficticio", "OPENAI_API_KEY": "clave-ficticia",
            "OPENAI_BASE_URL": "https://ejemplo.invalid/v1", "LLM_TIMEOUT_SECONDS": "7",
        })
        self.assertEqual(config.base_url, "https://ejemplo.invalid/v1")
        self.assertEqual(config.timeout_seconds, 7)
        self.assertEqual(config.attempts, 2)

    def test_configuracion_incompleta(self):
        with self.assertRaises(ValueError):
            LLMConfig.from_env({"OPENAI_MODEL": "modelo-ficticio"})


if __name__ == "__main__":
    unittest.main()
