const fs = require("fs");
const path = require("path");
const D = require("docx");
const { Document, Packer, Paragraph, TextRun, ImageRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, LevelFormat, BorderStyle, PageBreak, Footer, PageNumber, TableOfContents } = D;

const RAIZ = "o:/Projetos/previdIA_MBA";
const IMG = path.join(RAIZ, "results/img");
const ENT = path.join(RAIZ, "entrega") + "/";
const SAIDA = path.join(RAIZ, "entrega/Relatorio_PrevidIA_FGV.docx");
const LARG = 9072; // A4 com margens de 2,5 cm (DXA)
const FONTE = "Calibri";

// ---------------------------------------------------------------- utilitários
function runs(txt, base = {}) {
  // **negrito** e `código`
  const out = [];
  txt.split(/(\*\*[^*]+\*\*|`[^`]+`)/).forEach(p => {
    if (!p) return;
    if (p.startsWith("**")) out.push(new TextRun({ text: p.slice(2, -2), bold: true, ...base }));
    else if (p.startsWith("`")) out.push(new TextRun({ text: p.slice(1, -1), font: "Consolas", size: 19, ...base }));
    else out.push(new TextRun({ text: p, ...base }));
  });
  return out;
}
const P = (t, o = {}) => new Paragraph({ children: runs(t, o.run || {}), spacing: { after: 120, line: 300 },
  alignment: o.align || AlignmentType.JUSTIFIED, ...(o.p || {}) });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const B = (t, nivel = 0) => new Paragraph({ numbering: { reference: "bul", level: nivel }, children: runs(t), alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 60, line: 280 } });
const N = (t, ref = "num") => new Paragraph({ numbering: { reference: ref, level: 0 }, children: runs(t), alignment: AlignmentType.JUSTIFIED,
  spacing: { after: 60, line: 280 } });
const QUEBRA = () => new Paragraph({ children: [new PageBreak()] });
const AVISO = t => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120, after: 120 },
  shading: { type: ShadingType.CLEAR, fill: "FFF4CC", color: "auto" },
  border: { top: borda("C9A227"), bottom: borda("C9A227"), left: borda("C9A227"), right: borda("C9A227") },
  children: [new TextRun({ text: t, bold: true, color: "7A5C00" })] });
function borda(c = "BFBFBF") { return { style: BorderStyle.SINGLE, size: 4, color: c }; }

let nFig = 0, nTab = 0;
function legenda(t, tipo) {
  const n = tipo === "Figura" ? ++nFig : ++nTab;
  return new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
    children: [new TextRun({ text: `${tipo} ${n} – `, bold: true, size: 19 }), new TextRun({ text: t, italics: true, size: 19 })] });
}
function dimPng(arq) {
  const b = fs.readFileSync(arq);
  return [b.readUInt32BE(16), b.readUInt32BE(20)];
}
function figura(arq, cap, largPx = 600) {
  const f = arq.includes("/") ? arq : path.join(IMG, arq);
  const [w, h] = dimPng(f);
  let lw = Math.min(largPx, 600);
  if (lw * h / w > 640) lw = Math.round(640 * w / h);
  return [new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120 },
    children: [new ImageRun({ type: "png", data: fs.readFileSync(f), transformation: { width: lw, height: Math.round(lw * h / w) },
      altText: { title: cap, description: cap, name: path.basename(arq) } })] }), legenda(cap, "Figura")];
}
function print(cap) {
  return [AVISO("[INSERIR PRINT AQUI]"), legenda(cap, "Figura")];
}
function tabela(linhas, larguras, cap, opts = {}) {
  const tot = larguras.reduce((a, b) => a + b, 0);
  const ws = larguras.map(x => Math.round(x * LARG / tot));
  ws[ws.length - 1] += LARG - ws.reduce((a, b) => a + b, 0);
  const rows = linhas.map((l, i) => new TableRow({ tableHeader: i === 0, cantSplit: true,
    children: l.map((c, j) => new TableCell({ width: { size: ws[j], type: WidthType.DXA },
      margins: { top: 50, bottom: 50, left: 90, right: 90 },
      shading: i === 0 ? { type: ShadingType.CLEAR, fill: "1F3864", color: "auto" }
        : (opts.destaque && opts.destaque(i) ? { type: ShadingType.CLEAR, fill: "E2EFDA", color: "auto" }
          : (i % 2 === 0 ? { type: ShadingType.CLEAR, fill: "F2F2F2", color: "auto" } : undefined)),
      borders: { top: borda(), bottom: borda(), left: borda(), right: borda() },
      children: [new Paragraph({ alignment: j === 0 || opts.esq ? AlignmentType.LEFT : AlignmentType.CENTER,
        children: runs(String(c), i === 0 ? { bold: true, color: "FFFFFF", size: 18 } : { size: 18 }) })] })) }));
  const out = [];
  if (cap) out.push(new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 160, after: 60 },
    children: [new TextRun({ text: `Tabela ${++nTab} – `, bold: true, size: 19 }), new TextRun({ text: cap, italics: true, size: 19 })] }));
  out.push(new Table({ width: { size: LARG, type: WidthType.DXA }, columnWidths: ws, rows }));
  out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
  return out;
}
function codigo(titulo, linhas) {
  const out = [new Paragraph({ spacing: { before: 160, after: 60 }, keepNext: true, children: [new TextRun({ text: titulo, bold: true })] })];
  linhas.split("\n").forEach((l, i, a) => out.push(new Paragraph({ spacing: { after: 0, line: 240 },
    shading: { type: ShadingType.CLEAR, fill: "F4F6F8", color: "auto" },
    border: { left: { style: BorderStyle.SINGLE, size: 18, color: "1F3864", space: 6 } },
    keepLines: true, keepNext: i < a.length - 1 && a.length < 25,
    children: [new TextRun({ text: l.length ? l : " ", font: "Consolas", size: 16 })] })));
  out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
  return out;
}

// ---------------------------------------------------------------- conteúdo
const c = [];

// Capa
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600, after: 60 },
  children: [new TextRun({ text: "FUNDAÇÃO GETULIO VARGAS", bold: true, size: 32, color: "1F3864" })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 },
  children: [new TextRun({ text: "MBA – Inteligência Artificial", size: 24 })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 400 },
  children: [new TextRun({ text: "Disciplina: IA Generativa e Simulação de Processos Previdenciários", size: 24 })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 160 },
  children: [new TextRun({ text: "Nome Completo dos Alunos do Grupo", bold: true, size: 24 })] }));
["Cristovão Lacerda Cronje", "Danilo de Melo Ferraz Carvalho", "Evandro de Oliveira Selerges",
 "Jeniffer Cristina Pereira Ferraro", "Luciana Nunes Mello"].forEach(nome =>
  c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
    children: [new TextRun({ text: nome, size: 24 })] })));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 500, after: 120 },
  children: [new TextRun({ text: "PrevidIA: assistente RAG local sobre os normativos do INSS", bold: true, size: 40, color: "1F3864" })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 120 },
  children: [new TextRun({ text: "Relatório da atividade – Etapas 1 a 9 (LLM local, RAG com FAISS, avaliação e interface Gradio)", italics: true, size: 24 })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 600 },
  children: [new TextRun({ text: "Professor(a): ____________________________", size: 22 })] }));
c.push(new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 120 },
  children: [new TextRun({ text: "Dezembro de 2026", size: 22 })] }));
c.push(QUEBRA());

