"""Domínio CORREICIONAL (branch `correicional`): taxonomia SKOS dos procedimentos, penalidades e conceitos.

Para que serve:
  * expansão de consulta: "SINAC" acha "sindicância acusatória"; "abandono de cargo" acha "rito sumário";
  * PRECISÃO entre procedimentos: cada procedimento é um conceito próprio (IPS ≠ sindicância investigativa ≠
    sindicância acusatória ≠ PAD ordinário ≠ PAD sumário ≠ PAR). Os sinônimos de um NUNCA entram em outro, para a
    busca não misturar prazo/comissão/penalidade de um rito com os de outro;
  * `natureza` separa o investigativo (sem acusado formal, sem contraditório, não aplica penalidade) do acusatório
    (contraditório e ampla defesa, pode resultar em penalidade). A regra concreta (prazo, composição da comissão,
    penalidade cabível) vem SEMPRE do trecho da norma recuperado, não daqui.

Siglas em maiúsculas (PAD, PAR, IPS, TAC, SINAC...) casam só em maiúsculas no texto (ontologia.conceitos_do_texto):
"par" minúsculo é palavra comum em português.
"""
from __future__ import annotations

# classe: Procedimento | Penalidade | ConceitoCorreicional ; natureza (procedimentos): investigativo | acusatorio |
# consensual ; base: lei de regência (rótulo informativo, a citação sai do acervo)
TAXONOMIA_CORREICIONAL = {
    # ---------------------------------------------------------------- procedimentos
    "procedimentos_correcionais": {"pref": "procedimentos correcionais", "alt": ["procedimento correcional",
                                   "atividade correcional"], "broader": None, "classe": "Procedimento"},
    "procedimentos_investigativos": {"pref": "procedimento investigativo", "broader": "procedimentos_correcionais",
                                     "alt": ["procedimento preparatório", "procedimento não punitivo"],
                                     "classe": "Procedimento", "natureza": "investigativo"},
    "ips": {"pref": "investigação preliminar sumária", "alt": ["IPS"], "broader": "procedimentos_investigativos",
            "classe": "Procedimento", "natureza": "investigativo"},
    "sindicancia_investigativa": {"pref": "sindicância investigativa", "broader": "procedimentos_investigativos",
                                  "alt": ["sindicância preparatória", "sindicância inquisitorial", "SINVE"],
                                  "classe": "Procedimento", "natureza": "investigativo"},
    "sindicancia_patrimonial": {"pref": "sindicância patrimonial", "broader": "procedimentos_investigativos",
                                "alt": ["SINPA", "sindicância de evolução patrimonial"],
                                "classe": "Procedimento", "natureza": "investigativo"},
    "investigacao_preliminar_pj": {"pref": "investigação preliminar de pessoa jurídica",
                                   "broader": "procedimentos_investigativos",
                                   "alt": ["investigação preliminar da Lei Anticorrupção"],
                                   "classe": "Procedimento", "natureza": "investigativo",
                                   "base": "Lei 12.846/2013"},
    "procedimentos_acusatorios": {"pref": "procedimento acusatório", "broader": "procedimentos_correcionais",
                                  "alt": ["procedimento punitivo", "procedimento contraditório"],
                                  "classe": "Procedimento", "natureza": "acusatorio"},
    "sindicancia_acusatoria": {"pref": "sindicância acusatória", "broader": "procedimentos_acusatorios",
                               "alt": ["sindicância punitiva", "sindicância contraditória", "SINAC"],
                               "classe": "Procedimento", "natureza": "acusatorio", "base": "Lei 8.112/1990"},
    "pad_ordinario": {"pref": "processo administrativo disciplinar", "broader": "procedimentos_acusatorios",
                      "alt": ["PAD", "PAD de rito ordinário", "rito ordinário"],
                      "classe": "Procedimento", "natureza": "acusatorio", "base": "Lei 8.112/1990"},
    "pad_sumario": {"pref": "PAD de rito sumário", "broader": "procedimentos_acusatorios",
                    "alt": ["rito sumário", "procedimento sumário"],
                    "classe": "Procedimento", "natureza": "acusatorio", "base": "Lei 8.112/1990"},
    "par": {"pref": "processo administrativo de responsabilização", "broader": "procedimentos_acusatorios",
            "alt": ["PAR", "responsabilização de pessoa jurídica", "responsabilização administrativa de pessoa jurídica"],
            "classe": "Procedimento", "natureza": "acusatorio", "base": "Lei 12.846/2013"},
    "tac": {"pref": "termo de ajustamento de conduta", "broader": "procedimentos_correcionais", "alt": ["TAC"],
            "classe": "Procedimento", "natureza": "consensual"},
    "acordo_leniencia": {"pref": "acordo de leniência", "broader": "procedimentos_correcionais",
                         "alt": ["leniência"], "classe": "Procedimento", "natureza": "consensual",
                         "base": "Lei 12.846/2013"},
    "juizo_admissibilidade": {"pref": "juízo de admissibilidade", "broader": "procedimentos_correcionais",
                              "alt": ["análise de admissibilidade", "admissibilidade da denúncia",
                                      "arquivamento da denúncia"], "classe": "ConceitoCorreicional"},
    # hipóteses que seguem o rito sumário: conceitos próprios (ligados ao rito por "broader"), NÃO sinônimos dele
    "abandono_cargo": {"pref": "abandono de cargo", "alt": [], "broader": "pad_sumario", "classe": "ConceitoCorreicional"},
    "inassiduidade": {"pref": "inassiduidade habitual", "alt": [], "broader": "pad_sumario",
                      "classe": "ConceitoCorreicional"},
    "acumulacao_ilegal": {"pref": "acumulação ilegal de cargos", "alt": ["acumulação de cargos"],
                          "broader": "pad_sumario", "classe": "ConceitoCorreicional"},
    # ---------------------------------------------------------------- penalidades (servidor)
    "penalidades": {"pref": "penalidades disciplinares", "alt": ["penalidade disciplinar", "sanção disciplinar"],
                    "broader": None, "classe": "Penalidade"},
    "advertencia": {"pref": "advertência", "alt": [], "broader": "penalidades", "classe": "Penalidade"},
    "suspensao": {"pref": "suspensão", "alt": [], "broader": "penalidades",
                  "classe": "Penalidade"},
    "demissao": {"pref": "demissão", "alt": ["penalidade expulsiva", "expulsão"], "broader": "penalidades",
                 "classe": "Penalidade"},
    "cassacao": {"pref": "cassação de aposentadoria", "alt": ["cassação de disponibilidade"],
                 "broader": "penalidades", "classe": "Penalidade"},
    "destituicao": {"pref": "destituição de cargo em comissão", "alt": ["destituição de função comissionada"],
                    "broader": "penalidades", "classe": "Penalidade"},
    "sancoes_pj": {"pref": "sanções à pessoa jurídica", "alt": ["multa da Lei Anticorrupção",
                   "publicação extraordinária da decisão condenatória"], "broader": None, "classe": "Penalidade"},
    # ---------------------------------------------------------------- conceitos do processo
    "comissao": {"pref": "comissão processante", "alt": ["comissão de inquérito", "comissão disciplinar",
                 "comissão de PAD", "comissão de sindicância"], "broader": None, "classe": "ConceitoCorreicional"},
    "instauracao": {"pref": "portaria de instauração", "alt": ["instauração do processo", "portaria inaugural"],
                    "broader": None, "classe": "ConceitoCorreicional"},
    "indiciacao": {"pref": "termo de indiciação", "alt": ["indiciamento", "indiciação"], "broader": None,
                   "classe": "ConceitoCorreicional"},
    "defesa": {"pref": "defesa escrita", "alt": ["citação do indiciado", "ampla defesa", "defensor dativo",
               "revelia"], "broader": None, "classe": "ConceitoCorreicional"},
    "relatorio_final": {"pref": "relatório final", "alt": ["relatório da comissão"], "broader": None,
                        "classe": "ConceitoCorreicional"},
    "julgamento": {"pref": "julgamento do processo disciplinar", "alt": ["autoridade julgadora",
                   "autoridade competente para julgar"], "broader": None, "classe": "ConceitoCorreicional"},
    "afastamento_preventivo": {"pref": "afastamento preventivo", "alt": ["afastamento cautelar"], "broader": None,
                               "classe": "ConceitoCorreicional"},
    "prescricao": {"pref": "prescrição da ação disciplinar", "alt": ["prescrição disciplinar", "prazo prescricional",
                   "interrupção da prescrição"], "broader": None, "classe": "ConceitoCorreicional"},
    "revisao": {"pref": "revisão do processo disciplinar", "alt": ["revisão do PAD", "fatos novos"],
                "broader": None, "classe": "ConceitoCorreicional"},
    "recursos": {"pref": "pedido de reconsideração", "alt": ["recurso hierárquico", "recurso administrativo"],
                 "broader": None, "classe": "ConceitoCorreicional"},
    "instancias": {"pref": "independência das instâncias", "alt": ["comunicabilidade das instâncias",
                   "absolvição criminal"], "broader": None, "classe": "ConceitoCorreicional"},
    "crimes_adm_publica": {"pref": "crimes contra a administração pública", "alt": ["crime funcional"],
                           "broader": None, "classe": "ConceitoCorreicional"},
    "peculato": {"pref": "peculato", "alt": [], "broader": "crimes_adm_publica", "classe": "ConceitoCorreicional"},
    "concussao": {"pref": "concussão", "alt": [], "broader": "crimes_adm_publica", "classe": "ConceitoCorreicional"},
    "corrupcao_passiva": {"pref": "corrupção passiva", "alt": [], "broader": "crimes_adm_publica",
                          "classe": "ConceitoCorreicional"},
    "corrupcao_ativa": {"pref": "corrupção ativa", "alt": [], "broader": "crimes_adm_publica",
                        "classe": "ConceitoCorreicional"},
    "prevaricacao": {"pref": "prevaricação", "alt": [], "broader": "crimes_adm_publica", "classe": "ConceitoCorreicional"},
    "advocacia_administrativa": {"pref": "advocacia administrativa", "alt": [], "broader": "crimes_adm_publica",
                                 "classe": "ConceitoCorreicional"},
    "insercao_dados_falsos": {"pref": "inserção de dados falsos em sistema de informações", "alt": [],
                              "broader": "crimes_adm_publica", "classe": "ConceitoCorreicional"},
    "conversao_multa": {"pref": "conversão da suspensão em multa", "alt": [], "broader": "suspensao",
                        "classe": "ConceitoCorreicional"},
    "improbidade": {"pref": "improbidade administrativa", "alt": ["ato de improbidade", "enriquecimento ilícito",
                    "lesão ao erário"], "broader": None, "classe": "ConceitoCorreicional"},
    "conflito_interesses": {"pref": "conflito de interesses", "alt": ["nepotismo", "atividade privada incompatível"],
                            "broader": None, "classe": "ConceitoCorreicional"},
}

