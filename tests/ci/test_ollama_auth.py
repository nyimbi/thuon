# tests/ci/test_ollama_auth.py
"""Ollama API key comes from the environment and is only forwarded to the client."""

import langchain_ollama

from core.ai_engine import OllamaModel, OllamaVisionModel


class _CapturingLLM:
	last_kwargs: dict = {}

	def __init__(self, **kwargs):
		type(self).last_kwargs = kwargs

	def invoke(self, *args, **kwargs):
		return ''

	def stream(self, *args, **kwargs):
		return iter(())


class _CapturingChat(_CapturingLLM):
	last_kwargs: dict = {}


def test_text_model_forwards_env_key(monkeypatch):
	monkeypatch.setenv('OLLAMA_API_KEY', 'env-key-123')
	monkeypatch.setattr(langchain_ollama, 'OllamaLLM', _CapturingLLM)

	model = OllamaModel()

	assert _CapturingLLM.last_kwargs['client_kwargs'] == {
		'headers': {'Authorization': 'Bearer env-key-123'},
	}
	# The key is not persisted on the object.
	assert 'client_kwargs' not in vars(model)
	assert 'env-key-123' not in repr(vars(model))


def test_vision_model_forwards_env_key(monkeypatch):
	monkeypatch.setenv('OLLAMA_API_KEY', 'env-key-456')
	monkeypatch.setattr(langchain_ollama, 'ChatOllama', _CapturingChat)

	OllamaVisionModel()

	assert _CapturingChat.last_kwargs['client_kwargs'] == {
		'headers': {'Authorization': 'Bearer env-key-456'},
	}


def test_no_env_key_means_no_client_kwargs(monkeypatch):
	monkeypatch.delenv('OLLAMA_API_KEY', raising=False)
	monkeypatch.setattr(langchain_ollama, 'OllamaLLM', _CapturingLLM)

	OllamaModel()

	assert 'client_kwargs' not in _CapturingLLM.last_kwargs