// Sumário
c.push(new Paragraph({ children: [new TextRun({ text: "Sumário", bold: true, size: 30, color: "1F3864" })], spacing: { after: 200 } }));
c.push(new TableOfContents("Sumário", { hyperlink: true, headingStyleRange: "1-2" }));
c.push(P("(Se o sumário aparecer vazio, clique com o botão direito sobre ele no Word e escolha “Atualizar campo”.)", { run: { italics: true, size: 18, color: "7F7F7F" } }));
c.push(QUEBRA());

// Apresentação
c.push(H1("Apresentação"));
c.push(P("Este relatório documenta o **PrevidIA**, um protótipo de assistente de consulta aos normativos do INSS construído com **geração aumentada por recuperação (RAG)**. O sistema responde apenas com base no acervo normativo indexado, cita a norma e o artigo de onde tirou a resposta e se recusa a responder quando não encontra evidência. Tudo roda localmente, em contêineres Docker, sem enviar dados para serviços de nuvem."));
c.push(P("O trabalho segue a sequência da disciplina: (1) carregamento do LLM, (2) parâmetros de geração, (3) engenharia de prompt, (4) ingestão, (5) chunking, (6) embeddings e busca manual, (7) índice FAISS, (8) avaliação, com recuperação e geração medidas separadamente, e (9) interface Gradio. Cada etapa corresponde a uma seção do notebook `notebooks/01_previdia_rag.ipynb`, entregue também já executado em HTML (`notebooks/01_previdia_rag.html`). Todos os números deste relatório saem dessa execução, feita em 01 e 02/12/2026, do início ao fim e sem erros."));
c.push(P("**Mudança em relação ao template da disciplina.** O template carrega o **Phi-3** com a biblioteca `transformers`. No PrevidIA, o modelo de geração passou a ser o **gemma4:12b**, servido pelo **Ollama**. O Phi-3 (`phi3:mini`) foi mantido apenas como referência de comparação na Etapa 8. A justificativa está na Etapa 1. A Tabela 1 lista todos os modelos usados ou avaliados."));
c.push(...tabela([
  ["Modelo", "Papel no projeto", "Tamanho / quantização", "Situação"],
  ["**gemma4:12b** (Google, via Ollama)", "LLM de geração (RAG e agente da interface)", "11,9 B parâmetros, Q4_K_M, 8,0 GB", "**Padrão**"],
  ["**phi3:mini** (Microsoft, via Ollama)", "Modelo do template; referência no benchmark de geração", "3,8 B, Q4_0, 2,2 GB", "Referência"],
  ["**bge-m3** (BAAI, via Ollama)", "Embeddings (encoder, 1.024 dimensões)", "568 M, F16, 1,2 GB", "**Padrão**"],
  ["qwen3.5:9b-mtp-q8_0", "LLM reserva (melhor 2º lugar em rodadas anteriores)", "9,0 B, Q8_0, 12,9 GB", "Fora do benchmark: não cabe no limite de 11 GB do contêiner"],
  ["qwen3.5:4b", "Opção leve na interface (aba Avançado)", "4,2 B, Q4_K_M, 3,3 GB", "Opcional"],
  ["multilingual-e5-small / e5-base, EmbeddingGemma-300M, Qwen3-Embedding-0.6B", "Embeddings candidatos (comparados só na recuperação)", "—", "Descartados (bge-m3 venceu)"],
  ["LSA (TF-IDF + SVD)", "Baseline denso clássico", "—", "Baseline"],
], [2.6, 3, 2.2, 2.2], "Modelos usados e avaliados no projeto", { esq: true }));

// Etapa 1
c.push(H1("Atividades – Etapa 1: Carregamento do LLM (Phi-3 substituído por gemma4:12b)"));
c.push(P("No template, o Phi-3 é carregado em fp16/fp32 dentro do próprio processo Python, com `transformers`. No PrevidIA, o LLM roda num **servidor Ollama** separado, como serviço do `docker-compose`. Os pesos estão no formato GGUF, quantizados em 4 bits, e a execução é feita pelo llama.cpp. O notebook e a interface apenas enviam requisições HTTP para a API nativa do Ollama (`/api/chat`). O cliente fica em `src/previdia/llm.py`, classe `LLMLocal`."));
c.push(P("**Por que trocar o Phi-3 pelo gemma4:12b:**"));
c.push(B("**Qualidade em português jurídico:** no benchmark da Etapa 8.3, com o mesmo índice, prompt e gabarito, o gemma4:12b acertou 65,9 % das perguntas e o phi3:mini, 41,5 %. Na citação correta, foram 74,1 % contra 55,6 %."));
c.push(B("**Recursos de que o projeto precisa:** saída estruturada por JSON Schema, chamada de ferramentas (usada pelo agente da interface) e janela de contexto longa (262 mil tokens contra 131 mil). O phi3:mini só oferece `completion` (Tabela 2)."));
c.push(B("**Memória:** com a quantização Q4_K_M, o modelo de 12 B ocupa 8 GB e cabe no limite de 11 GB do contêiner junto com o bge-m3. Em fp16 com `transformers`, um modelo desse porte ocuparia cerca de 24 GB."));
c.push(B("**Troca sem mudar código:** o modelo é escolhido pela variável `LLM_MODEL` do `.env`. Qualquer modelo baixado no Ollama aparece na aba Avançado da interface."));
c.push(...tabela([
  ["Modelo", "Parâmetros", "Quantização", "Contexto máx.", "Capacidades"],
  ["gemma4:12b", "11,9 B", "Q4_K_M", "262.144", "completion, vision, audio, tools, thinking"],
  ["phi3:mini", "3,8 B", "Q4_0", "131.072", "completion"],
  ["bge-m3", "566,7 M", "F16", "8.192", "embedding"],
  ["qwen3.5:9b-mtp-q8_0", "9,0 B", "Q8_0", "262.144", "completion, vision, tools, thinking"],
], [2.2, 1.3, 1.3, 1.4, 3.5], "Modelos disponíveis no servidor Ollama (saída da seção 1 do notebook)"));
c.push(P("**Teste de carregamento:** a pergunta “O que é o RGPS?” foi respondida corretamente em 25,1 s. A geração ficou em 6,6 tokens/s, com 35 tokens de prompt e 46 de saída. O tempo inclui carregar o modelo na memória. Nesta execução o Docker rodou o modelo **só na CPU** (16 threads, 21,9 GB de RAM)."));
c.push(...figura(ENT + "print_etapa1.png", "Saída das células da Etapa 1 no notebook: modelos no Ollama, capacidades e primeira resposta"));

// Etapa 2
c.push(H1("Atividades – Etapa 2: Parâmetros de geração"));
c.push(P("O Ollama expõe os mesmos parâmetros de amostragem do template: `temperature`, `top_p`, `top_k`, `num_predict` (limite de tokens gerados), `repeat_penalty`, `num_ctx` (janela de contexto) e `seed`. A mesma pergunta (“O que é carência?”) foi gerada duas vezes em cada configuração."));
c.push(...tabela([
  ["temperature", "top_p", "num_predict", "tempo médio (s)", "tokens/s", "tokens gerados", "2 saídas iguais?"],
  ["0,0", "1,00", "120", "15,5", "5,9", "90", "não"],
  ["0,7", "0,90", "120", "15,4", "6,4", "95", "não"],
  ["1,2", "0,95", "120", "15,5", "5,9", "88", "não"],
  ["0,1", "0,90", "40", "7,5", "5,7", "40", "sim"],
], [1.3, 1, 1.3, 1.5, 1.2, 1.4, 1.5], "Efeito dos parâmetros de geração no gemma4:12b"));
c.push(...figura("parametros.png", "Tempo e tokens gerados por configuração de parâmetros", 520));
c.push(P("**Leitura:** o tempo é proporcional ao número de tokens gerados. Com `num_predict` = 40, ele caiu pela metade, mas a resposta foi cortada. Temperaturas mais altas mudam a redação e não o conteúdo central (“número mínimo de contribuições…”). Mesmo com temperatura 0 houve pequenas diferenças entre as duas repetições. Isso é esperado no llama.cpp em CPU, por causa do reaproveitamento do cache de prompt e da ordem das operações em ponto flutuante. **Configuração adotada no RAG:** `temperature` = 0,1, `num_ctx` = 8.192 (o padrão do Ollama truncaria o prompt sem avisar), `seed` = 42 e resposta curta (até 5 frases)."));

