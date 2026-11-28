# DIARIO (erros e correcoes)

Modelo de bloco:
```
## AAAA-MM-DD - Mxx - titulo do erro
- Sintoma: ...
- Causa: ...
- Correcao: ...
```

## 2026-11-27 - M00 - projeto reescrito como previdia (substitui src/inss_iag)
- Sintoma: desenho anterior (inss_iag, sem Docker, ciclo/hitl/cenarios) não cobria FAISS, ontologia nem container.
- Causa: mudança de escopo da atividade (ver PREVIDIA_CONTEXTO_v2.md e docs/DECISOES.md D-01 a D-11).
- Correcao: pacote src/previdia; o código antigo fica no histórico do Git.

## 2026-11-28 - M01 - app Gradio não subia: theme em launch()
- Sintoma: `TypeError: Blocks.launch() got an unexpected keyword argument 'theme'` no Gradio 5.
- Causa: `theme=` no launch() é API do Gradio 6; no 5 vai em gr.Blocks(). requirements aceitava as duas.
- Correcao: detecta a versão (GR6) e passa theme/Chatbot(type) no lugar certo; requirements `gradio>=5.0,<7`.
  Testado: HTTP 200 com Gradio 5.50 e 6.32.

## 2026-11-28 - M02 - fonte duplicada na resposta do agente
- Sintoma: com gpt-oss:20b a resposta trazia "Fonte: ..." escrito pelo modelo + a fonte anexada pelo sistema.
- Causa: o modelo ignora a regra "não escreva a fonte" do prompt.
- Correcao: guardrail_saida remove linhas "Fonte:" do modelo (só o sistema cita, D-08); teste
  test_fonte_escrita_pelo_modelo_e_removida.
