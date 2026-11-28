# Integração futura com o SEI — viabilidade

## Resposta curta
**Viável, mas como fase 2, e com escopo menor do que parece.** Para o *objetivo do PrevidIA* (consultar normativos),
o SEI não é a melhor fonte: INs e portarias do INSS que valem para fora são **publicadas no DOU**, e o DOU tem fonte
oficial, gratuita e legível por máquina (INLABS, XML/PDF mediante cadastro). O SEI só agrega o que **não** vai ao DOU:
notas técnicas, despachos orientativos, ofícios e memorandos-circulares. Isso é exatamente o material que exige mais
cuidado (nível de acesso, dados pessoais), então a integração deve começar só com metadados e documentos públicos.

## Restrições (acordo de cessão do SEI) e o que significam aqui
| Regra | Consequência no projeto |
|---|---|
| Módulo desenvolvido pelo órgão pertence a ele | O código do conector/módulo fica com o INSS; o protótipo acadêmico é só referência. |
| Cessão gratuita entre órgãos; proibido comprar módulo pronto | Pode-se **reaproveitar** módulos de outros órgãos (ex.: SEI IA da Anatel, código aberto GPL-3.0), mas não contratar produto de prateleira. Dataprev/fábrica só **sob encomenda**. |
| Nome "SEI" não pode estar no nome do módulo | Ex.: "Módulo Normativos IA", "mod-normativos-ia". O PrevidIA já não usa o nome. |
| Instalação pela equipe gestora, com Manual de Desenvolvimento de Módulos e homologação a cada atualização | Prazo e aprovação fora do controle do grupo; cada versão do SEI pode exigir reteste. Escopo pequeno reduz esse custo. |

## Caminhos técnicos (do menos ao mais acoplado)
| # | Caminho | Precisa de módulo? | O que entrega | Risco |
|---|---|---|---|---|
| 0 | **DOU/Planalto (já no protótipo)** + INLABS para automatizar | não | normas publicadas, oficiais | baixo |
| 1 | **Web services SOAP nativos do SEI** (sistema cadastrado pela equipe gestora, com serviços e IPs autorizados) | não | metadados (tipo, número, data, unidade, nível de acesso, link) para montar o catálogo e detectar novos atos | baixo–médio |
| 2 | **`mod-wssei`** (módulo REST do aplicativo SEI, no Portal do Software Público) — se já instalado | não (já existe) | pode facilitar leitura de documentos; **não confirmado** que entrega o conteúdo, e o módulo costuma acompanhar as versões do SEI com atraso | médio |
| 3 | **Módulo próprio de escopo mínimo** (demanda formal) | sim (PHP, padrão do Manual) | ao assinar documento de tipos selecionados (portaria, IN, nota técnica orientativa) com nível **público**, envia o conteúdo ao sistema de normativos | médio–alto (homologação recorrente) |
| 4 | Assistente **dentro** da tela do SEI | sim | botão "consultar normativos" no processo | alto; avaliar reaproveitar a arquitetura do SEI IA (Anatel) trocando o provedor de LLM por endpoint local |

Observação sobre o SEI IA da Anatel: foi publicado em código aberto, mas a versão divulgada usa Azure OpenAI; para o
INSS seria preciso adaptá-lo a um LLM local para manter o princípio de não enviar documentos à nuvem — confirmar no
código antes de propor.

## Arquitetura sugerida (sem tocar no núcleo do SEI)
```
SEI (SOAP, só leitura) ──metadados──► conector Python (agendado, fora do SEI)
                                        │  filtra: tipo ∈ {Portaria, IN, Nota Técnica orientativa}, assinado, nível = público
                                        ▼
               conteúdo (fase 3: módulo envia; ou download pelo link autorizado)
                                        ▼
           data/normativos/<norma_id>/originais/  →  mesmo pipeline do PrevidIA (ingestão, mascaramento, chunks,
                                                      FAISS, ontologia)  →  Gradio / API interna
```
O pipeline já é genérico por `norma_id` e aceita documentos não articulados (notas técnicas caem em janelas de
parágrafos), então a integração é só uma nova **fonte**, não um novo sistema.

## Quem faz
TI do INSS + equipe gestora do SEI (caminho natural: são eles que instalam e mantêm). Dataprev ou fábrica já
contratada, **sob encomenda**. Primeiro passo: perguntar à equipe gestora (1) se o `mod-wssei` está instalado e em que
versão; (2) se já existe "sistema" cadastrado para os web services; (3) qual o calendário de atualização do SEI.

## Condições para aprovar
- Somente documentos assinados e de nível de acesso **público**; nada de processos com dados de segurados.
- Processamento 100% em infraestrutura do INSS (`SIGILO=sigiloso`, sem provedor externo).
- Mascaramento de CPF/NIT/NB antes de indexar; logs sem conteúdo de perguntas identificáveis.
- Testes de homologação automatizados (os `tests/` do PrevidIA + teste de contrato do conector).
- Responsável de negócio pela curadoria (quem decide que tipo de documento é "normativo").

## Recomendação
Entregar a v1 com DOU/Planalto (feito). Abrir demanda formal pequena: **leitura de metadados via SOAP** (caminho 1).
Só depois, com uso comprovado, pedir o módulo de conteúdo (caminho 3) com escopo de 1 evento e 3 tipos de documento.