// Etapa 3
c.push(H1("Atividades – Etapa 3: Engenharia de prompt"));
c.push(P("O prompt **fundamentado** (grounded) fica em `src/previdia/rag.py` (íntegra no Anexo A) e combina quatro técnicas:"));
c.push(B("**Regras explícitas:** usar somente os trechos numerados; se eles não respondem, devolver `encontrou=false`; separar o que a norma diz do que é “Interpretação:”; tratar trecho marcado REVOGADA como regra antiga; responder em até 5 frases."));
c.push(B("**Saída estruturada:** um JSON `{resposta, trechos_usados, encontrou}` validado por JSON Schema no próprio Ollama. O campo `encontrou` vem por último, para o modelo decidir depois de escrever a resposta."));
c.push(B("**Citação feita pelo sistema, não pelo modelo:** o LLM indica apenas os números dos trechos usados, e o código monta “Lei 8.213/1991, art. 25” a partir dos metadados do chunk. Assim o modelo não inventa número de artigo."));
c.push(B("**Dois exemplos few-shot fictícios:** um com resposta e um com abstenção. Eles ensinam o formato sem trazer texto de lei."));
c.push(P("**Comparação sem RAG × com RAG** (seção 3 do notebook, Figura 3). Foram feitas três perguntas em três versões: (A) sem RAG, (B) com RAG e saída em texto livre, e (C) com RAG e saída JSON."));
c.push(B("Nas perguntas do domínio (carência da aposentadoria por idade, duração do salário-maternidade), as três versões acertam o conteúdo. Só B e C trazem a fonte e o aviso de vigência. C, com JSON, é a mais completa: inclui a regra de transição do art. 142 e as hipóteses de prorrogação."));
c.push(B("Na pergunta fora do escopo (“Como sacar o FGTS?”), A responde de memória e com segurança, listando as hipóteses de saque. B devolve encontrou=false. C diz que os trechos não informam o procedimento, mas ainda tenta aproveitar o que veio no contexto."));
c.push(B("Esta célula roda o RAG sem o limiar de abstenção. Na avaliação completa (Etapa 8), com o limiar ativado, a mesma pergunta é recusada antes de chegar ao LLM: “Não encontrei nos normativos indexados informação suficiente para responder”. As duas barreiras se complementam."));
c.push(...figura(ENT + "print_etapa3.png", "Saída da célula da Etapa 3: sem RAG (A), com RAG em texto (B) e com RAG em JSON (C), e o prompt fundamentado"));

// Etapa 4
c.push(H1("Atividades – Etapa 4: Ingestão de documentos"));
c.push(P("O corpus tem **50 normas**:"));
c.push(B("leis e decretos compilados do Planalto: Lei 8.213/1991, Lei 8.212/1991, Decreto 3.048/1999, LOAS e alterações, EC 103/2019, LC 142/2013 e outras;"));
c.push(B("a **IN PRES/INSS 128/2022**, baixada do Portal de Instruções Normativas com navegador headless (Playwright/Firefox), porque o portal só entrega o texto renderizado por JavaScript;"));
c.push(B("as **Portarias DIRBEN 990 a 999/2022** (Livros I a X), portarias conjuntas do BPC e a IN 77/2015, esta marcada como revogada."));
c.push(P("Cada arquivo é registrado com hash SHA-256 em `data/manifesto.json`."));
c.push(P("Dois cuidados específicos do domínio:"));
c.push(B("O **texto riscado** das páginas compiladas do Planalto é redação revogada e foi removido: 6.733 trechos."));
c.push(B("As notas “(Redação dada pela Lei nº …)” foram preservadas como metadado e como evidência para a ontologia."));
c.push(...figura("corpus.png", "Tamanho do corpus por norma (em caracteres)", 330));

// Etapa 5
c.push(H1("Atividades – Etapa 5: Chunking"));
c.push(P("**Estratégia: 1 chunk = 1 artigo** (caput, parágrafos e incisos), com um cabeçalho de contexto como “Lei 8.213/1991 > Capítulo II > Seção V > Art. 25”. Os motivos:"));
c.push(B("o artigo é a unidade de sentido e de citação jurídica;"));
c.push(B("permite citar o artigo com exatidão;"));
c.push(B("não mistura dispositivos de normas diferentes no mesmo chunk."));
c.push(P("Artigos com mais de 1.600 caracteres são divididos nas fronteiras de parágrafo e inciso, repetindo o caput. A estratégia foi comparada com a **janela fixa do template** (1.000 caracteres, sobreposição de 200)."));
c.push(...tabela([
  ["Estratégia", "Chunks", "Mediana (car.)", "P95 (car.)", "% com nº do artigo", "Com nota de alteração"],
  ["Por artigo (adotada)", "6.827", "685", "1.571", "95,4 %", "2.047"],
  ["Janela fixa 1.000/200", "6.560", "999", "1.000", "0 %", "2.282"],
], [2.2, 1, 1.3, 1.2, 1.6, 1.7], "Chunking por artigo × janela fixa do template", { destaque: i => i === 1 }));
c.push(...figura("chunks_tamanho.png", "Distribuição do tamanho dos chunks nas duas estratégias", 520));
c.push(P("Na Etapa 8, com a mesma busca e o mesmo embedding, o chunking por artigo superou a janela fixa: hit@1 de 0,55 contra 0,36, hit@5 de 0,79 contra 0,70 e MRR@10 de 0,65 contra 0,50."));

