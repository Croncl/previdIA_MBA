"""Etapa 5 (chunking): segmentação pela ESTRUTURA NORMATIVA, com fallback para documentos não articulados.

Estratégias (comparadas no notebook, seção 5):
  "artigo"  (padrão) 1 chunk = 1 artigo (caput + §§ + incisos). Unidade de sentido jurídico e de citação.
            Artigo longo (> max_car) é dividido nas fronteiras de § / inciso, repetindo o caput como contexto.
  "janela"  (baseline do template) janelas de tamanho fixo com sobreposição, sem olhar a estrutura.
  Documento sem "Art." (nota técnica, ofício): janelas de parágrafos (o fallback acontece sozinho).

Cada chunk leva um cabeçalho de contexto ("Lei 8.213/1991 > Capítulo II > Seção V > Art. 25") que entra no
texto indexado: melhora a busca de perguntas que citam a norma e permite a citação exata pelo sistema.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .limpeza import localizar_notas, mascarar_pii, normalizar, separar_notas

MAX_CAR = 1600   # ~400 tokens: cabe na janela de 512 tokens do e5 com folga para o cabeçalho
MIN_CAR = 40       # janelas/preâmbulo
MIN_CAR_ART = 12   # artigos curtos existem ("Art. 26. Independe de carência.")
MIN_CAR_ANEXO = 40  # texto sob um título/seção que não é artigo (ex.: lista de ACPs do Livro XII do INSS)

# "Art. 25.", "Art. 41-A.", "Art. 1º", "Art. 2o", "Art. 1.000." — só no início da linha e SEM aspas antes
# (texto entre aspas é redação nova de OUTRA norma, ex.: EC 103 reescrevendo a Constituição)
# sufixo ("41-A", "2º-A") só COLADO ao número e sem ser início de palavra: no Código Penal o traço é separador
# ("Art. 312 - Apropriar-se ..."), e antes "312 - A" virava o artigo "312-A".
RX_ARTIGO = re.compile(r"^Art\.?\s*(\d{1,4}(?:\.\d{3})?)(?:\s*[ºo°])?(-\s?[A-Z]{1,2}(?![a-zà-ÿ]))?\s*[\.\-–—]?\s*",
                       re.M)
# Cabeçalho de divisão: "CAPÍTULO II", "Subseção IV-A", "Seção Única", "LIVRO I - DOS ...", "Seção III (Redação...)".
# O lookahead recusa linha que é continuação de frase quebrada ("Seção III, especialmente no art. 33 desta Lei"),
# que antes cortava o artigo no meio.
RX_HIERARQUIA = re.compile(r"^(T[ÍI]TULO|CAP[ÍI]TULO|Se[çc][ãa]o|SE[ÇC][ÃA]O|Subse[çc][ãa]o|SUBSE[ÇC][ÃA]O|LIVRO)\s+"
                           r"([IVXLCDM]+(?:-[A-Z])?|[ÚU]NIC[OA]|[ÚUúu]nic[oa])"
                           r"(?=\s*$|\s*[-–—:(]|\s+[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{2,}).*$", re.M)
# PDF: "CAPÍTULO I\nDAS ETAPAS DO BPC Art. 2º Constituem..." -> artigo colado no nome do capítulo (caixa alta)
RX_ART_COLADO = re.compile(r"(?<=[A-ZÁÉÍÓÚÂÊÔÃÕÇ]{3}) +(?=Art\.\s*\d)")
RX_RUIDO_ANEXO = re.compile(r"^\s*(?:[.\s]+|P[áa]gina \d+ de \d+|[A-ZÁÉÍÓÚÂÊÔÃÕÇ ,]{10,})\s*$")
# texto corrido de verdade: rótulo ("Assunto: ...") ou frase terminada em pontuação. Título de divisão quebrado em
# várias linhas ("Das\nAposentadorias por Tempo de Contribuição\ndo Segurado com\nDeficiência") não tem nenhum dos dois.
RX_TEXTO_CORRIDO = re.compile(r"^[^\W\d][\w ]{1,30}:\s+\S|[.;:]\s*$", re.M)
RX_SUBDIVISAO = re.compile(r"^(?:§\s*\d+|Par[áa]grafo [úu]nico|[IVXLCDM]+\s*[-–—])", re.M)


@dataclass
class Chunk:
    chunk_id: str
    norma_id: str
    documento_id: str
    tipo: str
    numero: str
    ano: int
    artigo: str | None
    dispositivo_id: str | None
    hierarquia: str
    pagina: int | None
    texto: str                 # texto limpo exibido ao usuário (sem notas de alteração)
    texto_indexado: str        # cabeçalho + texto: o que vira embedding e entra no BM25
    notas: list = field(default_factory=list)  # "(Redação dada pela Lei nº ...)" -> evidência p/ ontologia
    notas_local: list = field(default_factory=list)  # dispositivo de cada nota: "caput", "§ 2º, inciso II"...
    estrategia: str = "artigo"
    parte: int = 1
    url: str = ""
    tema: list = field(default_factory=list)
    vigente: bool = True       # False = norma revogada (referência histórica; fora da busca normal)
    revogada_por: str = ""
    vigencia_fim: str = ""
    papel: str = "principal"   # "alteradora" = norma que só altera outra (peso menor na busca)
    titulo: str = ""           # título do documento (rótulo de manual/estudo sem número: "Manual de PAD [...]")
    local: str = ""            # documento sem artigo: "item 4.1.3", "p. 123" (o que a citação mostra)

    def rotulo(self) -> str:
        if self.estrategia == "pergunta_resposta":  # material orientativo: "questão N", não "art. N"
            return f"{self.tipo} – {self.numero} ({self.ano}), questão {self.artigo}"
        if re.fullmatch(r"H\d+", str(self.numero)) and self.titulo:  # item da Base CGU sem número: o título
            base = self.titulo if len(self.titulo) <= 110 else self.titulo[:108].rsplit(" ", 1)[0] + "…"
        else:
            base = f"{self.tipo} {self.numero}/{self.ano}"
        if self.artigo:
            return f"{base}, art. {self.artigo}"
        return f"{base}, {self.local}" if getattr(self, "local", "") else base


def nome_norma(doc: dict) -> str:
    return f"{doc['tipo']} {doc['numero']}/{doc['ano']}"


def _numero_artigo(m: re.Match) -> str:
    """'1.000' -> '1000'; '41' + '- A' -> '41-A'."""
    return m.group(1).replace(".", "") + (m.group(2) or "").replace(" ", "")


def _texto_com_paginas(doc: dict) -> tuple[str, list[tuple[int, int]]]:
    """Concatena as páginas e guarda (offset_inicial, pagina) para recuperar a página de cada chunk."""
    partes, mapa, pos = [], [], 0
    for p in doc["paginas"]:
        t = RX_ART_COLADO.sub("\n", normalizar(p["texto"]))
        mapa.append((pos, p["pagina"]))
        partes.append(t)
        pos += len(t) + 2
    return "\n\n".join(partes), mapa


def _pagina(offset: int, mapa) -> int | None:
    pag = None
    for ini, p in mapa:
        if ini <= offset:
            pag = p
        else:
            break
    return pag


def _hierarquia_ate(texto: str, offset: int) -> str:
    """Último Título/Capítulo/Seção antes do artigo (mantém só o nível mais recente de cada tipo)."""
    niveis: dict[str, str] = {}
    ordem = ["LIVRO", "TITULO", "CAPITULO", "SECAO", "SUBSECAO"]
    for m in RX_HIERARQUIA.finditer(texto, 0, offset):
        chave = (m.group(1).upper().replace("Í", "I").replace("Ç", "C").replace("Ã", "A"))
        chave = "SUBSECAO" if chave.startswith("SUBSE") else "SECAO" if chave.startswith("SE") else chave
        resto = texto[m.end(): m.end() + 200].lstrip("\n").split("\n", 1)[0].strip()
        nome = resto.capitalize() if resto and not resto.startswith("Art") and len(resto) < 120 else ""
        niveis[chave] = f"{m.group(1).capitalize()} {m.group(2)}" + (f" ({nome})" if nome else "")
        for inferior in ordem[ordem.index(chave) + 1:]:  # abrir um capítulo zera a seção anterior
            niveis.pop(inferior, None)
    return " > ".join(niveis[k] for k in ordem if k in niveis)


def _dividir_longo(texto: str, max_car: int) -> list[str]:
    """Divide nas fronteiras de § / inciso; repete o caput (1ª linha) como contexto em cada parte."""
    if len(texto) <= max_car:
        return [texto]
    cortes = [m.start() for m in RX_SUBDIVISAO.finditer(texto)] + [len(texto)]
    caput = texto[: cortes[0]].strip() if cortes[0] > 0 else texto.split("\n", 1)[0]
    partes, atual = [], caput
    for a, b in zip(cortes, cortes[1:]):
        bloco = texto[a:b].strip()
        if len(atual) + len(bloco) + 1 > max_car and atual != caput:
            partes.append(atual)
            atual = caput[:300] + " (...)\n" + bloco
        else:
            atual = f"{atual}\n{bloco}"
    partes.append(atual)
    # bloco isolado ainda maior que o limite: corte por tamanho
    final = []
    for p in partes:
        final += [p[i:i + max_car] for i in range(0, len(p), max_car)] if len(p) > max_car * 1.5 else [p]
    return final


def _blocos_fora_de_artigo(texto: str, ini: int, fim: int) -> list[tuple[int, str]]:
    """Trechos entre um título/capítulo/seção e o próximo artigo que têm conteúdo próprio (não só o cabeçalho e o
    nome da divisão). Ex.: Livro XII das Normas Procedimentais (ACPs, sem "Art."), anexos em texto corrido.
    Devolve [(offset do cabeçalho, texto do bloco)]."""
    trecho = texto[ini:fim]
    cabs = list(RX_HIERARQUIA.finditer(trecho))
    saida = []
    for c, prox in zip(cabs, cabs[1:] + [None]):
        bloco = trecho[c.start(): prox.start() if prox else len(trecho)].strip()
        # descarta cabeçalho ("Seção I") + nome da divisão, notas de alteração, linhas de pontos do Planalto,
        # "Página 2 de 17" e cabeçalho em caixa alta do PDF; sobra só texto corrido de verdade
        corpo = separar_notas("\n".join(bloco.split("\n")[2:]))[0]
        corpo = "\n".join(ln for ln in corpo.split("\n") if not RX_RUIDO_ANEXO.match(ln))
        if len(corpo.strip()) >= MIN_CAR_ANEXO and RX_TEXTO_CORRIDO.search(corpo):
            saida.append((ini + c.start(), bloco))
    return saida


def _janelas_paragrafos(texto: str, max_car: int) -> list[str]:
    pedacos, atual = [], ""
    for par in (x for x in texto.split("\n") if x.strip()):
        if len(atual) + len(par) + 1 > max_car and atual:
            pedacos.append(atual)
            atual = par
        else:
            atual = f"{atual}\n{par}".strip()
    if atual:
        pedacos.append(atual)
    return [p[i:i + max_car] for p in pedacos for i in range(0, len(p), max_car)]


def _so_artigos_proprios(marcas: list) -> list:
    """Norma alteradora ("Art. 1º A Lei nº 8.742 passa a vigorar com as seguintes alterações: 'Art. 26-A ...'"): os
    artigos próprios seguem 1, 2, 3...; "Art. 26-A"/"Art. 71" fora da sequência é texto citado da norma alterada e fica
    dentro do artigo que o introduz — senão a citação sairia "Lei 14.176/2021, art. 26-A", que não existe (D-36)."""
    proprios, esperado = [], 1
    for m in marcas:
        num = m.group(1).replace(".", "")
        if not m.group(2) and num.isdigit() and int(num) == esperado:
            proprios.append(m)
            esperado += 1
    return proprios or marcas[:1]


def _so_rotulo(resto: str) -> bool:
    """Depois do "Art. N" só sobram notas, pontuação ou rótulos de parágrafo/inciso vazios?"""
    t = separar_notas(resto)[0]
    t = re.sub(r"§\s*\d+\s*[ºo°]?(?:-[A-Z])?|Par[áa]grafo [úu]nico|\b[IVXLCDM]+\s*[-–—]|\(dispositivo revogado\)", " ", t)
    return len(re.findall(r"[^\W\d_]{3,}", t)) == 0


def chunks_por_artigo(doc: dict, max_car: int = MAX_CAR) -> list[Chunk]:
    if doc.get("tipo") == "Ementário":
        return chunks_ementario(doc, max_car)
    if doc.get("tipo") in TIPOS_NAO_ARTICULADOS:
        return chunks_documento(doc, max_car)
    texto, mapa = _texto_com_paginas(doc)
    marcas = [m for m in RX_ARTIGO.finditer(texto)
              if m.start() == 0 or texto[m.start() - 1] == "\n"]
    if doc.get("papel") == "alteradora":
        marcas = _so_artigos_proprios(marcas)
    if not marcas or (len(marcas) < 3 and doc.get("papel") != "alteradora"):  # não é articulado: fallback
        return chunks_documento(doc, max_car)
    saida: list[Chunk] = []
    preambulo = texto[: marcas[0].start()]
    h = RX_HIERARQUIA.search(preambulo)
    fora = _blocos_fora_de_artigo(texto, h.start(), marcas[0].start()) if h else []
    preambulo = (preambulo[: h.start()] if h else preambulo).strip()
    if len(preambulo) > MIN_CAR:
        saida += chunks_por_janela({**doc, "paginas": [{"pagina": 1, "texto": preambulo}]}, estrategia="ementa")
    vistos: dict[str, int] = {}
    n_anexo = 0
    # artigo que aparece mais de uma vez: a ocorrência que é só o rótulo (texto riscado removido, "Art. 41.") é
    # descartada em favor da que tem texto — evita "41" vazio e o vigente virar "41~2" (DIARIO M13)
    com_texto: set[str] = set()   # números de artigo com ao menos uma ocorrência com texto
    for m, prox in zip(marcas, marcas[1:] + [None]):
        if not _so_rotulo(texto[m.end(): prox.start() if prox else len(texto)]):
            com_texto.add(_numero_artigo(m))
    ja_vazio: set[str] = set()     # já emitido um "(dispositivo revogado)" deste número

    def anexos(blocos):
        nonlocal n_anexo
        for pos, bloco in blocos:
            hier = _hierarquia_ate(texto, pos + len(bloco.split("\n", 1)[0]))
            limpo, notas = separar_notas(bloco)
            for parte in _janelas_paragrafos(limpo, max_car):
                if len(parte) >= MIN_CAR:
                    n_anexo += 1
                    saida.append(_novo_chunk(doc, None, None, hier, _pagina(pos, mapa), parte, notas, "anexo",
                                             n_anexo, localizar_notas(bloco)))

    anexos(fora)
    for m, prox in zip(marcas, marcas[1:] + [None]):
        fim = prox.start() if prox else len(texto)
        bruto = texto[m.start(): fim]
        h = RX_HIERARQUIA.search(bruto)  # título/capítulo/seção seguinte não pertence ao artigo
        fora = _blocos_fora_de_artigo(texto, m.start() + h.start(), fim) if h else []
        bruto = (bruto[: h.start()] if h else bruto).strip()
        art = _numero_artigo(m)
        vazio = _so_rotulo(bruto[m.end() - m.start():])
        if vazio and (art in com_texto or art in ja_vazio):  # há versão com texto (ou já marcado): descarta
            anexos(fora)
            continue
        limpo, notas = separar_notas(bruto)
        locais = localizar_notas(bruto)
        if any("revogad" in n.lower() for n in notas) and len(limpo) < MIN_CAR:
            limpo = f"{limpo} (dispositivo revogado)"  # mantém o artigo: a revogação é informação útil
        elif len(limpo) < MIN_CAR_ART:
            anexos(fora)
            continue
        if vazio:
            ja_vazio.add(art)  # só agora: a 1ª ocorrência vazia pode ter sido descartada por não ter a nota
        # contado só quando o trecho entra (ocorrência descartada não pode empurrar o artigo para "N~2")
        vistos[art] = vistos.get(art, 0) + 1
        # artigo repetido no mesmo documento = redação citada de outra norma ou anexo: sufixo para não colidir
        art_id = art if vistos[art] == 1 else f"{art}~{vistos[art]}"
        hier = _hierarquia_ate(texto, m.start())
        pag = _pagina(m.start(), mapa)
        partes = _dividir_longo(limpo, max_car)
        n0 = len(saida)
        for i, parte in enumerate(partes, 1):
            saida.append(_novo_chunk(doc, art, art_id, hier, pag, parte, notas, "artigo", i, locais))
        if limpo.endswith("(dispositivo revogado)"):  # dispositivo revogado = texto não vigente: camada histórica
            for c in saida[n0:]:
                c.vigente = False
        if len(partes) > 1 and (resumo := sumario_artigo(limpo, max_car)):
            saida.append(_novo_chunk(doc, art, art_id, hier, pag, resumo, [], "sumario", 1))
        anexos(fora)
    return saida


RX_INCISO = re.compile(r"^([IVXLCDM]+)\s*[-–—]\s*", re.M)
RX_PARAGRAFO = re.compile(r"^(?:§\s*\d|Par[áa]grafo [úu]nico)", re.M)


def _curto(t: str, n: int) -> str:
    t = " ".join(separar_notas(t)[0].split())
    return t if len(t) <= n else t[:n].rsplit(" ", 1)[0] + " (...)"


def sumario_artigo(texto: str, max_car: int = MAX_CAR, car_item: int = 120) -> str | None:
    """Artigo longo dividido em partes: um trecho a mais com o caput + o começo de cada inciso DO CAPUT, para que a
    estrutura inteira caiba num só trecho (ex.: art. 11 da Lei 8.213 — as cinco espécies de segurado obrigatório
    ficam uma por parte). Segmenta por inciso (o Planalto quebra linha no meio da frase); para no 1º parágrafo.
    Só com 3+ incisos; o texto integral continua nas partes."""
    p = RX_PARAGRAFO.search(texto)
    corpo = texto[: p.start()] if p else texto
    marcas = list(RX_INCISO.finditer(corpo))
    if len(marcas) < 3:
        return None
    linhas, vistos = [_curto(corpo[: marcas[0].start()], 500)], set()
    for m, prox in zip(marcas, marcas[1:] + [None]):
        item = _curto(corpo[m.end(): prox.start() if prox else len(corpo)], car_item)
        # inciso revogado ("III - ; :") ou repetido (redação antiga e nova lado a lado no Planalto) fica de fora
        if len(re.findall(r"[^\W\d_]", item)) < 3 or "revogad" in item.lower()[:40] or item in vistos:
            continue
        vistos.add(item)
        linhas.append(f"{m.group(1)} - {item}")
    if len(linhas) < 4:
        return None
    resumo = "\n".join(linhas)
    return resumo if len(resumo) <= max_car else resumo[:max_car].rsplit("\n", 1)[0] + "\n(...)"


# ---------------------------------------------------------------- documentos não normativos
# Nota técnica, parecer, ofício, despacho, estudo, manual, decisão: não têm artigos. Citar "art. 132" de uma nota que
# só TRANSCREVE a Lei 8.112 seria erro; o que se cita é o ITEM da nota (formato SEI: 1., 4.1., 4.1.3.) ou a PÁGINA do
# manual. Cada trecho leva no cabeçalho o ASSUNTO do documento e a seção, para não ficar solto na busca.
TIPOS_NAO_ARTICULADOS = {"Nota Técnica", "Parecer", "Formulação", "Despacho", "Ofício-Circular", "Memorando-Circular",
                         "Decisão Judicial", "Acórdão", "Súmula", "Enunciado", "Tema", "Manual", "Guia",
                         "Estudo Técnico", "Ementário", "Cartilha", "Perguntas e Respostas", "Coletânea"}
TIPOS_POR_PAGINA = {"Manual", "Guia", "Estudo Técnico", "Ementário", "Cartilha", "Formulação", "Coletânea"}
# títulos de seção reconhecidos em qualquer documento (decisão judicial, parecer, estudo)
SECOES_CONHECIDAS = {"EMENTA", "ACÓRDÃO", "ACORDAO", "RELATÓRIO", "RELATORIO", "VOTO", "VOTO-VISTA", "DISPOSITIVO",
                     "FUNDAMENTAÇÃO", "FUNDAMENTACAO", "CONCLUSÃO", "CONCLUSAO", "CONCLUSÕES", "ANÁLISE", "ANALISE",
                     "INTRODUÇÃO", "INTRODUCAO", "REFERÊNCIAS", "REFERENCIAS", "SUMÁRIO EXECUTIVO", "DECISÃO",
                     "RECOMENDAÇÕES", "ENCAMINHAMENTOS", "DO MÉRITO", "DA ADMISSIBILIDADE", "CERTIDÃO DE JULGAMENTO"}
RX_LINHA_SUMARIO = re.compile(r"^(?:\d+(?:\.\d+)*\.?\s+\S.*|\d{1,4}|.*\.{4,}\s*\d{1,4})$")


def eh_sumario(texto_pagina: str) -> bool:
    """Página de sumário/índice: quase só "2.8.1. Título" e números de página. Sai da busca (só polui)."""
    linhas = [ln.strip() for ln in texto_pagina.split("\n") if ln.strip()]
    if len(linhas) < 8:
        return False
    numeros = sum(1 for ln in linhas if re.fullmatch(r"\d{1,4}", ln) or re.search(r"\.{4,}\s*\d{1,4}$", ln))
    entradas = sum(1 for ln in linhas if RX_LINHA_SUMARIO.match(ln))
    return numeros >= 5 and entradas / len(linhas) > 0.6


def _sem_sumario(doc: dict) -> dict:
    pags = [p for p in doc["paginas"] if not eh_sumario(normalizar(p["texto"]))]
    return {**doc, "paginas": pags or doc["paginas"]}
# "4.", "4.1.", "4.1.3." no começo da linha (partes de até 2 dígitos: "8.112" é número de lei, não item)
RX_ITEM_DOC = re.compile(r"^(\d{1,2}(?:\.\d{1,2}){0,4})\.?(?:\s+(.*))?$")
RX_ROTULO_ASSUNTO = re.compile(r"^\s*(ASSUNTOS?|EMENTA|Assuntos?|Ementa)\b\s*:?\s*(.*)$")


def _titulo_caixa_alta(linha: str) -> bool:
    letras = [c for c in linha if c.isalpha()]
    return 3 <= len(linha) <= 90 and len(letras) >= 3 and all(c.isupper() for c in letras) and not linha.endswith(",")


def assunto_documento(texto: str, max_car: int = 240) -> str:
    """ASSUNTO/EMENTA do documento (nota técnica, parecer): linhas depois do rótulo, sem os números de item."""
    linhas = texto.split("\n")[:250]
    for i, ln in enumerate(linhas):
        m = RX_ROTULO_ASSUNTO.match(ln)
        if not m:
            continue
        partes = [m.group(2).strip()] if m.group(2).strip() else []
        for prox in linhas[i + 1: i + 12]:
            p = prox.strip()
            if not p:
                if partes:
                    break
                continue
            mi = RX_ITEM_DOC.match(p)
            if mi and not mi.group(2):          # "1.1." sozinho na linha: só pula
                continue
            if mi and "." not in mi.group(1):   # próximo item de 1º nível ("2. REFERÊNCIAS"): acabou
                break
            if _titulo_caixa_alta(p) and partes:
                break
            partes.append(mi.group(2) if mi else p)
            if sum(len(x) for x in partes) > max_car:
                break
        txt = " ".join(" ".join(partes).split())
        if len(txt) >= 10:
            return txt if len(txt) <= max_car else txt[:max_car].rsplit(" ", 1)[0] + "…"
    return ""


def _sobreposicao(texto: str, n: int) -> str:
    """Final do trecho anterior para repetir no próximo, começando numa palavra inteira (nunca no meio dela)."""
    if n <= 0 or len(texto) <= n:
        return ""
    cauda = texto[-n:]
    corte = min((i for i in (cauda.find(". "), cauda.find("\n"), cauda.find(" ")) if i >= 0), default=-1)
    return cauda[corte + 1:].lstrip() if corte >= 0 else ""


def _faixa_itens(itens: list[str]) -> str:
    itens = list(dict.fromkeys(i for i in itens if i))
    if not itens:
        return ""
    chave = [tuple(int(x) for x in i.split(".")) for i in itens]
    if chave != sorted(chave):  # numeração fora de ordem (OCR, citação de outro documento): só o primeiro item
        return f"item {itens[0]}"
    return f"item {itens[0]}" if len(itens) == 1 else f"itens {itens[0]} a {itens[-1]}"


def chunks_documento(doc: dict, max_car: int = MAX_CAR, sobreposicao: int = 150) -> list[Chunk]:
    doc = _sem_sumario(doc)
    texto, mapa = _texto_com_paginas(doc)
    assunto = assunto_documento(texto)
    por_pagina = doc.get("tipo") in TIPOS_POR_PAGINA
    saida, n = [], 0
    secao, item = "", ""
    atual, itens_atual, pag_ini, secao_ini = "", [], None, ""
    pos = 0
    linhas = texto.split("\n")
    pendente_secao = ""  # "4." sozinho na linha: o título ("ANÁLISE") vem na linha seguinte

    def fechar():
        nonlocal atual, itens_atual, n
        limpo, notas = separar_notas(atual)
        if len(limpo.strip()) >= MIN_CAR:
            n += 1
            partes_local = []
            if itens_atual and not por_pagina:
                partes_local.append(_faixa_itens(itens_atual))
            if pag_ini and (por_pagina or not itens_atual):
                partes_local.append(f"p. {pag_ini}")
            hier = " > ".join(x for x in [f"Assunto: {assunto}" if assunto else "", secao_ini] if x)
            saida.append(_novo_chunk(doc, None, None, hier, pag_ini, limpo.strip(), notas, "documento", n,
                                     local=", ".join(x for x in partes_local if x)))
        atual, itens_atual[:] = "", []

    for ln in linhas:
        inicio = pos
        pos += len(ln) + 1
        p = ln.strip()
        if not p:
            if atual:
                atual += "\n"
            continue
        mi = RX_ITEM_DOC.match(p)
        novo_item = mi.group(1) if mi else ""
        if pendente_secao and _titulo_caixa_alta(p):
            secao = f"{pendente_secao}. {p}"
        pendente_secao = ""
        if novo_item and "." not in novo_item:            # item de 1º nível = seção ("4." / "4. ANÁLISE")
            resto = (mi.group(2) or "").strip()
            if resto and _titulo_caixa_alta(resto):
                secao = f"{novo_item}. {resto}"
            elif not resto:
                pendente_secao = novo_item
        elif not novo_item and _titulo_caixa_alta(p) and (por_pagina or p.rstrip(":").strip() in SECOES_CONHECIDAS):
            secao = p.rstrip(":").strip()  # manual: capítulo/seção; decisão/parecer: EMENTA, RELATÓRIO, VOTO...
        # fecha o trecho: estourou o tamanho, ou começa item de 1º/2º nível com o trecho já razoável
        nivel = novo_item.count(".") if novo_item else 9
        if atual and (len(atual) + len(ln) > max_car or (novo_item and nivel <= 1 and len(atual) > max_car * 0.6)):
            anterior = atual
            fechar()
            atual = _sobreposicao(anterior, sobreposicao)
            pag_ini, secao_ini = _pagina(inicio, mapa), secao
        if not atual.strip():
            pag_ini, secao_ini = _pagina(inicio, mapa), secao
        if novo_item:
            item = novo_item
        if item and (not itens_atual or itens_atual[-1] != item):
            itens_atual.append(item)
        atual = f"{atual}\n{ln}" if atual else ln
    if atual:
        fechar()
    return saida


# ---------------------------------------------------------------- ementário (uma entrada por trecho)
# "2.2.3. Responsabilidade do militar da reserva ..." + "Nota Técnica nº 2891/2021/CGUNE/CRG • aprovada ..." + trechos
# + "Conclusões acerca da matéria". Cada entrada vira um trecho (dividido se for longa), citado pela entrada e pela
# nota de origem; o título da entrada e da seção vão no cabeçalho.
RX_ENTRADA = re.compile(r"(?m)^(\d{1,2}\.\d{1,2}\.\d{1,3})\.?\s+(\S.*)$")
RX_SECAO_EMENTARIO = re.compile(r"(?m)^(\d{1,2}\.\d{1,2})\.\s+(\S.*)$")
RX_ORIGEM = re.compile(r"((?:Nota T[ée]cnica|Parecer|Despacho|Nota Informativa|Nota de Instru[çc][ãa]o)\s+n?[º°o.]*\s*"
                       r"[\d.]+(?:/\d{4})?(?:/[A-Z]+)*)", re.IGNORECASE)


def chunks_ementario(doc: dict, max_car: int = MAX_CAR) -> list[Chunk]:
    doc = _sem_sumario(doc)
    texto, mapa = _texto_com_paginas(doc)
    entradas = []
    for m in RX_ENTRADA.finditer(texto):
        janela = texto[m.end(): m.end() + 400]
        o = RX_ORIGEM.search(janela)
        if o and janela[: o.start()].count("\n") <= 4:  # a nota de origem vem logo abaixo do título da entrada
            entradas.append((m, o))
    if len(entradas) < 3:
        return chunks_documento(doc, max_car)
    secoes = [(s.start(), f"{s.group(1)}. {s.group(2).strip()}") for s in RX_SECAO_EMENTARIO.finditer(texto)
              if _titulo_caixa_alta(s.group(2).strip())]  # "2.1. AUTORIDADE COMPETENTE", não "4.8. A competência..."
    saida, n = [], 0
    for (m, o), prox in zip(entradas, [e[0] for e in entradas[1:]] + [None]):
        fim = prox.start() if prox else len(texto)
        bloco = texto[m.start(): fim].strip()
        titulo = " ".join((m.group(2) + " " + texto[m.end(): m.end() + o.start()]).split())
        origem = " ".join(o.group(1).split())
        secao = next((t for pos, t in reversed(secoes) if pos < m.start()), "")
        hier = " > ".join(x for x in [secao, f"{m.group(1)} {titulo}", f"origem: {origem}"] if x)
        local = f"entrada {m.group(1)} ({origem})"
        partes = _janelas_paragrafos(bloco, max_car) if len(bloco) > max_car else [bloco]
        for parte in partes:
            limpo, notas = separar_notas(parte)
            if len(limpo) >= MIN_CAR:
                n += 1
                saida.append(_novo_chunk(doc, None, None, hier, _pagina(m.start(), mapa), limpo, notas,
                                         "ementario", n, local=local))
    return saida


# ---------------------------------------------------------------- perguntas e respostas em formato livre
# Além do "QUESTÃO N – ..." (importar_perguntas_respostas.py): linha que é uma pergunta ("12. Quem instaura a IPS?",
# "Pergunta: ...?") abre um par; a resposta vai até a próxima pergunta. Um trecho por par.
RX_PERGUNTA = re.compile(r"(?m)^\s*(?:(?:Pergunta|P)\s*\d*\s*[:.\-–]\s*|\d{1,3}\s*[.)\-–]\s*)?([^\n?]{8,300}\?)\s*$")


def chunks_qa_livre(doc: dict, max_car: int = MAX_CAR) -> list[Chunk] | None:
    doc = _sem_sumario(doc)
    texto, mapa = _texto_com_paginas(doc)
    marcas = list(RX_PERGUNTA.finditer(texto))
    if len(marcas) < 3:
        return None
    saida, n = [], 0
    for i, (m, prox) in enumerate(zip(marcas, marcas[1:] + [None]), 1):
        pergunta = " ".join(m.group(1).split())
        resposta = texto[m.end(): prox.start() if prox else len(texto)].strip()
        if len(resposta) < 20:
            continue
        partes = _janelas_paragrafos(resposta, max_car - len(pergunta) - 20)
        for parte in partes:
            limpo, notas = separar_notas(parte)
            n += 1
            saida.append(_novo_chunk(doc, None, None, f"Pergunta: {pergunta}", _pagina(m.start(), mapa),
                                     f"{pergunta}\n{limpo}", notas, "pergunta_livre", n, local=f"pergunta {i}"))
    return saida or None


def chunks_por_janela(doc: dict, max_car: int = 1000, sobreposicao: int = 200,
                      estrategia: str = "janela") -> list[Chunk]:
    """Janela fixa (baseline) ou por parágrafos (documentos não articulados)."""
    saida = []
    for p in doc["paginas"]:
        t = normalizar(p["texto"])
        if not t:
            continue
        if estrategia == "janela":
            pedacos = [t[i:i + max_car] for i in range(0, len(t), max_car - sobreposicao)]
        else:
            pars, pedacos, atual = [x for x in t.split("\n") if x.strip()], [], ""
            for par in pars:
                if len(atual) + len(par) > max_car and atual:
                    pedacos.append(atual)
                    atual = (_sobreposicao(atual, sobreposicao) + "\n" + par).lstrip()  # sem cortar palavra
                else:
                    atual = f"{atual}\n{par}".strip()
            if atual:
                pedacos.append(atual)
        for i, ped in enumerate(pedacos, 1):
            limpo, notas = separar_notas(ped)
            if len(limpo) >= MIN_CAR:
                saida.append(_novo_chunk(doc, None, None, "", p["pagina"], limpo, notas, estrategia, i,
                                         localizar_notas(ped, com_artigo=True)))
    return saida


def _novo_chunk(doc, art, art_id, hier, pag, texto, notas, estrategia, parte, locais=None, local="") -> Chunk:
    texto, _ = mascarar_pii(texto)
    disp = f"{doc['norma_id']}#art{art_id}" if art_id else None
    cid = f"{disp or doc['documento_id']}#p{pag or 0}#{estrategia}{parte}"
    cab = " > ".join(x for x in [nome_norma(doc) + f" ({doc['titulo']})", hier,
                                 f"Art. {art}" if art else ""] if x)
    return Chunk(chunk_id=cid, norma_id=doc["norma_id"], documento_id=doc["documento_id"], tipo=doc["tipo"],
                 numero=doc["numero"], ano=doc["ano"], artigo=art, dispositivo_id=disp, hierarquia=hier,
                 pagina=pag, texto=texto, texto_indexado=f"[{cab}]\n{texto}", notas=notas,
                 notas_local=list(locais) if locais and len(locais) == len(notas) else [""] * len(notas),
                 estrategia=estrategia, parte=parte, url=doc.get("url", ""), tema=doc.get("tema", []),
                 vigente=doc.get("vigente", True), revogada_por=doc.get("revogada_por", ""),
                 vigencia_fim=doc.get("vigencia_fim", ""), papel=doc.get("papel", "principal"),
                 titulo=doc.get("titulo", ""), local=local)


RX_QUESTAO = re.compile(r"(?m)^QUEST[ÃA]O\s+(\d+)\s*[–-]\s*")
TIPOS_PERGUNTA_RESPOSTA = {"Perguntas e Respostas"}


def chunks_por_pergunta(doc: dict, max_car: int = MAX_CAR) -> list[Chunk]:
    """Material de perguntas e respostas (gerado por scripts/importar_perguntas_respostas.py): um trecho por par
    "QUESTÃO N – pergunta / RESPOSTA ... – resposta"; resposta longa é dividida por parágrafos, repetindo a pergunta.
    O número da questão vai em `artigo` (rótulo "questão N"); sem dispositivo_id (não é dispositivo de norma)."""
    texto, mapa = _texto_com_paginas(doc)
    marcas = list(RX_QUESTAO.finditer(texto))
    if not marcas:
        return chunks_por_janela(doc, estrategia="paragrafos")
    saida = []
    for m, prox in zip(marcas, marcas[1:] + [None]):
        bloco = texto[m.start(): prox.start() if prox else len(texto)].strip()
        pergunta = bloco.split("\n", 1)[0]
        partes = [bloco] if len(bloco) <= max_car else \
            [pergunta[:400] + " (...)\n" + p if i else p for i, p in enumerate(_janelas_paragrafos(bloco, max_car))]
        for i, parte in enumerate(partes, 1):
            c = _novo_chunk(doc, m.group(1), None, "", _pagina(m.start(), mapa), parte, [], "pergunta_resposta", i)
            c.chunk_id = f"{doc['documento_id']}#q{m.group(1)}#pergunta_resposta{i}"
            saida.append(c)
    return saida


TIPOS_ORIENTATIVOS = {"Manual", "Guia", "Estudo Técnico", "Ementário", "Coletânea", "Perguntas e Respostas", "Cartilha"}


def fora_do_indice(doc: dict) -> bool:
    """Material orientativo histórico (edição anterior de manual, coletânea datada): não entra no índice (D-64).
    Norma revogada continua: é a camada histórica que responde 'qual era a regra na época'."""
    from .config import CFG
    return (not doc.get("vigente", True) and doc.get("tipo") in TIPOS_ORIENTATIVOS
            and not CFG.indexar_orientativo_historico)


def gerar_chunks(docs: list[dict], estrategia: str = "artigo", **kw) -> list[Chunk]:
    saida = []
    for d in docs:
        if fora_do_indice(d):
            continue
        if d.get("tipo") in TIPOS_PERGUNTA_RESPOSTA:
            texto_qa = "\n".join(p["texto"] for p in d["paginas"])
            saida += (chunks_por_pergunta(d) if RX_QUESTAO.search(texto_qa)
                      else chunks_qa_livre(d) or chunks_documento(d))
            continue
        f = chunks_por_artigo if estrategia == "artigo" else chunks_por_janela
        saida += f(d, **kw)
    # ids únicos (o mesmo artigo pode aparecer em 2 documentos da mesma norma)
    vistos: dict[str, int] = {}
    for c in saida:
        vistos[c.chunk_id] = vistos.get(c.chunk_id, 0) + 1
        if vistos[c.chunk_id] > 1:
            c.chunk_id += f"~{vistos[c.chunk_id]}"
    return saida


def salvar_chunks(chunks: list[Chunk], caminho: Path) -> None:
    import csv

    caminho.parent.mkdir(parents=True, exist_ok=True)
    with open(caminho, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(asdict(c), ensure_ascii=False) + "\n")
    meta = caminho.with_name("chunks_meta.csv")
    campos = ["chunk_id", "norma_id", "documento_id", "tipo", "numero", "ano", "artigo", "dispositivo_id",
              "hierarquia", "pagina", "estrategia", "parte", "n_caracteres", "n_notas", "url"]
    with open(meta, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=campos)
        w.writeheader()
        for c in chunks:
            d = asdict(c)
            w.writerow({k: d.get(k) for k in campos} | {"n_caracteres": len(c.texto), "n_notas": len(c.notas)})


def carregar_chunks(caminho: Path) -> list[Chunk]:
    with open(caminho, encoding="utf-8") as f:
        return [Chunk(**json.loads(ln)) for ln in f if ln.strip()]
