import json

from inss_iag.config import Settings, ler_env, registrar_progresso


def test_ler_env_e_defaults(tmp_path):
    env = tmp_path / ".env"
    env.write_text("# c\nLLM_MODEL=phi3\nNUM_CTX=4096\n", encoding="utf-8")
    s = Settings.carregar(env)
    assert s.llm_model == "phi3" and s.num_ctx == 4096
    assert s.sigilo == "sigiloso"


def test_sigilo_invalido_vira_sigiloso(tmp_path, monkeypatch):
    monkeypatch.delenv("SIGILO", raising=False)
    env = tmp_path / ".env"
    env.write_text("SIGILO=talvez\n", encoding="utf-8")
    assert Settings.carregar(env).sigilo == "sigiloso"


def test_ler_env_tolera_bom(tmp_path):
    env = tmp_path / ".env"
    env.write_bytes(b"\xef\xbb\xbfLLM_MODEL=x\n")
    assert ler_env(env)["LLM_MODEL"] == "x"


def test_registrar_progresso_sem_bom(tmp_path):
    p = registrar_progresso("t", {"a": 1}, tmp_path / "progresso.json")
    assert not p.read_bytes().startswith(b"\xef\xbb\xbf")
    assert json.loads(p.read_text(encoding="utf-8"))[0]["a"] == 1