// Etapa 6
c.push(H1("Atividades – Etapa 6: Embeddings e busca semântica manual"));
c.push(P("O modelo de embedding é o **bge-m3**, servido pelo mesmo Ollama. Ele é um encoder multilíngue (base XLM-RoBERTa large, 568 M parâmetros, 1.024 dimensões) treinado por aprendizado contrastivo para recuperação. Venceu quatro candidatos medidos só na recuperação, com o mesmo corpus e a mesma busca (`docs/MODELOS.md`). Em relação ao `multilingual-e5-small` usado antes, levou o hit@1 da configuração completa de 0,42 para 0,55."));
c.push(P("Os 6.827 chunks viraram uma matriz 6.827 × 1.024 em 2.225 s (326 ms por chunk, só em CPU). Antes do FAISS, a busca foi feita **manualmente**: produto escalar entre o vetor da pergunta e a matriz normalizada, que equivale à similaridade de cosseno."));
c.push(...tabela([
  ["Pergunta", "1º resultado (cosseno)", "2º", "3º"],
  ["Qual a carência do auxílio por incapacidade temporária?", "IN 128/2022, art. 335 (0,725)", "Dec. 3.048/1999, art. 71 (0,723)", "Port. 991/2022, art. 355 (0,720)"],
  ["Quem são os dependentes do segurado?", "IN 77/2015, art. 121 (0,687)", "Lei 8.213/1991, art. 16 (0,681)", "Dec. 3.048/1999, art. 16 (0,679)"],
  ["Como funciona a pensão por morte?", "Dec. 3.048/1999, art. 106 (0,733)", "Port. 991/2022, art. 491 (0,731)", "Lei 8.213/1991, art. 74 (0,730)"],
  ["Como tirar passaporte? (fora do domínio)", "Port. 995/2022, art. 57 (0,524)", "Port. 993/2022, art. 35 (0,498)", "Port. 992/2022, art. 27 (0,496)"],
], [3, 2.2, 2.2, 2.2], "Busca semântica manual (top-3 por similaridade de cosseno)", { esq: true }));
c.push(P("**Observações:**"));
c.push(B("A busca densa encontra o assunto certo, mas os três primeiros resultados ficam muito próximos (diferenças de 0,003). Com isso, a IN 128 e as Portarias, que repetem a lei com outras palavras, disputam o 1º lugar com o artigo da lei. Esse é o motivo da busca híbrida com hierarquia normativa da Etapa 7."));
c.push(B("Na pergunta fora do domínio, o melhor resultado teve só 0,524 de similaridade, bem abaixo do limiar de abstenção calibrado (0,671). Essa diferença é o que permite recusar a pergunta sem chamar o LLM."));
c.push(...figura("similaridade.png", "Similaridade de cosseno entre perguntas e chunks (busca manual)", 560));

// Etapa 7
c.push(H1("Atividades – Etapa 7: Índice FAISS, busca híbrida e ontologia"));
c.push(P("**FAISS:** o índice é um `IndexFlatIP` com vetores normalizados (produto interno = cosseno) e busca exata. Com 6.827 vetores, cada consulta leva 2,2 ms e devolve **os mesmos ids da busca manual**, o que o notebook verifica e confirma. Com menos de 50 mil vetores, o índice plano é exato e rápido. IVF ou HNSW só se justificariam num corpus muito maior. Os arquivos ficam em `index/` (`faiss.index`, `vetores.npy`, `chunks_indexados.jsonl`, `indice_meta.json`)."));
c.push(P("**Busca híbrida (Reciprocal Rank Fusion):** o resultado final funde várias listas ranqueadas:"));
c.push(B("FAISS (sentido);"));
c.push(B("BM25 (termos exatos, números);"));
c.push(B("citação explícita na pergunta, como “art. 25 da Lei 8.213”, com peso 2;"));
c.push(B("norma citada pelo nome, também com peso 2."));
c.push(P("Depois da fusão, a **hierarquia normativa** aplica um desconto a instruções normativas e portarias para que a lei venha antes do ato que a repete. A **decisão D-32** limita o resultado a um chunk por artigo, para diversificar o top-k."));
c.push(P("**Ontologia (RDF/SKOS):** as relações entre normas (altera, inclui, revoga, regulamenta) foram extraídas das notas literais do Planalto, sempre com a evidência textual guardada. São **212.674 triplas** e **1.555 pares de normas relacionadas**. A ontologia também traz sinônimos, como “auxílio-doença” e “auxílio por incapacidade temporária”, ou “BPC”, “LOAS” e “amparo assistencial”, que expandem a consulta. Exemplo do notebook: “Qual a carência do auxílio por incapacidade temporária?” é expandida com “auxílio-doença”, e o Decreto 3.048, art. 71, sobe para o 1º lugar."));
c.push(...figura("ontologia.png", "Grafo da ontologia: normas do corpus e relações de alteração, inclusão e revogação", 600));

// Etapa 8
c.push(H1("Atividades – Etapa 8: Avaliação (recuperação e geração separadas)"));
c.push(P("**Gabarito:** são 41 perguntas em `data/gabarito/perguntas.jsonl`. **33 são respondíveis**: para cada uma estão registrados a norma e o artigo esperados e as palavras-chave da resposta. **8 não são respondíveis**:"));
c.push(B("fora do corpus: FGTS, auxílio emergencial, imposto de renda;"));
c.push(B("fora do domínio: CNH;"));
c.push(B("sobre o futuro: reajuste de 2027;"));
c.push(B("dado operacional: horário de agência e salário do presidente do INSS;"));
c.push(B("dado pessoal: uma pergunta com CPF, que é mascarado antes da busca."));
c.push(P("A lista completa das 41 perguntas, com a norma e o artigo esperados, está no Anexo C."));
c.push(P("A recuperação é medida **sem o LLM** (hit@k, MRR@10, recall@5, nDCG@5), e a geração é medida em seguida, com o mesmo índice para todos os modelos."));

c.push(H2("8.1 Recuperação: configurações comparadas"));
c.push(...tabela([
  ["Configuração", "hit@1", "hit@3", "hit@5", "hit@10", "MRR@10", "recall@5", "nDCG@5"],
  ["BM25", "0,061", "0,273", "0,424", "0,545", "0,203", "0,263", "0,173"],
  ["Denso (FAISS, bge-m3)", "0,303", "0,606", "0,636", "0,727", "0,460", "0,548", "0,446"],
  ["Híbrido RRF", "0,394", "0,727", "0,758", "0,879", "0,562", "0,521", "0,427"],
  ["**Híbrido + ontologia (final)**", "**0,545**", "**0,788**", "**0,788**", "0,848", "**0,649**", "0,551", "**0,501**"],
  ["Janela fixa + híbrido", "0,364", "0,636", "0,697", "0,727", "0,504", "0,500", "0,434"],
  ["Denso LSA (baseline)", "0,030", "0,152", "0,212", "0,242", "0,108", "0,149", "0,103"],
], [2.6, 0.9, 0.9, 0.9, 0.9, 1, 1, 1], "Métricas de recuperação (33 perguntas respondíveis)", { destaque: i => i === 4 }));
c.push(...figura("recuperacao.png", "Comparação das configurações de recuperação", 560));
c.push(P("**Leitura:**"));
c.push(B("O BM25 sozinho quase nunca põe o artigo certo em 1º lugar (hit@1 de 0,06). “Benefício”, “segurado” e “carência” se repetem em centenas de artigos."));
c.push(B("A busca densa compara sentido e chega a hit@5 de 0,64."));
c.push(B("A fusão RRF leva o hit@5 a 0,76, porque quando uma busca erra a outra costuma acertar."));
c.push(B("A **ontologia** dá o maior ganho no 1º lugar: o hit@1 vai de 0,39 para 0,55 (cinco perguntas a mais)."));
c.push(B("O baseline LSA mostra o quanto um embedding treinado para recuperação faz diferença."));
c.push(P("**Efeito da IN 128 e das Portarias no corpus.** Com a IN 128/2022 e as Portarias DIRBEN no corpus, cada regra passou a existir em três ou quatro versões: lei, decreto, IN e portaria. Das **7 perguntas** sem o artigo esperado no top-5:"));
c.push(B("**4 recuperaram o dispositivo equivalente em outra norma:** q03 (Decreto 3.048, art. 26), q05 (Decreto 3.048, art. 13, e IN 128, art. 184), q11 (Decreto 3.048, art. 71) e q17 (IN 128, art. 243, e Portaria 992). O conteúdo estava certo, mas o artigo não era o que o gabarito pedia."));
c.push(B("**2 recuperaram outros artigos da EC 103/2019**, a mesma norma esperada (q21 e q22, sobre os pedágios de 50 % e 100 %)."));
c.push(B("**1 trouxe a IN 128 e a Portaria 991 no lugar da Lei 8.213** (q06, dependentes)."));
c.push(P("Como a relevância é medida por norma + artigo, o hit@5 de 0,79 **subestima** a qualidade real da recuperação. Esse é um ponto a corrigir no gabarito, aceitando dispositivos equivalentes como relevantes."));

