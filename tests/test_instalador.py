"""Instalador do Windows: formato dos .bat, junção do fontes.toml na atualização, .env, dependências e lançador."""
import re
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
INST = RAIZ / "instalador"
sys.path.insert(0, str(INST))
sys.path.insert(0, str(RAIZ / "app"))

import apoio  # noqa: E402


def test_bats_sao_hibridos_crlf_sem_bom():
    for nome in ("Instalar_CorregIA.bat", "Desinstalar_CorregIA.bat"):
        b = (INST / nome).read_bytes()
        assert not b.startswith(b"\xef\xbb\xbf"), f"{nome}: BOM quebra a 1ª linha do cmd"
        assert b.startswith(b"<# :"), f"{nome}: o truque do híbrido cmd/PowerShell depende da 1ª linha"
        assert b"\r\n" in b and b.count(b"\n") == b.count(b"\r\n"), f"{nome}: o cmd exige CRLF em todas as linhas"
        cabecalho = b.split(b"#>")[0]
        assert cabecalho.isascii(), f"{nome}: a parte do cmd precisa ser ASCII (chcp só vale depois)"


def test_bats_guardados_sem_conversao_no_git():
    # -text: o .bat baixado pelo navegador (release/raw) mantém o CRLF
    assert re.search(r"(?m)^instalador/\*\.bat\s+-text", (RAIZ / ".gitattributes").read_text())


def test_instalador_recomenda_o_4b_e_mostra_requisitos():
    t = (INST / "Instalar_CorregIA.bat").read_text(encoding="utf-8")
    modelos = re.findall(r"Nome = '([^']+)'", t)
    assert modelos[0] == "qwen3.5:4b" and "recomendado" in t.split("Nome = 'qwen3.5:4b'")[1].split("\n")[0]
    for k in ("Mostrar-Requisitos", "Escolher-Modelo", "Memória RAM", "Disco livre", "AVX2"):
        assert k in t
    assert "'atualizar'" in t and "Versao-Remota" in t     # rodar de novo atualiza a partir do repositório


def test_cabecalho_do_cmd_igual_nos_dois_lugares():
    """O atalho "Atualizar" troca o .bat enquanto o cmd o lê: só é seguro se o trecho do cmd não mudar de tamanho."""
    t = (INST / "Instalar_CorregIA.bat").read_bytes()
    cab = t.split(b"#>")[0]
    assert cab.count(b"\r\n") == 11 and b"CORREGIA_INSTALADOR" in cab


def test_juntar_fontes_preserva_o_que_o_usuario_ingeriu(tmp_path):
    antigo = tmp_path / "antigo.toml"
    novo = tmp_path / "novo.toml"
    antigo.write_text('# cabeçalho\n\n[[norma]]\nnorma_id = "LEI-1"\ntitulo = "velho"\n\n'
                      '[[norma]]  # incluída pela ingestão incremental em 2026-12-01 10:00\nnorma_id = "DOC-USUARIO"\n'
                      'titulo = "Portaria interna"\n', encoding="utf-8")
    novo.write_text('# cabeçalho novo\n\n[[norma]]\nnorma_id = "LEI-1"\ntitulo = "novo"\n\n'
                    '[[norma]]\nnorma_id = "LEI-2"\n', encoding="utf-8")
    assert apoio.juntar_fontes(antigo, novo) == 1
    t = novo.read_text(encoding="utf-8")
    assert 'titulo = "novo"' in t and 'titulo = "velho"' not in t      # o repositório manda nas que já tem
    assert t.count('norma_id = "DOC-USUARIO"') == 1 and "incluída pela ingestão" in t
    assert apoio.juntar_fontes(antigo, novo) == 0                       # rodar de novo não duplica
    import tomllib
    ids = [n["norma_id"] for n in tomllib.loads(t)["norma"]]
    assert ids == ["LEI-1", "LEI-2", "DOC-USUARIO"]


def test_juntar_fontes_com_o_arquivo_real(tmp_path):
    real = RAIZ / "data_corr" / "fontes.toml"
    novo = tmp_path / "novo.toml"
    novo.write_text(real.read_text(encoding="utf-8"), encoding="utf-8")
    assert apoio.juntar_fontes(real, novo) == 0


def test_gravar_env(tmp_path):
    exemplo = tmp_path / ".env.example"
    env = tmp_path / ".env"
    exemplo.write_text("# comentário\nLLM_MODEL=gemma4:12b\nWEB_HOST=0.0.0.0\n", encoding="utf-8")
    apoio.gravar_env(env, exemplo, ["LLM_MODEL=qwen3.5:4b", "DESLIGAR_SEM_ABA=30"])
    apoio.gravar_env(env, exemplo, ["WEB_HOST=127.0.0.1", "LLM_MODEL=qwen3.5:4b"])
    linhas = env.read_text(encoding="utf-8").splitlines()
    assert linhas == ["# comentário", "LLM_MODEL=qwen3.5:4b", "WEB_HOST=127.0.0.1", "DESLIGAR_SEM_ABA=30"]


def test_requirements_app_e_subconjunto():
    nomes = lambda arq: {re.split(r"[<>=\s]", ln.strip())[0].lower() for ln in arq.read_text().splitlines()  # noqa: E731
                         if ln.strip() and not ln.startswith("#")}
    app, completo = nomes(RAIZ / "requirements-app.txt"), nomes(RAIZ / "requirements.txt")
    assert app <= completo
    assert not app & {"jupyterlab", "pytest", "playwright", "ipykernel"}
    assert {"fastapi", "uvicorn", "faiss-cpu", "sentence-transformers", "rdflib"} <= app


def test_lancador_janela_ja_aberta_nao_sobe_outro_servidor(monkeypatch):
    import iniciar_corregia as L
    msgs, abertas = [], []
    monkeypatch.setattr(L, "preparar_log", lambda: None)
    monkeypatch.setattr(L, "ler_estado", lambda: {})
    monkeypatch.setattr(L, "mensagem", lambda t, erro=False: msgs.append(t))
    monkeypatch.setattr(L, "abrir_janela", lambda url: abertas.append(url))
    monkeypatch.setattr(L, "ler_json", lambda url, tempo=2: {"app": "corregia", "conectada": True})
    assert L.main() == 0 and "já está aberto" in msgs[0] and not abertas
    monkeypatch.setattr(L, "ler_json", lambda url, tempo=2: {"app": "corregia", "conectada": False})
    assert L.main() == 0 and abertas == ["http://127.0.0.1:7861"]     # servidor no ar sem janela: só abre a janela


def test_parar_nativo_sem_docker_e_raiz_sem_bat_de_docker():
    """Quem instalou pelo Instalar_CorregIA.bat não tem Docker: abrir/parar têm de ser nativos, e os .bat do caminho
    com Docker não podem ficar na raiz, onde parecem ser os da versão instalada."""
    b = (INST / "Parar_CorregIA.bat").read_bytes()
    assert b.isascii() and b.count(b"\n") == b.count(b"\r\n")
    assert b"docker compose" not in b.lower() and b"iniciar_corregia.py" in b   # comando, não a palavra
    t = (INST / "Instalar_CorregIA.bat").read_text(encoding="utf-8")
    assert "'Parar_CorregIA.bat'" in t and "Parar CorregIA.lnk" in t
    assert not [p.name for p in RAIZ.glob("*.bat")]
