from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]


def test_arquivos_sem_bom():
    for nome in ["pyproject.toml", ".env.example", "results/progresso.json"]:
        p = RAIZ / nome
        if p.exists():
            assert not p.read_bytes().startswith(b"\xef\xbb\xbf"), nome


def test_estrutura_minima():
    for rel in ["src/inss_iag/agente", "app", "notebooks", "scripts", "docs",
                "data/in128", "data/sim", "data/gabarito", "results/img"]:
        assert (RAIZ / rel).is_dir(), rel