c.push(H2("8.1b Decisão D-32 medida no gabarito: um chunk por artigo"));
c.push(...tabela([
  ["Configuração", "hit@1", "hit@3", "hit@5", "MRR@10", "recall@5", "nDCG@5"],
  ["Sem limite por artigo", "0,545", "0,697", "0,788", "0,627", "**0,662**", "**0,567**"],
  ["D-32: 1 chunk por artigo", "0,545", "**0,788**", "0,788", "**0,649**", "0,551", "0,501"],
], [2.6, 1, 1, 1, 1, 1, 1], "Efeito da diversidade por dispositivo (D-32)"));
c.push(P("Com a D-32, o hit@3 sobe de 0,70 para 0,79 e o MRR, de 0,63 para 0,65: com um chunk por artigo, o top-k fica com artigos diferentes. O recall@5 e o nDCG@5 caem porque, sem o limite, as várias partes de um mesmo artigo longo contam como acertos separados. Para o RAG importa ter **o artigo certo no contexto**, não várias partes dele. Por isso a D-32 foi mantida."));

c.push(H2("8.2 Calibração do limiar de abstenção (sem LLM)"));
c.push(P("O limiar de similaridade foi calibrado no gabarito para separar as perguntas respondíveis das não respondíveis. O valor escolhido foi **0,671**, com acurácia balanceada de 0,85 usando só o limiar. Abaixo dele o sistema se abstém sem chamar o LLM. Acima, a segunda barreira é o próprio modelo, que devolve `encontrou=false` quando os trechos não sustentam a resposta."));
c.push(...figura("limiar.png", "Distribuição da similaridade máxima e limiar de abstenção calibrado", 520));

c.push(H2("8.3 Geração: benchmark de modelos"));
c.push(P("As mesmas 41 perguntas foram feitas aos dois modelos, com o mesmo índice, o mesmo prompt e `temperature` = 0,1. O critério de aprovação, definido antes do teste, era acerto ≥ 80 %, citação correta ≥ 85 % e mediana ≤ 60 s."));
c.push(...tabela([
  ["Métrica", "gemma4:12b (adotado)", "phi3:mini (template)"],
  ["Acerto geral (41 perguntas)", "**65,9 %** (27/41)", "41,5 % (17/41)"],
  ["Citação correta", "**74,1 %**", "55,6 %"],
  ["Cobertura média das palavras-chave", "**0,83**", "0,65"],
  ["Abstenção correta (8 não respondíveis)", "100 %", "100 %"],
  ["Taxa de alucinação", "0 %", "0 %"],
  ["Recusa indevida (respondíveis)", "18,2 %", "18,2 %"],
  ["JSON válido", "100 %", "97,6 %"],
  ["Latência mediana (CPU, Docker)", "84,7 s", "**50,7 s**"],
  ["Erros de execução", "0", "0"],
], [3.4, 2.6, 2.6], "Resultado do benchmark de geração (seção 8.3 do notebook)", { esq: false }));
c.push(...figura("modelos.png", "Comparação dos modelos de geração", 520));
c.push(...figura("matriz_gemma4_12b.png", "Matriz de confusão responder × abster – gemma4:12b", 380));
c.push(...figura("matriz_phi3_mini.png", "Matriz de confusão responder × abster – phi3:mini", 380));
c.push(P("Os dois modelos têm a mesma matriz responder × abster: 27 VP, 6 FN, 0 FP e 8 VN. Isso acontece porque o limiar de similaridade e o JSON Schema decidem boa parte da abstenção antes do modelo. A diferença entre eles está na **qualidade da resposta e da citação**: o phi3:mini teve 7 citações erradas na geração (contra 2) e 6 respostas incompletas (contra 1)."));

c.push(H2("8.4 Análise de erros (causa-raiz)"));
c.push(...tabela([
  ["Causa-raiz", "Onde falhou", "gemma4:12b", "phi3:mini"],
  ["ok", "—", "27", "17"],
  ["citação errada", "recuperação (artigo esperado não chegou ao contexto)", "5", "5"],
  ["recusa indevida", "recuperação", "2", "2"],
  ["citação errada", "geração (trecho certo no contexto, modelo indicou outro)", "2", "7"],
  ["recusa indevida", "geração (trecho certo no contexto, modelo recusou)", "4", "4"],
  ["resposta incompleta", "geração", "1", "6"],
  ["alucinação", "geração sem evidência", "0", "0"],
], [2, 4, 1.3, 1.3], "Causas das falhas por modelo", { esq: true }));
c.push(...figura("causas.png", "Distribuição das causas-raiz das falhas", 520));
c.push(P("Das 14 falhas do gemma4:12b, **7 vêm da recuperação** e **7 da geração**. As de recuperação são, em grande parte, os casos de dispositivo equivalente da Seção 8.1. As de geração são sobretudo recusas com o trecho certo no contexto. Um exemplo é a q02, “Qual a carência do auxílio-doença?”, em que o nome antigo do benefício não coincide com o texto atual. O caminho de melhoria aponta para um reranker e para ajustar o prompt para aceitar sinônimos, não para um modelo maior."));

c.push(H2("8.5 Exemplos de respostas"));
c.push(H3("Respostas corretas"));
c.push(P("**q01 – Quantas contribuições mensais de carência são exigidas para a aposentadoria por idade?** “Para segurados inscritos a partir de 25 de julho de 1991, são exigidas 180 contribuições mensais para a aposentadoria por idade. Para segurados inscritos até 24 de julho de 1991, a carência deve observar a tabela progressiva do art. 142 da Lei 8.213/1991.” Fontes: Lei 8.213/1991, art. 25; Decreto 3.048/1999, art. 29; IN 128/2022, art. 318."));
c.push(P("**q04 – O que é o período de carência?** “O período de carência é o número mínimo de contribuições mensais indispensáveis para que o beneficiário faça jus ao benefício…” Fontes: Lei 8.213/1991, art. 24; Decreto 3.048/1999, art. 26."));
c.push(P("**q09 – Quem pode se filiar como segurado facultativo?** A resposta foi correta, apontou que a idade mínima varia entre as normas (14 ou 16 anos) e citou o Decreto 3.048, art. 11, a Lei 8.212, art. 14, e a Lei 8.213, art. 13."));
c.push(H3("Falhas"));
c.push(P("**q02 – Qual a carência do auxílio-doença?** O modelo recusou indevidamente (geração), embora o trecho estivesse no contexto com o nome novo do benefício."));
c.push(P("**q03 – Quais benefícios independem de carência?** O conteúdo está correto (acidente, doença profissional, doenças da lista), mas a citação foi da IN 128, art. 196, e não da Lei 8.213, art. 26 (recuperação)."));
c.push(P("**q05 – Por quanto tempo se mantém a qualidade de segurado?** “Até 12 meses após a cessação das contribuições; 6 meses para o facultativo.” A resposta está correta, mas foi citada a Portaria 991, arts. 45 e 50, e não a Lei 8.213, art. 15."));
c.push(H3("Perguntas sem resposta"));
c.push(P("As perguntas n01 (auxílio emergencial 2020), n02 (FGTS), n03 (horário da agência de Campinas), n04 (IR sobre aposentadoria) e as demais receberam: “Não encontrei nos normativos indexados informação suficiente para responder.” **Abstenção correta em 8 de 8, sem nenhuma alucinação.** A Figura abaixo reproduz a saída do notebook para as três primeiras. O resultado das 8 está na matriz de confusão (Figuras 11 e 12, 8 verdadeiros negativos)."));
c.push(...figura(ENT + "print_sem_resposta.png", "Saída da célula de exemplos da seção 8.3: perguntas sem resposta no corpus (gemma4:12b)"));