NATUREZA = {"investigativo": "investigativo (sem acusado formal, sem contraditório; não aplica penalidade)",
            "acusatorio": "acusatório (contraditório e ampla defesa; pode resultar em penalidade)",
            "consensual": "consensual (ajuste/acordo; não é processo punitivo)"}

TEMAS = ["disciplinar_servidor", "responsabilizacao_pj", "improbidade", "penal_adm_publica", "processo_administrativo",
         "etica_conflito_interesses", "sistema_correicao", "previdenciario"]


def procedimentos() -> list[dict]:
    """Quadro dos procedimentos (para a interface e a ferramenta do agente): nome, siglas, natureza, base."""
    return [{"id": cid, "nome": d["pref"], "siglas": [a for a in d["alt"] if a.isupper()],
             "outros_nomes": [a for a in d["alt"] if not a.isupper()],
             "natureza": NATUREZA.get(d.get("natureza", ""), ""), "base": d.get("base", "")}
            for cid, d in TAXONOMIA_CORREICIONAL.items()
            if d["classe"] == "Procedimento" and d.get("broader") and cid not in _AGRUPADORES]


# nós que só agrupam (têm filhos): não são procedimentos instauráveis
_AGRUPADORES = {d["broader"] for d in TAXONOMIA_CORREICIONAL.values()
                if d.get("broader") and d.get("classe") == "Procedimento"}