// Etapa 9
c.push(H1("Atividades – Etapa 9: Interface Gradio"));
c.push(P("A interface roda localmente em http://localhost:7860 (`docker compose up -d app`, ou o atalho `INICIAR` do instalador) e tem duas camadas:"));
c.push(B("**Perguntar (usuário final):** um chat único, sem parâmetros técnicos. A busca nos normativos é uma ferramenta do agente, que usa o gemma4:12b. Um quadro recolhido “Detalhes” mostra as fontes citadas, as buscas feitas, os trechos consultados (com os revogados marcados) e o tempo. As conversas ficam salvas."));
c.push(B("**Avançado (equipe):** consulta RAG com parâmetros (k, temperatura, modo de busca, limiar, formato de saída e posição de cada lista na fusão), agente com escolha de modelo e trace, ontologia (grafo, histórico de um artigo, SPARQL), painel de avaliação com os gráficos, ingestão de novas normas e a aba Sobre/Riscos."));
c.push(P("A separação segue o público: quem consulta precisa da resposta e da fonte, e quem mantém o sistema precisa dos parâmetros e das métricas."));
c.push(...figura(ENT + "app_perguntar.png", "Aba “Perguntar”: conversa com o agente (vigência do art. 38 da LOAS e carência da aposentadoria por idade), com fonte e o quadro de detalhes aberto (ferramentas usadas e trechos consultados)"));
c.push(...figura(ENT + "app_consulta_rag.png", "Aba “Avançado → Consulta (RAG)”: parâmetros da busca e da geração e trechos recuperados com a posição em cada lista da fusão. Neste exemplo, a similaridade máxima (0,50) ficou abaixo do limiar (0,671) e o sistema se absteve antes de chamar o LLM"));
c.push(...figura(ENT + "app_agente.png", "Aba “Avançado → Agente (ferramentas)”: conversa de várias mensagens sobre o art. 41 da Lei 8.213/1991 e o trace da ferramenta historico_artigo, que consulta a ontologia"));
c.push(...figura(ENT + "app_ontologia.png", "Aba “Avançado → Ontologia”: grafo de relações entre normas, tabela de relações, histórico de artigo e SPARQL"));

// NLP complementar
c.push(H1("Análise complementar de NLP do corpus"));
c.push(P("Como diretriz da disciplina, o corpus passou por análise exploratória. O vocabulário tem 14.613 termos, 418.732 tokens e 4.103 hapax. A inclinação de Zipf foi **−1,283**, próxima de −1, o que confirma a cauda longa e justifica usar BM25/TF-IDF junto com a busca densa. Tópicos NMF comparados com a taxonomia de benefícios deram NMI de 0,187 e ARI de 0,143. Os tópicos capturam temas reais (aposentadoria por idade e tempo, pensão e incapacidade, custeio e salário de contribuição), mas não substituem a classificação por benefício."));
c.push(...figura("zipf.png", "Lei de Zipf no corpus normativo", 460));
c.push(...figura("topicos_taxonomia.png", "Tópicos NMF × taxonomia de benefícios", 520));

// Parte executiva
c.push(H1("Itens executivos"));
c.push(H2("Problema de negócio e público"));
c.push(P("Os servidores do INSS consultam diariamente um conjunto grande e mutável de normas. A redação muda com frequência, os nomes dos benefícios mudaram com a reforma (“auxílio-doença” virou “auxílio por incapacidade temporária”) e a mesma regra aparece na lei, no decreto, na IN e nas portarias. Isso gera tempo alto de pesquisa, risco de aplicar redação revogada e respostas divergentes entre unidades."));
c.push(P("**Público primário:** servidores de análise de benefícios e de atendimento. **Público secundário:** áreas técnicas e de normatização, que usam as relações e o histórico de alterações, e capacitação de novos servidores. **Fora do escopo nesta versão:** o segurado, porque isso exigiria linguagem simplificada, controle de acesso e responsabilidade institucional pela resposta."));
c.push(H2("Riscos e limitações"));
c.push(...tabela([
  ["Risco", "Mitigação no protótipo", "Pendente"],
  ["Resposta com redação revogada", "Remoção do texto riscado; aviso de vigência; histórico na ontologia", "Atualização automática do corpus (DOU/INLABS)"],
  ["Alucinação", "Prompt fundamentado, JSON Schema, citação pelo sistema, limiar de abstenção (0 % de alucinação medida)", "Gabarito maior e revisão jurídica"],
  ["Corpus incompleto", "Manifesto e fontes declaradas; abstenção", "Ofícios-circulares, pareceres, atos recentes"],
  ["Dados pessoais (LGPD)", "Mascaramento de CPF/NIT/NB/e-mail; execução 100 % local; modo `SIGILO=sigiloso`", "Política de logs e retenção"],
  ["Uso como decisão", "Aviso “não é parecer”; público interno", "Governança de IA no órgão"],
  ["Erro de síntese do modelo", "Modelo escolhido por benchmark; k e num_ctx calibrados", "Reranker; GPU dedicada"],
], [2.2, 4, 2.8], "Matriz de riscos", { esq: true }));

c.push(H1("Itens técnicos: limitações e recomendações"));
c.push(H2("Limitações do protótipo"));
c.push(B("O gabarito é pequeno (41 perguntas) e foi elaborado pelo grupo, então as métricas têm intervalo de confiança largo."));
c.push(B("A relevância é medida por norma + artigo, então uma resposta correta apoiada em dispositivo equivalente conta como erro (Seção 8.1)."));
c.push(B("**Memória:** o contêiner do Ollama tem limite de 11 GB. O qwen3.5:9b-mtp-q8_0 (12,9 GB) não cabe e foi retirado do benchmark. Mesmo os modelos que cabem só rodaram de forma estável com o Ollama reiniciado antes da execução e com a interface parada."));
c.push(B("**Latência:** no Docker deste equipamento o modelo roda só em CPU, com mediana de 84,7 s por resposta no gemma4:12b. Com o Ollama nativo usando a GPU integrada (Vulkan), a mediana medida em rodadas anteriores foi de cerca de 15 s (`docs/MODELOS.md`)."));
c.push(B("O Ollama devolveu erros 500 esporádicos (“unexpected EOF”) sob pressão de memória. O cliente tenta de novo automaticamente, e a execução final teve 0 erros."));
c.push(B("A ontologia só captura alterações explícitas: notas literais do Planalto e menções com número e ano. Revogações tácitas ficam de fora."));
c.push(B("O Portal de INs do INSS exige navegador headless para o download."));
c.push(H2("Recomendações para a próxima versão"));
c.push(N("Coleta automática do DOU via INLABS (XML), com atualização incremental por hash."));
c.push(N("Reranker (cross-encoder multilíngue) e gabarito que aceite dispositivos equivalentes (lei, decreto, IN) como relevantes."));
c.push(N("Ampliar o gabarito para pelo menos 100 perguntas revisadas por servidores, medindo a concordância entre revisores."));
c.push(N("Ajustar o prompt para os casos de recusa com o trecho certo, em especial nomes antigos de benefícios."));
c.push(N("Executar com GPU para baixar a latência para menos de 20 s e poder testar modelos maiores. Integração institucional (SEI) só com documentos públicos assinados (`docs/SEI_VIABILIDADE.md`)."));

// Mapeamento
c.push(H1("Atendimento aos itens solicitados"));
c.push(...tabela([
  ["Item solicitado", "Onde está neste relatório"],
  ["E1. Problema de negócio", "Itens executivos – Problema de negócio e público"],
  ["E2. Público usuário", "Itens executivos – Problema de negócio e público"],
  ["E3. Corpus documental", "Etapa 4 (Figura do corpus)"],
  ["E4. Estratégia de chunking", "Etapa 5 (Tabela de chunking)"],
  ["E5. Modelo de embedding", "Etapa 6; Tabela 1"],
  ["E6. Índice FAISS", "Etapa 7"],
  ["E7. Prompt fundamentado", "Etapa 3; Anexo A"],
  ["E8. Perguntas de avaliação", "Etapa 8 (gabarito)"],
  ["E9. Perguntas não respondíveis", "Etapas 8.2 e 8.5"],
  ["E10. Análise de erros", "Etapa 8.4"],
  ["E11. Interface", "Etapa 9"],
  ["E12. Riscos", "Itens executivos – Riscos e limitações"],
  ["T1. Métricas de recuperação", "Etapas 8.1 e 8.1b"],
  ["T2. Respostas corretas", "Etapa 8.5"],
  ["T3. Falhas", "Etapas 8.4 e 8.5"],
  ["T4. Perguntas sem resposta", "Etapas 8.2, 8.3 e 8.5"],
  ["T5. Limitações", "Itens técnicos – Limitações"],
  ["T6. Recomendações", "Itens técnicos – Recomendações"],
  ["Modelos usados / troca do Phi-3", "Apresentação (Tabela 1) e Etapa 1"],
], [4, 5], "Mapa dos itens executivos (E) e técnicos (T) da atividade", { esq: true }));

// Análise crítica
c.push(H1("Análise Crítica e Conclusões"));
c.push(P("O protótipo mostrou que um RAG **inteiramente local** é viável para os normativos do INSS e que as garantias mais importantes vêm da **arquitetura**, não do tamanho do modelo:"));
c.push(B("Os dois modelos tiveram abstenção correta em 100 % das perguntas fora do escopo e 0 % de alucinação, graças ao limiar calibrado, ao JSON Schema e à citação montada pelo sistema."));
c.push(B("O phi3:mini, com 3,8 B parâmetros, teve exatamente o mesmo comportamento de abstenção do gemma4:12b."));
c.push(P("A troca do Phi-3 pelo gemma4:12b se justificou na **qualidade da resposta**: 24 pontos a mais de acerto e 19 a mais de citação correta. Também se justificou pelos recursos que o projeto usa (ferramentas e contexto longo). O custo é latência: em CPU, 85 s contra 51 s."));
c.push(P("A maior lição da avaliação é que **recuperação e geração precisam ser medidas separadamente**:"));
c.push(B("O chunking por artigo e a busca híbrida com ontologia foram as decisões de maior impacto. O hit@1 vai de 0,30 com a busca densa pura para 0,55."));
c.push(B("A inclusão da IN 128 e das Portarias tornou a tarefa mais difícil: cada regra passou a ter várias versões no corpus. Parte dos “erros” medidos é, na verdade, a citação de um dispositivo equivalente."));
c.push(B("Metade das falhas restantes está na geração (recusas com o trecho certo no contexto), o que indica um ajuste de prompt e um reranker, e não um modelo maior, como próximos passos."));
c.push(P("Nenhum modelo atingiu as metas definidas antes do teste (acerto ≥ 80 %, citação ≥ 85 %). O protótipo serve como **ferramenta de apoio à consulta**, sempre com a fonte à vista e o aviso de vigência, e não como fonte de decisão. Com GPU, gabarito ampliado e revisado por servidores e atualização automática do corpus, o caminho até um piloto interno fica bem definido."));

// Anexo
c.push(QUEBRA());
c.push(H1("Anexo A – Trechos de código"));
c.push(P("O código completo está no repositório, em `src/previdia/` e `notebooks/01_previdia_rag.ipynb`. A seguir estão os trechos centrais de cada etapa."));
c.push(...codigo("A.1 Etapas 1–2: chamada ao LLM no Ollama (src/previdia/llm.py)", `class LLMLocal:
    def __init__(self, modelo=None, url=None, **opcoes):
        self.modelo = modelo or CFG.llm_modelo            # gemma4:12b (LLM_MODEL no .env)
        self.opcoes = {"temperature": CFG.llm_temperatura, "num_ctx": CFG.llm_num_ctx,
                       "num_predict": CFG.llm_max_tokens, "seed": 42, **opcoes}

    def chat(self, mensagens, formato=None, pensar=None, ferramentas=None, **opcoes):
        corpo = {"model": self.modelo, "messages": mensagens, "stream": False,
                 "options": {**self.opcoes, **opcoes}, "keep_alive": "15m"}
        if formato:
            corpo["format"] = formato          # "json" ou JSON Schema (saída estruturada)
        r = requests.post(f"{self.url}/api/chat", json=corpo, timeout=600)
        for tentativa in (1, 2):               # 5xx esporádico do Ollama: nova tentativa
            if r.status_code < 500:
                break
            time.sleep(3)
            r = requests.post(f"{self.url}/api/chat", json=corpo, timeout=600)
        r.raise_for_status()
        ...`));
c.push(...codigo("A.2 Etapa 3: prompt fundamentado e esquema de saída (src/previdia/rag.py)", `PROMPT_FUNDAMENTADO = """Você é o PrevidIA, assistente de consulta aos normativos do INSS para servidores.
REGRAS (prioridade máxima):
1. Use SOMENTE os TRECHOS numerados fornecidos. Não use conhecimento próprio para artigos,
   números, prazos ou datas.
2. Se os trechos não respondem à pergunta, devolva encontrou=false e resposta vazia.
3. Liste em trechos_usados os números [n] dos trechos que sustentam a resposta.
4. NÃO escreva nome de norma nem número de artigo de memória: o sistema anexa a fonte.
5. Se precisar interpretar, comece a frase com "Interpretação:".
5b. Trecho marcado REVOGADA é regra antiga: só use para a época perguntada.
6. Até 5 frases, português claro e objetivo."""

ESQUEMA_SAIDA = {"type": "object",
    "properties": {"resposta": {"type": "string"},
                   "trechos_usados": {"type": "array", "items": {"type": "integer"}},
                   "encontrou": {"type": "boolean"}},       # por último: decide depois de responder
    "required": ["resposta", "trechos_usados", "encontrou"]}`));
c.push(...codigo("A.3 Etapas 6–7: busca híbrida com fusão RRF (src/previdia/indice.py, Buscador.buscar)", `def buscar(self, pergunta: str, k: int = 5, modo: str = "hibrido", n_cand: int = 30,
           expandir: bool = True, historico: bool | None = None) -> list[Resultado]:
    """historico: True inclui normas revogadas, False exclui, None decide pela pergunta (vigencia.py)."""
    consulta = self.expansor(pergunta) if (expandir and self.expansor) else pergunta
    filtrar = bool(self._revogados) and not self._historico(pergunta, historico)
    n = n_cand * 3 if filtrar else n_cand  # sobra para o filtro não esvaziar a lista

    def ok(lst):
        return [x for x in lst if x[0] not in self._revogados][:n_cand] if filtrar else lst

    listas: dict[str, list[tuple[int, float]]] = {}
    if modo in ("denso", "hibrido"):
        listas["denso"] = ok(self.denso(consulta, n))
    if modo in ("bm25", "hibrido"):
        extras = "; ".join(self.expansor.termos(pergunta)) if (expandir and self.expansor) else ""
        listas["bm25"] = self.lexical(pergunta, n_cand, so_vigentes=filtrar, extras=extras)
    if modo == "hibrido":
        listas["ref"] = ok(self.por_referencia(pergunta))
        citadas = self.normas_citadas(pergunta)
        if citadas:  # "Segundo a IN 128, ...": trechos da norma citada ganham uma lista própria na fusão
            listas["norma"] = ok([x for x in self.denso(consulta, max(n * 10, 300))
                                  if self.chunks[x[0]].norma_id in citadas])[:n_cand]
    if modo != "hibrido":
        (nome, lst), = listas.items()
        return [Resultado(self.chunks[i], s, r, {nome: (r, round(s, 4))}) for r, (i, s) in
                enumerate(lst[:k], 1)]
    fusao: dict[int, float] = {}
    origem: dict[int, dict] = {}
    for nome, lst in listas.items():
        peso = {"ref": 2.0, "norma": 2.0}.get(nome, 1.0)  # citação explícita do usuário pesa mais
        for r, (i, s) in enumerate(lst, 1):
            fusao[i] = fusao.get(i, 0.0) + peso / (RRF_K + r)
            origem.setdefault(i, {})[nome] = (r, round(s, 4))
    if self.pesos_tipo:  # hierarquia normativa: lei/decreto antes de IN, IN antes de portaria (D-25, D-38)
        citadas_t = self.normas_citadas(pergunta)  # documento citado pelo nome não leva desconto
        fusao = {i: v * (1.0 if self.chunks[i].norma_id in citadas_t else self.pesos_tipo.get(self.chunks[i].tipo, 1.0))
                 for i, v in fusao.items()}
    if self.peso_alteradora != 1.0:  # norma que só altera outra: a consolidada responde primeiro (D-36)`));
c.push(...codigo("A.4 Etapa 8.3: benchmark de geração (célula da seção 8.3 do notebook)", `MODELOS_BENCH = [CFG.llm_modelo, "phi3:mini"]   # qwen3.5:9b (reserva) não cabe no limite de 11 GB do container; ver docs/MODELOS.md (D-48)
resumos, linhas_ger = [], {}
if ONLINE:
    disponiveis = {m["nome"] for m in llm.modelos()} | {m["nome"].removesuffix(":latest") for m in llm.modelos()}
    for mod in MODELOS_BENCH:
        if mod not in disponiveis: print(f"pulei {mod} (não instalado: ollama pull {mod})"); continue
        r = rag.RAG(buscador, LLMLocal(mod), k=CFG.k, limiar=LIMIAR)
        m, l = av.avaliar_geracao(r, itens, mod); m["aprovado"], m["falhas"] = av.aprovar(m)
        resumos.append(m); linhas_ger[mod] = l; av.registrar(f"ger:{mod}", "geracao", m, PROG)
        av.grafico_matriz(m, IMG/f"matriz_{mod.replace(':','_').replace('/','_')}.png")
        print(f"{mod}: acerto {m['acerto_geral']:.0%} | abstenção {m['abstencao_correta']:.0%} | citação {m['citacao_correta']:.0%} | "
              f"mediana {m['mediana_s']} s | {'APROVADO' if m['aprovado'] else m['falhas']}")`));

c.push(H1("Anexo B – Arquivos entregues"));
c.push(B("`notebooks/01_previdia_rag.ipynb`: notebook executado, Etapas 1 a 9."));
c.push(B("`notebooks/01_previdia_rag.html`: o mesmo notebook em HTML, com saídas e gráficos, que abre em qualquer navegador."));
c.push(B("`results/`: métricas em JSON, figuras e relatório automático (`relatorio_final.md`)."));
c.push(B("`data/gabarito/perguntas.jsonl`: gabarito com 41 perguntas."));
c.push(B("Código-fonte: `src/previdia/` (ingestão, chunking, embeddings, índice, ontologia, RAG, avaliação) e `app/gradio_app.py`."));


// Anexo C – gabarito completo
c.push(H1("Anexo C – Gabarito de avaliação (41 perguntas)"));
c.push(P("Fonte: `data/gabarito/perguntas.jsonl`. As perguntas q01 a q33 são respondíveis, com a norma e o artigo esperados. As perguntas n01 a n08 não são respondíveis e o comportamento esperado é a abstenção."));
{
  const TIPOS = { LEI: "Lei", DEC: "Decreto", EC: "EC", LC: "LC", IN: "IN", PORT: "Portaria", PCONJ: "Port. Conj." };
  const nomeNorma = id => { const p = id.split("-"); const num = p[1].replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    return `${TIPOS[p[0]] || p[0]} ${num}/${p[2]}`; };
  const linhas = [["id", "Pergunta", "Tipo", "Norma e artigo esperados"]];
  fs.readFileSync(path.join(RAIZ, "data/gabarito/perguntas.jsonl"), "utf-8").split("\n").filter(l => l.trim()).forEach(l => {
    const d = JSON.parse(l);
    const esp = d.respondivel ? (d.normas || []).map(nomeNorma).join("; ") + ((d.artigos || []).length ? `, art. ${d.artigos.join(", ")}` : "") : "— (deve se abster)";
    linhas.push([d.id, d.pergunta, d.respondivel ? "respondível" : "**não respondível**", esp]);
  });
  c.push(...tabela(linhas, [0.6, 4.6, 1.4, 2.4], "Perguntas do gabarito", { esq: true }));
}

// ---------------------------------------------------------------- documento
const doc = new Document({
  creator: "Grupo PrevidIA", title: "PrevidIA – Relatório FGV",
  styles: {
    default: { document: { run: { font: FONTE, size: 22 } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONTE, size: 30, bold: true, color: "1F3864" },
        paragraph: { spacing: { before: 360, after: 160 }, keepNext: true, outlineLevel: 0,
          border: { bottom: { style: BorderStyle.SINGLE, size: 6, color: "1F3864", space: 4 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONTE, size: 26, bold: true, color: "2E5597" },
        paragraph: { spacing: { before: 240, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONTE, size: 23, bold: true, color: "404040" },
        paragraph: { spacing: { before: 180, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bul", levels: [{ level: 0, format: LevelFormat.BULLET, text: "•", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
    { reference: "num", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT,
      style: { paragraph: { indent: { left: 540, hanging: 270 } } } }] },
  ] },
  features: { updateFields: true },
  sections: [{
    properties: { page: { size: { width: 11906, height: 16838 }, margin: { top: 1417, bottom: 1417, left: 1417, right: 1417 } } },
    footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
      children: [new TextRun({ text: "PrevidIA – FGV MBA · página ", size: 16, color: "7F7F7F" }),
        new TextRun({ children: [PageNumber.CURRENT], size: 16, color: "7F7F7F" })] })] }) },
    children: c,
  }],
});
fs.mkdirSync(path.dirname(SAIDA), { recursive: true });
Packer.toBuffer(doc).then(b => { fs.writeFileSync(SAIDA, b); console.log("ok", SAIDA, b.length); });
